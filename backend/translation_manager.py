from database import connection
from translation_catalog import seed_catalog, list_catalog

SUPPORTED_TRANSLATIONS = {
    code: {"name": name, "language": "en"}
    for code, name, _ in [
        ("KJV", "King James Version", ""),
        ("NKJV", "New King James Version", ""),
        ("NIV", "New International Version", ""),
        ("RSV", "Revised Standard Version", ""),
        ("AMP", "Amplified Bible", ""),
        ("NLT", "New Living Translation", ""),
        ("GNT", "Good News Translation", ""),
        ("MSG", "The Message", ""),
        ("ESV", "English Standard Version", ""),
        ("NASB", "New American Standard Bible", ""),
        ("CSB", "Christian Standard Bible", ""),
        ("HCSB", "Holman Christian Standard Bible", ""),
        ("CEV", "Contemporary English Version", ""),
        ("NET", "New English Translation", ""),
        ("NRSVUE", "New Revised Standard Version Updated Edition", ""),
    ]
}


def register_translation(code, name=None, language="en"):
    """Register catalogue metadata without claiming Bible text is installed."""
    code = code.strip().upper()
    if not code:
        raise ValueError("Translation code is required")

    name = name or SUPPORTED_TRANSLATIONS.get(
        code, {"name": code}
    )["name"]

    with connection() as db:
        db.execute("""
            INSERT INTO translations (code, name, language, installed)
            VALUES (?, ?, ?, 0)
            ON CONFLICT(code) DO UPDATE SET
                name=excluded.name,
                language=excluded.language
        """, (code, name, language))

        db.execute("""
            INSERT OR IGNORE INTO translation_downloads (code, status)
            VALUES (?, 'not_installed')
        """, (code,))

    return get_translation(code)

def get_translation(code):
    with connection() as db:
        row = db.execute(
            "SELECT * FROM translations WHERE code=?",
            (code.strip().upper(),)
        ).fetchone()
        return dict(row) if row else None


def list_translations():
    """Return the catalogue, including genuine installation status."""
    return list_catalog()


def list_installed_translations():
    return [
        item for item in list_catalog()
        if item.get("installed")
    ]


def is_installed(code):
    code = code.strip().upper()
    with connection() as db:
        row = db.execute("""
            SELECT t.installed, COUNT(v.id) AS verse_count
            FROM translations t
            LEFT JOIN verses v ON v.translation=t.code
            WHERE t.code=?
            GROUP BY t.code, t.installed
        """, (code,)).fetchone()

    return bool(
        row and row["installed"] == 1 and row["verse_count"] > 0
    )

def get_preference(mode="ai"):
    key = (
        "ai_translation"
        if mode.lower() == "ai"
        else "manual_translation"
    )
    with connection() as db:
        row = db.execute(
            "SELECT setting_value FROM app_settings WHERE setting_key=?",
            (key,)
        ).fetchone()
    return row["setting_value"] if row else "KJV"

def set_preference(mode, code):
    mode = mode.lower()
    code = code.strip().upper()

    if mode not in ("ai", "manual"):
        raise ValueError("Mode must be ai or manual")

    if not is_installed(code):
        raise ValueError(
            f"{code} is not installed on this computer"
        )

    key = f"{mode}_translation"

    with connection() as db:
        db.execute("""
            INSERT INTO app_settings (setting_key, setting_value)
            VALUES (?, ?)
            ON CONFLICT(setting_key) DO UPDATE SET
                setting_value=excluded.setting_value,
                updated_at=CURRENT_TIMESTAMP
        """, (key, code))

    return {"mode": mode, "translation": code}


def initialize_translation_system():
    seed_catalog()

    with connection() as db:
        for key in ("ai_translation", "manual_translation"):
            db.execute("""
                INSERT OR IGNORE INTO app_settings
                    (setting_key, setting_value)
                VALUES (?, 'KJV')
            """, (key,))

    return {
        "catalogue_entries": len(list_catalog()),
        "ai_default": get_preference("ai"),
        "manual_default": get_preference("manual"),
    }

