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
