"""Read-only, strict model-value view, independent of evidence validation.

This does not repair a response, alter runtime validation, or establish factual
correctness. Its only permission is comparing complete, type-valid returned
values despite citation/audit failures. Raw and historical artifacts stay intact.
"""
import json
import math


VERSION = "content-review-v1.0"


def strict_json(text):
    """Reject duplicate keys, nonfinite constants and overflowing JSON numbers."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def constant(_value):
        raise ValueError("Nonfinite JSON number")

    result = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)

    def finite(value):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Nonfinite JSON number")
        if isinstance(value, dict):
            for child in value.values():
                finite(child)
        elif isinstance(value, list):
            for child in value:
                finite(child)
    finite(result)
    return result


