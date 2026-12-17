import uuid
from config import INSTALLATION_ID_PATH

def get_installation_id():
    if INSTALLATION_ID_PATH.exists():
        value = INSTALLATION_ID_PATH.read_text(
            encoding="utf-8"
        ).strip()
        if value:
            return value

    value = str(uuid.uuid4())
    INSTALLATION_ID_PATH.write_text(value, encoding="utf-8")
    return value
