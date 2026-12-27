"""AutoBible AI optional AI, MiniLM and Cloudflare R2 services."""

import os
import json
import hashlib
import zipfile
import io
import threading
import urllib.request
import urllib.error
import tempfile
import shutil
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone

import database


# ------------------------------------------------------------
# ENVIRONMENT
# ------------------------------------------------------------

def _load_env():
    """Load backend/.env without overriding existing environment variables."""

    env_file = Path(__file__).resolve().parent / ".env"

    if not env_file.is_file():
        return

    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()

            if (
                len(value) >= 2
                and value[0] == value[-1]
                and value[0] in ("'", '"')
            ):
                value = value[1:-1]

            if key and key not in os.environ:
                os.environ[key] = value

    except OSError:
        pass


_load_env()


def _env(name, default=""):
    return os.getenv(name, default).strip()


def _ai_config_path():
    from config import DATA_DIR
    return Path(DATA_DIR) / "ai-provider.json"


def _ai_provider_config():
    """Resolve saved, local environment and bundled AI credentials.

    Priority:
      1. User-saved local configuration
      2. Existing environment variables / backend/.env
      3. GitHub-Secrets configuration bundled into Windows builds

    The API key is never returned to the browser.
    """
    saved = {}
    try:
        saved = json.loads(_ai_config_path().read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            saved = {}
    except (OSError, ValueError):
        saved = {}

    bundled = {}
    try:
        from _bundled_ai_config import BUNDLED_AI_CONFIG
        if isinstance(BUNDLED_AI_CONFIG, dict):
            bundled = BUNDLED_AI_CONFIG
    except ImportError:
        pass

    def resolve(name, env_name):
        return str(
            saved.get(name)
            or _env(env_name)
            or bundled.get(env_name)
            or ""
        ).strip()

    return {
        "api_key": resolve("api_key", "AUTOBIBLE_AI_API_KEY"),
        "base_url": resolve("base_url", "AUTOBIBLE_AI_BASE_URL"),
        "model": resolve("model", "AUTOBIBLE_AI_MODEL"),
    }


def _public_ai_config():
    config = _ai_provider_config()
    return {
        "success": True,
        "configured": bool(
            config["api_key"] and config["base_url"] and config["model"]
        ),
        "api_key_set": bool(config["api_key"]),
        "base_url": config["base_url"],
        "model": config["model"],
    }


def _is_local_api_request(handler):
    """Only allow local clients to change a locally stored provider secret."""
    address = getattr(handler, "client_address", None)
    if not address:
        # The in-process PyWebView bridge has no socket client address.
        return True
    host = str(address[0]).split("%", 1)[0]
    try:
        import ipaddress
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.lower() == "localhost"


def _save_ai_provider_config(data):
    from urllib.parse import urlsplit

    current = _ai_provider_config()
    api_key = str(data.get("api_key") or "").strip() or current["api_key"]
    base_url = str(data.get("base_url") or current["base_url"]).strip().rstrip("/")
    model = str(data.get("model") or current["model"]).strip()

    if not api_key:
        raise ValueError("Enter an AI provider API key.")
    if len(api_key) > 4096:
        raise ValueError("The AI provider API key is too long.")
    if not base_url or len(base_url) > 512:
        raise ValueError("Enter a valid AI API base URL.")
    parsed = urlsplit(base_url)
    if (
        parsed.scheme not in ("https", "http")
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("AI API base URL must be a valid HTTPS URL (or a local HTTP URL).")
    if parsed.scheme == "http" and parsed.hostname not in (
        "localhost", "127.0.0.1", "::1"
    ):
        raise ValueError("Use HTTPS for remote AI providers.")
    if not model or len(model) > 160:
        raise ValueError("Enter a valid AI model name.")

    target = _ai_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({
            "api_key": api_key,
            "base_url": base_url,
            "model": model,
        }, indent=2),
        encoding="utf-8",
    )
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    temporary.replace(target)

    return _public_ai_config()


# ------------------------------------------------------------
# GLOBAL STATE
# ------------------------------------------------------------

_index_lock = threading.Lock()
_model_lock = threading.Lock()

_index_state = {
    "running": False,
    "status": "not_started",
    "result": None,
    "error": None,
}

_model_state = {
    "running": False,
    "status": "not_checked",
    "error": None,
}


# ------------------------------------------------------------
# CLOUDFLARE R2
# ------------------------------------------------------------

def _r2_configured():
    return all(_env(key) for key in (
        "AUTOBIBLE_R2_ACCOUNT_ID",
        "AUTOBIBLE_R2_ACCESS_KEY_ID",
        "AUTOBIBLE_R2_SECRET_ACCESS_KEY",
        "AUTOBIBLE_R2_BUCKET",
    ))


def _s3():
    if not _r2_configured():
        raise RuntimeError("Cloudflare R2 credentials are not configured.")

    try:
        import boto3
    except ImportError:
        raise RuntimeError(
            "R2 support requires boto3. Install it in the application environment."
        )

    return boto3.client(
        "s3",
        endpoint_url=(
            "https://"
            + _env("AUTOBIBLE_R2_ACCOUNT_ID")
            + ".r2.cloudflarestorage.com"
        ),
        aws_access_key_id=_env("AUTOBIBLE_R2_ACCESS_KEY_ID"),
        aws_secret_access_key=_env("AUTOBIBLE_R2_SECRET_ACCESS_KEY"),
        region_name="auto",
    )


def _catalogue():
    response = _s3().get_object(
        Bucket=_env("AUTOBIBLE_R2_BUCKET"),
        Key="catalogue/translations.json",
    )

    raw = response["Body"].read(5 * 1024 * 1024 + 1)

    if len(raw) > 5 * 1024 * 1024:
        raise ValueError("Translation catalogue is too large.")

    data = json.loads(raw.decode("utf-8"))

    if not isinstance(data, dict):
        raise ValueError("Invalid translation catalogue.")

    if not isinstance(data.get("translations"), list):
        raise ValueError("Catalogue must contain a translations list.")

    return data


# ------------------------------------------------------------
# SERVICE STATUS
# ------------------------------------------------------------

def service_status():
    from minilm_provider import MiniLMProvider

    provider = MiniLMProvider()

    return {
        "success": True,
        "ai_configured": _public_ai_config()["configured"],
        "ai": _public_ai_config(),
        "r2_configured": _r2_configured(),
        "minilm": provider.status(),
        "model_download": _model_state.copy(),
        "index": _index_state.copy(),
    }


# ------------------------------------------------------------
# MINILM MODEL DOWNLOAD
# ------------------------------------------------------------

def install_minilm_model():
    """Download the configured ONNX model and tokenizer into MODEL_DIR."""

    if not _model_lock.acquire(blocking=False):
        return {
            "success": True,
            "message": "MiniLM installation is already running.",
        }

    def worker():
        temporary_dir = None

        try:
            from config import MODEL_DIR
            from semantic_model_config import (
                MODEL_DIRECTORY_NAME,
                MODEL_ONNX_URL,
                TOKENIZER_URL,
                MODEL_ONNX_RELATIVE_PATH,
                TOKENIZER_RELATIVE_PATH,
            )

            target = (
                Path(MODEL_DIR)
                / "semantic"
                / MODEL_DIRECTORY_NAME
            )

            target.mkdir(parents=True, exist_ok=True)

            model_path = target / MODEL_ONNX_RELATIVE_PATH
            tokenizer_path = target / TOKENIZER_RELATIVE_PATH

            model_path.parent.mkdir(parents=True, exist_ok=True)
            tokenizer_path.parent.mkdir(parents=True, exist_ok=True)

            temporary_dir = Path(
                tempfile.mkdtemp(prefix="autobible_minilm_")
            )

            def download(url, destination, max_size):
                request = urllib.request.Request(
                    url,
                    headers={"User-Agent": "AutoBible-AI/1.0"},
                )

                total = 0

                with urllib.request.urlopen(request, timeout=120) as response:
                    with open(destination, "wb") as output:
                        while True:
                            chunk = response.read(1024 * 1024)

                            if not chunk:
                                break

                            total += len(chunk)

                            if total > max_size:
                                raise ValueError("Downloaded model file exceeds size limit.")

                            output.write(chunk)

                if total == 0:
                    raise ValueError("Downloaded model file is empty.")

            temporary_model = temporary_dir / "model.onnx"
            temporary_tokenizer = temporary_dir / "tokenizer.json"

            download(
                MODEL_ONNX_URL,
                temporary_model,
                500 * 1024 * 1024,
            )

            download(
                TOKENIZER_URL,
                temporary_tokenizer,
                50 * 1024 * 1024,
            )

            shutil.copy2(temporary_model, model_path)
            shutil.copy2(temporary_tokenizer, tokenizer_path)

            from minilm_provider import MiniLMProvider

            provider = MiniLMProvider()
            status = provider.status()

            if not status.get("available"):
                raise RuntimeError(
                    "Model files downloaded, but the required runtime "
                    "or tokenizer is not available on this device."
                )

            _model_state.update({
                "running": False,
                "status": "installed",
                "error": None,
            })

        except Exception as exc:
            _model_state.update({
                "running": False,
                "status": "error",
                "error": str(exc),
            })

        finally:
            if temporary_dir:
                shutil.rmtree(temporary_dir, ignore_errors=True)

            _model_lock.release()

    _model_state.update({
        "running": True,
        "status": "downloading",
        "error": None,
    })

    threading.Thread(target=worker, daemon=True).start()

    return {
        "success": True,
        "message": "MiniLM model download started.",
    }


# ------------------------------------------------------------
# SEMANTIC INDEXING
# ------------------------------------------------------------

def _translation_code(item):
    if isinstance(item, str):
        return item.upper()

    if isinstance(item, dict):
        return str(item.get("code") or "").upper()

    if isinstance(item, (tuple, list)) and item:
        return str(item[0]).upper()

    return ""


def start_index():
    if not _index_lock.acquire(blocking=False):
        return {
            "success": True,
            "message": "Semantic indexing is already running.",
        }

    def worker():
        try:
            from minilm_provider import MiniLMProvider
            from semantic_index import index_translation
            from translation_manager import list_installed_translations

            provider = MiniLMProvider()

            if not provider.status().get("available"):
                raise RuntimeError(
                    "MiniLM is not ready. Install the model and compatible "
                    "runtime before indexing."
                )

            installed = list_installed_translations()

            codes = sorted({
                _translation_code(item)
                for item in installed
                if _translation_code(item)
            })

            results = []

            for code in codes:
                result = index_translation(
                    provider,
                    translation=code,
                    batch_size=32,
                )

                results.append({
                    "translation": code,
                    "result": result,
                })

            _index_state.update({
                "running": False,
                "status": "complete",
                "result": results,
                "error": None,
            })

        except Exception as exc:
            _index_state.update({
                "running": False,
                "status": "error",
                "error": str(exc),
            })

        finally:
            _index_lock.release()

    _index_state.update({
        "running": True,
        "status": "indexing",
        "error": None,
    })

    threading.Thread(target=worker, daemon=True).start()

    return {
        "success": True,
        "message": "Semantic indexing started.",
    }


# ------------------------------------------------------------
# VERIFIED SCRIPTURE RETRIEVAL
# ------------------------------------------------------------

def _verified_passages(question, translation):
    from retrieval_pipeline import retrieve_scriptures
    from minilm_provider import MiniLMProvider

    provider = MiniLMProvider()

    if not provider.status().get("available"):
        provider = None

    result = retrieve_scriptures(
        question,
        selected_translation=translation,
        provider=provider,
        limit=12,
        include_verse_recognition=True,
        include_event_recognition=True,
    )

    verified = []

    with database.connection() as conn:
        for item in result.get("results", []):
            try:
                book = int(item.get("book_number"))
                chapter = int(item.get("chapter"))
                verse = int(item.get("verse"))
            except (TypeError, ValueError):
                continue

            row = conn.execute("""
                SELECT book_name, chapter, verse, text
                FROM verses
                WHERE translation = ?
                  AND book_number = ?
                  AND chapter = ?
                  AND verse = ?
            """, (
                translation,
                book,
                chapter,
                verse,
            )).fetchone()

            if row:
                verified.append({
                    "reference": (
                        f"{row['book_name']} "
                        f"{row['chapter']}:{row['verse']}"
                    ),
                    "text": row["text"],
                })

    return verified


# ------------------------------------------------------------
# EXPLORE AI
# ------------------------------------------------------------



def stream_explore(self, data):
    """Stream AI-generated answer chunks to the browser."""
    import os
    import json
    import urllib.request

    headers_sent = False

    def event(payload):
        self.wfile.write(
            ("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode("utf-8")
        )
        self.wfile.flush()

    try:
        question = data.get("question", "")
        translation = str(data.get("translation", "KJV")).upper()

        if not isinstance(question, str) or not question.strip():
            raise ValueError("Please enter a Bible question.")

        passages = []

        ai_config = _ai_provider_config()
        key = ai_config["api_key"]
        base = ai_config["base_url"].rstrip("/")
        model = ai_config["model"]

        if not key or not base or not model:
            raise ValueError("AI provider settings are incomplete.")

        endpoint = (
            base if base.endswith("/chat/completions")
            else base + "/chat/completions"
        )

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are AutoBible AI, a knowledgeable and conversational "
                        "Bible research assistant. The user's selected Bible "
                        f"translation is {translation}. Use that translation when "
                        "quoting Scripture. Answer the user's question naturally "
                        "and directly. Preserve the meaning of the question. "
                        "Never fabricate Bible verses, quotations, chapter numbers, or references. "
                        "Identify recognizable biblical sayings accurately. The saying "
                        "about a man's foes being members of his household is Matthew "
                        "10:36, not 1 Samuel 15:23. Never invent quotation wording or "
                        "attribute it to a Bible passage. Only quote Scripture when "
                        "confident it matches the selected translation. If uncertain, "
                        "say so instead of guessing. Never invent biblical context. "
                        "Be honest when uncertain, and avoid forcing unrelated verses "
                        "into your answer.")
                },
                {"role": "user", "content": question}
            ],
            "temperature": 0.3,
            "max_tokens": 1200,
            "stream": True
        }

        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "Accept": "text/event-stream"
            },
            method="POST"
        )

        # Open provider connection before sending browser headers.
        response = urllib.request.urlopen(request, timeout=90)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        headers_sent = True

        event({
            "type": "start",
            "verified_passages": passages,
            "translation": translation
        })

        with response:
            for raw in response:
                line = raw.decode("utf-8", errors="ignore").strip()

                if not line.startswith("data:"):
                    continue

                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break

                try:
                    packet = json.loads(chunk)
                except json.JSONDecodeError:
                    continue

                choices = packet.get("choices", [])
                if not choices:
                    continue

                content = choices[0].get("delta", {}).get("content", "")

                if isinstance(content, str) and content:
                    event({"type": "chunk", "content": content})

        event({"type": "done"})

    except Exception as exc:
        if headers_sent:
            try:
                event({"type": "error", "error": str(exc)})
            except Exception:
                pass
        else:
            self.send_json(
                {"success": False, "error": str(exc)}, 502
            )

def ask_explore(question, translation="KJV"):
    ai_config = _ai_provider_config()
    key = ai_config["api_key"]
    base = ai_config["base_url"]
    model = ai_config["model"]

    if not key or not base or not model:
        return {
            "success": False,
            "error": "AI API is not configured. Local Bible search remains available.",
        }, 503

    if not isinstance(question, str) or not question.strip():
        return {
            "success": False,
            "error": "Enter a question.",
        }, 400

    if len(question) > 5000:
        return {
            "success": False,
            "error": "Question is too long.",
        }, 400

    translation = str(translation).upper()

    # Search and verify Scripture locally before asking Gemini.
    # Gemini must not be treated as the source of Bible text.
    try:
        passages = _verified_passages(question, translation)
    except Exception:
        passages = []

    endpoint = base.rstrip("/")

    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"

    payload = json.dumps({
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are AutoBible AI, a knowledgeable and conversational "
                    "Bible research assistant. The user's selected Bible "
                    f"translation is {translation}. Use that translation when "
                    "quoting Scripture. Answer the user's question naturally "
                    "and directly. Preserve the meaning of the question. "
                    "Never fabricate Bible verses, quotations, chapter numbers, or references. "
                        "Identify recognizable biblical sayings accurately. The saying "
                        "about a man's foes being members of his household is Matthew "
                        "10:36, not 1 Samuel 15:23. Never invent quotation wording or "
                        "attribute it to a Bible passage. Only quote Scripture when "
                        "confident it matches the selected translation. If uncertain, "
                        "say so instead of guessing. Never invent biblical context. "
                        "Be honest when uncertain, and avoid forcing unrelated verses "
                        "into your answer."),
            },
            {
                "role": "system",
                "content": (
                    "Locally verified Scripture passages from the selected "
                    "Bible translation are provided here. Treat their text "
                    "as authoritative. Do not invent or alter Scripture. "
                    "If no verified passage is supplied, do not pretend "
                    "that a quotation has been verified. "
                    + json.dumps(passages, ensure_ascii=False)
                ),
            },
            {
                "role": "user",
                "content": question,
            },
        ],
        "temperature": 0.3,
        "max_tokens": 1200,
    }).encode("utf-8")

    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": "AutoBible-AI/1.0",
        },
        method="POST",
    )

    import time

    try:
        data = None
        last_error = None

        for attempt in range(2):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, TimeoutError,
                    ConnectionError, OSError) as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(1.5)
                else:
                    raise last_error

        answer = data["choices"][0]["message"]["content"]

        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("AI provider returned an empty answer.")

        return {
            "success": True,
            "answer": answer,
            "verified_passages": passages,
            "translation": translation,
        }, 200

    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            raw_error = exc.read(8192).decode("utf-8", errors="replace")
            parsed_error = json.loads(raw_error) if raw_error else {}
            detail = (
                parsed_error.get("error", {}).get("message")
                if isinstance(parsed_error.get("error"), dict)
                else parsed_error.get("message")
            ) or raw_error[:500]
        except Exception:
            detail = ""
        message = f"AI provider returned HTTP {exc.code}."
        if detail:
            message += " " + str(detail)
        return {"success": False, "error": message}, 502
    except Exception as exc:
        return {
            "success": False,
            "error": "AI request failed: " + str(exc),
        }, 502


# ------------------------------------------------------------
# TRANSLATION CATALOGUE
# ------------------------------------------------------------

def library_catalogue():
    import translation_manager

    local = translation_manager.list_translations()

    if not _r2_configured():
        return {
            "success": True,
            "connected": False,
            "translations": local,
            "message": "Central repository is not connected yet.",
        }

    remote = _catalogue()

    return {
        "success": True,
        "connected": True,
        "version": remote.get("version"),
        "translations": remote["translations"],
    }


# ------------------------------------------------------------
# SAFE TRANSLATION PACKAGE INSTALLER
# ------------------------------------------------------------

def install_translation(code):
    code = str(code or "").upper()

    if not code.isalnum() or len(code) > 16:
        return {
            "success": False,
            "error": "Invalid translation code.",
        }, 400

    catalogue = _catalogue()

    item = next(
        (
            entry for entry in catalogue["translations"]
            if isinstance(entry, dict)
            and str(entry.get("code", "")).upper() == code
        ),
        None,
    )

    if not item:
        return {
            "success": False,
            "error": "Translation not found.",
        }, 404

    if item.get("license_status") not in (
        "public_domain",
        "licensed",
        "verified",
    ):
        return {
            "success": False,
            "error": "This translation is not approved for redistribution.",
        }, 403

    package_key = item.get("package_key")
    expected = str(item.get("sha256", "")).lower()

    if (
        not isinstance(package_key, str)
        or not package_key
        or len(expected) != 64
        or any(c not in "0123456789abcdef" for c in expected)
    ):
        return {
            "success": False,
            "error": "Package metadata is incomplete.",
        }, 400

    response = _s3().get_object(
        Bucket=_env("AUTOBIBLE_R2_BUCKET"),
        Key=package_key,
    )

    package = response["Body"].read(150 * 1024 * 1024 + 1)

    if len(package) > 150 * 1024 * 1024:
        raise ValueError("Translation package exceeds the size limit.")

    if hashlib.sha256(package).hexdigest() != expected:
        raise ValueError("Translation package checksum verification failed.")

    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        names = archive.namelist()

        if len(names) > 100:
            raise ValueError("Package contains too many files.")

        for name in names:
            normalized = name.replace("\\", "/")
            path = PurePosixPath(normalized)

            if (
                path.is_absolute()
                or ".." in path.parts
                or normalized.startswith("/")
            ):
                raise ValueError("Unsafe path found in translation package.")

        if "manifest.json" not in names or "verses.json" not in names:
            raise ValueError(
                "Unsupported package. Expected manifest.json and verses.json."
            )

        manifest = json.loads(archive.read("manifest.json"))
        verses = json.loads(archive.read("verses.json"))

    if not isinstance(manifest, dict):
        raise ValueError("Invalid package manifest.")

    if str(manifest.get("code", "")).upper() != code:
        raise ValueError("Package translation code does not match.")

    if not isinstance(verses, list) or not verses:
        raise ValueError("Package contains no Bible verses.")

    if len(verses) > 100000:
        raise ValueError("Package contains too many verses.")

    required = (
        "book_number",
        "book_name",
        "chapter",
        "verse",
        "text",
    )

    normalized_verses = []
    seen = set()
    books = {}

    for item_verse in verses:
        if not isinstance(item_verse, dict):
            raise ValueError("Invalid verse record.")

        if not all(field in item_verse for field in required):
            raise ValueError("Verse record is missing required fields.")

        try:
            book_number = int(item_verse["book_number"])
            chapter = int(item_verse["chapter"])
            verse_number = int(item_verse["verse"])
        except (TypeError, ValueError):
            raise ValueError("Invalid numeric Bible reference.")

        book_name = str(item_verse["book_name"]).strip()
        text = str(item_verse["text"]).strip()

        if not (
            1 <= book_number <= 66
            and 1 <= chapter <= 200
            and 1 <= verse_number <= 200
        ):
            raise ValueError("Invalid Bible reference in package.")

        if not book_name or len(book_name) > 100 or not text:
            raise ValueError("Invalid book name or empty verse text.")

        reference = (book_number, chapter, verse_number)

        if reference in seen:
            raise ValueError("Duplicate verse reference in package.")

        seen.add(reference)

        if book_number in books and books[book_number]["name"] != book_name:
            raise ValueError("Inconsistent book names in package.")

        books.setdefault(book_number, {
            "name": book_name,
            "chapters": set(),
        })["chapters"].add(chapter)

        normalized_verses.append((
            code,
            book_number,
            book_name,
            chapter,
            verse_number,
            text,
        ))

    name = str(manifest.get("name") or item.get("name") or code)
    language = str(manifest.get("language") or "en")

    if len(name) > 150 or len(language) > 20:
        raise ValueError("Invalid translation metadata.")

    # The database connection context commits on success and rolls back
    # on an exception when using the project's SQLite connection.
    with database.connection() as conn:
        conn.execute("""
            INSERT INTO translations (code, name, language, installed)
            VALUES (?, ?, ?, 0)
            ON CONFLICT(code) DO UPDATE SET
                name=excluded.name,
                language=excluded.language,
                installed=0
        """, (code, name, language))

        conn.execute(
            "DELETE FROM verses WHERE translation = ?",
            (code,),
        )

        conn.execute(
            "DELETE FROM books WHERE translation = ?",
            (code,),
        )

        conn.executemany("""
            INSERT INTO verses (
                translation,
                book_number,
                book_name,
                chapter,
                verse,
                text
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, normalized_verses)

        for number, info in sorted(books.items()):
            conn.execute("""
                INSERT INTO books (
                    translation,
                    book_number,
                    name,
                    testament,
                    chapters
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                code,
                number,
                info["name"],
                "OT" if number <= 39 else "NT",
                max(info["chapters"]),
            ))

        conn.execute(
            "UPDATE translations SET installed=1 WHERE code=?",
            (code,),
        )

        conn.execute("""
            INSERT INTO translation_downloads (
                code,
                status,
                downloaded_at
            )
            VALUES (?, 'installed', ?)
            ON CONFLICT(code) DO UPDATE SET
                status='installed',
                downloaded_at=excluded.downloaded_at,
                last_error=NULL
        """, (
            code,
            datetime.now(timezone.utc).isoformat(),
        ))

    return {
        "success": True,
        "code": code,
        "verses": len(normalized_verses),
        "message": name + " installed successfully.",
    }, 200


# ------------------------------------------------------------
# API ROUTE INTEGRATION
# ------------------------------------------------------------

def _read_request_json(handler):
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except (TypeError, ValueError):
        raise ValueError("Invalid request length.")

    if length < 0 or length > 1024 * 1024:
        raise ValueError("Request body exceeds the size limit.")

    raw = handler.rfile.read(length) if length else b"{}"
    data = json.loads(raw.decode("utf-8"))

    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object.")

    return data


def install(handler_class):
    """Add optional routes while preserving existing API routes."""

    if getattr(handler_class, "_extended_services_installed", False):
        return

    original_get = handler_class.do_GET
    original_post = handler_class.do_POST

    def extended_get(self):
        from urllib.parse import urlsplit

        path = urlsplit(self.path).path.rstrip("/")

        try:
            if path == "/api/services/status":
                return self.send_json(service_status())

            if path == "/api/services/configuration":
                return self.send_json(_public_ai_config())

            if path == "/api/explore/index/status":
                from semantic_index import index_status
                from minilm_provider import MiniLMProvider

                provider = MiniLMProvider()

                return self.send_json({
                    "success": True,
                    "model": provider.status(),
                    "index": index_status(provider.model_id),
                    "job": _index_state.copy(),
                    "model_download": _model_state.copy(),
                })

            if path == "/api/library/catalogue":
                return self.send_json(library_catalogue())

        except Exception as exc:
            return self.send_json({
                "success": False,
                "error": str(exc),
            }, 503)

        return original_get(self)

    def extended_post(self):
        from urllib.parse import urlsplit

        path = urlsplit(self.path).path.rstrip("/")

        try:
            if path == "/api/services/configure-ai":
                if not _is_local_api_request(self):
                    return self.send_json({
                        "success": False,
                        "error": "AI provider settings can only be changed locally."
                    }, 403)
                data = _read_request_json(self)
                return self.send_json(_save_ai_provider_config(data))

            if path == "/api/explore/index/start":
                return self.send_json(start_index())

            if path == "/api/explore/model/install":
                return self.send_json(install_minilm_model())

            if path == "/api/explore/ask/stream":

                data = _read_request_json(self)

                return stream_explore(self, data)


            if path == "/api/explore/ask":
                data = _read_request_json(self)

                result, status = ask_explore(
                    data.get("question", ""),
                    data.get("translation", "KJV"),
                )

                return self.send_json(result, status)

            if path == "/api/library/install":
                data = _read_request_json(self)

                result, status = install_translation(
                    data.get("code")
                )

                return self.send_json(result, status)

        except Exception as exc:
            return self.send_json({
                "success": False,
                "error": str(exc),
            }, 500)

        return original_post(self)

    handler_class.do_GET = extended_get
    handler_class.do_POST = extended_post
    handler_class._extended_services_installed = True
