"""
RFC 8259 Compliant JSON Utilities.

Ensures strict JSON standard compliance across all serialization and deserialization:
- Replaces non-finite floats (NaN, Infinity, -Infinity) with None (null in JSON).
- Enforces allow_nan=False on dumps to prevent corrupt output.
- Self-heals legacy JSON strings containing unquoted NaN/Infinity.
"""

import json
import math
import re
from typing import Any

# Regex pattern matching unquoted NaN, Infinity, -Infinity in JSON contexts
_NON_FINITE_REGEX = re.compile(r'(?<=[:\[,\s])(?:NaN|Infinity|-Infinity)(?=[,\}\]\s])')


def sanitize_for_json(val: Any) -> Any:
    """
    Recursively sanitize any Python structure so that all non-finite floats
    (NaN, Inf, -Inf) are converted to None (null in JSON), and NumPy / set / path
    types are converted to JSON-serializable structures.
    """
    if val is None or isinstance(val, (str, bool, int)):
        return val

    # Handle float and NumPy floating types
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return None
        return val

    # Handle NumPy scalars if numpy is imported or value has .item()
    if hasattr(val, "item") and callable(getattr(val, "item")):
        try:
            scalar = val.item()
            return sanitize_for_json(scalar)
        except Exception:
            pass

    if isinstance(val, dict):
        return {str(k): sanitize_for_json(v) for k, v in val.items()}

    if isinstance(val, (list, tuple, set)):
        return [sanitize_for_json(item) for item in val]

    # Leave other types to json.dumps default serializer (e.g. Path, UUID)
    return val


def safe_json_dumps(obj: Any, **kwargs) -> str:
    """
    Serialize obj to an RFC 8259 compliant JSON formatted str.
    Guarantees allow_nan=False and sanitizes non-finite floats to null.
    """
    clean_obj = sanitize_for_json(obj)
    kwargs.setdefault("default", str)
    kwargs.setdefault("ensure_ascii", False)
    kwargs["allow_nan"] = False

    try:
        return json.dumps(clean_obj, **kwargs)
    except (ValueError, TypeError):
        # Fallback with deeper sanitization if needed
        cleaner_obj = sanitize_for_json(clean_obj)
        return json.dumps(cleaner_obj, default=str, ensure_ascii=kwargs.get("ensure_ascii", False), allow_nan=False)


def safe_json_loads(text: str, **kwargs) -> Any:
    """
    Deserialize text (a str instance containing a JSON document) to a Python object.
    Self-heals non-standard unquoted NaN / Infinity tokens and sanitizes the result.
    """
    if not text or not text.strip():
        return None

    try:
        data = json.loads(text, **kwargs)
    except (json.JSONDecodeError, ValueError):
        # Self-heal unquoted NaN / Infinity in JSON text
        healed_text = _NON_FINITE_REGEX.sub('null', text)
        data = json.loads(healed_text, **kwargs)

    return sanitize_for_json(data)
