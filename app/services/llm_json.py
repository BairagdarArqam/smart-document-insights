"""Lenient parsing of the LLM's JSON replies.

The LLM sometimes sends a number where we want text, a list instead of one string, or
null. Rather than fail the whole reply, these helpers turn such values into plain text,
and Pydantic still checks the overall shape.
"""

import json
import re
from typing import Annotated

from pydantic import BeforeValidator


def as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return ", ".join(part for part in (as_text(v) for v in value) if part)
    if isinstance(value, dict):
        return ", ".join(f"{k}: {as_text(v)}" for k, v in value.items() if v is not None)
    return json.dumps(value, ensure_ascii=False)


# A str field that accepts anything and turns it into text.
Text = Annotated[str, BeforeValidator(as_text)]


def only_objects(value) -> list:
    """For list fields: drop nulls and anything that isn't a JSON object."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


ObjectList = BeforeValidator(only_objects)


def source_label(value: str) -> str:
    """ "[S3]", "s3", "S 3" or "3" all mean the source label "S3"."""
    digits = re.search(r"\d+", value or "")
    return f"S{int(digits.group())}" if digits else ""


def risk_level(value: str) -> str:
    """ "high risk", "HIGH", "critical" -> "High"; unknown -> "Medium"."""
    text = (value or "").lower()
    if "high" in text or "critical" in text or "severe" in text:
        return "High"
    if "low" in text or "minor" in text:
        return "Low"
    return "Medium"
