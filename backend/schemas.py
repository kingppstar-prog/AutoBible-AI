import json

class ValidationError(ValueError):
    pass

def parse_json_body(raw):
    if not raw:
        return {}

    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValidationError("Invalid JSON request body")

    if not isinstance(value, dict):
        raise ValidationError("Request body must be a JSON object")

    return value

def require_string(data, field, max_length=5000):
    value = data.get(field)

    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} is required")

    value = value.strip()

    if len(value) > max_length:
        raise ValidationError(f"{field} is too long")

    return value

def optional_string(data, field, default="", max_length=5000):
    value = data.get(field, default)

    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text")

    value = value.strip()

    if len(value) > max_length:
        raise ValidationError(f"{field} is too long")

    return value

def require_integer(data, field, minimum=1, maximum=99999):
    value = data.get(field)

    if isinstance(value, bool):
        raise ValidationError(f"{field} must be an integer")

    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be an integer")

    if not minimum <= number <= maximum:
        raise ValidationError(f"{field} is outside the allowed range")

    return number
