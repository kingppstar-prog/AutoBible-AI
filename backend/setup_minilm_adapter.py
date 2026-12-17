from pathlib import Path
from datetime import datetime
import shutil

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT.parent / "backups" / (
    "minilm-adapter-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
BACKUP.mkdir(parents=True, exist_ok=True)

FILES = [
    "minilm_provider.py",
    "semantic_model_config.py",
    "test_minilm_provider.py",
]

for name in FILES:
    path = ROOT / name
    if path.exists():
        shutil.copy2(path, BACKUP / name)

print("BACKUP:", BACKUP)

(ROOT / "semantic_model_config.py").write_text(r'''
"""Configuration for AutoBible AI's initial semantic embedding model."""

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_DISPLAY_NAME = "all-MiniLM-L6-v2"
MODEL_LICENSE = "Apache-2.0"
EMBEDDING_DIMENSIONS = 384
MAX_SEQUENCE_LENGTH = 256

MODEL_DIRECTORY_NAME = "all-MiniLM-L6-v2"
MODEL_ONNX_RELATIVE_PATH = "onnx/model.onnx"
TOKENIZER_RELATIVE_PATH = "tokenizer.json"

MODEL_REPOSITORY = (
    "https://huggingface.co/"
    "sentence-transformers/all-MiniLM-L6-v2"
)

MODEL_ONNX_URL = (
    MODEL_REPOSITORY + "/resolve/main/onnx/model.onnx"
)

TOKENIZER_URL = (
    MODEL_REPOSITORY + "/resolve/main/tokenizer.json"
)
'''.lstrip(), encoding="utf-8")

(ROOT / "minilm_provider.py").write_text(r'''
"""Optional ONNX sentence embedding provider.

No model or third-party dependency is loaded until encode() is called.
The model runs locally; no text is sent to an online API.
"""

import os
from pathlib import Path

from config import MODEL_DIR
from semantic_model_config import (
    MODEL_ID,
    MODEL_DIRECTORY_NAME,
    MODEL_ONNX_RELATIVE_PATH,
    TOKENIZER_RELATIVE_PATH,
    MAX_SEQUENCE_LENGTH,
)


class MiniLMProvider:
    model_id = MODEL_ID

    def __init__(self, model_dir=None, max_length=MAX_SEQUENCE_LENGTH,
                 batch_size=32, threads=None):
        base = Path(model_dir) if model_dir else (
            Path(MODEL_DIR) / "semantic" / MODEL_DIRECTORY_NAME
        )

        self.model_dir = base
        self.model_path = base / MODEL_ONNX_RELATIVE_PATH
        self.tokenizer_path = base / TOKENIZER_RELATIVE_PATH
        self.max_length = max(8, min(int(max_length), MAX_SEQUENCE_LENGTH))
        self.batch_size = max(1, int(batch_size))
        self.threads = threads
        self._session = None
        self._tokenizer = None
        self._numpy = None
        self._input_names = None

    def status(self):
        model_exists = self.model_path.is_file()
        tokenizer_exists = self.tokenizer_path.is_file()

        return {
            "model_id": self.model_id,
            "model_directory": str(self.model_dir),
            "model_file_exists": model_exists,
            "tokenizer_file_exists": tokenizer_exists,
            "available": model_exists and tokenizer_exists,
            "loaded": self._session is not None,
            "offline_capable": True,
        }

    def _load(self):
        if self._session is not None:
            return

        if not self.model_path.is_file():
            raise FileNotFoundError(
                "MiniLM ONNX model is missing: " + str(self.model_path)
            )

        if not self.tokenizer_path.is_file():
            raise FileNotFoundError(
                "MiniLM tokenizer is missing: " + str(self.tokenizer_path)
            )

        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise RuntimeError(
                "MiniLM requires numpy, onnxruntime and tokenizers. "
                "Install compatible packages on the target computer."
            ) from exc

        options = ort.SessionOptions()
        options.graph_optimization_level = (
            ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        )

        thread_count = self.threads
        if thread_count is None:
            thread_count = max(1, min(4, os.cpu_count() or 2))

        options.intra_op_num_threads = int(thread_count)
        options.inter_op_num_threads = 1

        session = ort.InferenceSession(
            str(self.model_path),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

        tokenizer = Tokenizer.from_file(str(self.tokenizer_path))
        tokenizer.enable_truncation(max_length=self.max_length)

        pad_id = tokenizer.token_to_id("[PAD]")
        if pad_id is None:
            raise RuntimeError(
                "The tokenizer does not contain the expected [PAD] token."
            )

        self._numpy = np
        self._session = session
        self._tokenizer = tokenizer
        self._pad_id = int(pad_id)
        self._input_names = {
            item.name for item in session.get_inputs()
        }

        supported = {"input_ids", "attention_mask", "token_type_ids"}
        unsupported = self._input_names - supported
        if unsupported:
            self._session = None
            self._tokenizer = None
            raise RuntimeError(
                "Unsupported ONNX model inputs: " + ", ".join(sorted(unsupported))
            )

    def _encode_batch(self, texts):
        np = self._numpy
        encodings = self._tokenizer.encode_batch(
            [str(text) for text in texts]
        )

        width = max(len(item.ids) for item in encodings)
        batch_count = len(encodings)

        input_ids = np.full(
            (batch_count, width), self._pad_id, dtype=np.int64
        )
        attention_mask = np.zeros(
            (batch_count, width), dtype=np.int64
        )
        token_type_ids = np.zeros(
            (batch_count, width), dtype=np.int64
        )

        for index, item in enumerate(encodings):
            length = len(item.ids)
            input_ids[index, :length] = item.ids
            attention_mask[index, :length] = item.attention_mask
            token_type_ids[index, :length] = item.type_ids

        feed = {}

        if "input_ids" in self._input_names:
            feed["input_ids"] = input_ids
        if "attention_mask" in self._input_names:
            feed["attention_mask"] = attention_mask
        if "token_type_ids" in self._input_names:
            feed["token_type_ids"] = token_type_ids

        output = self._session.run(None, feed)[0]
        output = np.asarray(output, dtype=np.float32)

        if output.ndim == 3:
            mask = attention_mask.astype(np.float32)[:, :, None]
            summed = (output * mask).sum(axis=1)
            counts = np.maximum(mask.sum(axis=1), 1e-9)
            embeddings = summed / counts
        elif output.ndim == 2:
            embeddings = output
        else:
            raise RuntimeError(
                "Unexpected ONNX output dimensions: " + str(output.shape)
            )

        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms = np.maximum(norms, 1e-12)
        embeddings = embeddings / norms

        return embeddings.astype(np.float32).tolist()

    def encode(self, texts):
        if isinstance(texts, str):
            texts = [texts]

        texts = list(texts)
        if not texts:
            return []

        self._load()

        output = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            output.extend(self._encode_batch(batch))

        return output
'''.lstrip(), encoding="utf-8")

(ROOT / "test_minilm_provider.py").write_text(r'''
from minilm_provider import MiniLMProvider
from semantic_model_config import (
    MODEL_ID,
    MODEL_LICENSE,
    EMBEDDING_DIMENSIONS,
    MAX_SEQUENCE_LENGTH,
)


def run():
    provider = MiniLMProvider()

    assert provider.model_id == MODEL_ID
    assert MODEL_LICENSE == "Apache-2.0"
    assert EMBEDDING_DIMENSIONS == 384
    assert MAX_SEQUENCE_LENGTH == 256
    print("PASS: Model configuration")

    status = provider.status()
    assert status["model_id"] == MODEL_ID
    assert status["offline_capable"] is True
    assert isinstance(status["available"], bool)
    print("PASS: Model availability check")

    assert provider._session is None
    assert provider._tokenizer is None
    print("PASS: Model is not loaded during import or status checks")

    try:
        provider.encode(["A test sentence"])
    except FileNotFoundError:
        print("PASS: Missing model files are reported safely")
    except RuntimeError as exc:
        if "requires numpy" in str(exc):
            print("PASS: Missing inference dependencies are reported safely")
        else:
            raise
    else:
        print("MODEL FILES FOUND: Real inference was attempted.")

    print("ALL MINILM ADAPTER TESTS PASSED")


if __name__ == "__main__":
    run()
'''.lstrip(), encoding="utf-8")

print("MINILM PROVIDER CREATED")
