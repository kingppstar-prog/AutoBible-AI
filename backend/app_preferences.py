"""Persistent application preferences."""

from database import connection

DEFAULTS = {
    "automatic_projection": "false",
    "verse_recognition": "true",
    "event_recognition": "true",
}


def initialize_settings():
    with connection() as db:
        for key, value in DEFAULTS.items():
            db.execute(
                """
                INSERT OR IGNORE INTO app_settings
                    (setting_key, setting_value)
                VALUES (?, ?)
                """,
                (key, value),
            )


def get_settings():
    initialize_settings()

    with connection() as db:
        rows = db.execute(
            "SELECT setting_key, setting_value FROM app_settings"
        ).fetchall()

    stored = {row["setting_key"]: row["setting_value"] for row in rows}

    return {
        "success": True,
        "automatic_projection":
            stored.get("automatic_projection", "false").lower() == "true",
        "verse_recognition":
            stored.get("verse_recognition", "true").lower() == "true",
        "event_recognition":
            stored.get("event_recognition", "true").lower() == "true",
    }


def set_settings(values):
    allowed = set(DEFAULTS)

    if not isinstance(values, dict) or not values:
        raise ValueError("Provide at least one setting.")

    for key, value in values.items():
        if key not in allowed:
            raise ValueError(f"Unknown setting: {key}")
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false.")

    with connection() as db:
        for key, value in values.items():
            db.execute(
                """
                INSERT INTO app_settings
                    (setting_key, setting_value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(setting_key) DO UPDATE SET
                    setting_value = excluded.setting_value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (key, str(value).lower()),
            )

    return get_settings()


def set_automatic_projection(enabled):
    return set_settings({"automatic_projection": enabled})
