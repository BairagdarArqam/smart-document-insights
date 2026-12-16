"""Keep the hand-written notes of a results file when an eval script rewrites it.

The scripts regenerate their tables on every run. Anything from a "## Notes" heading to
the end of the old file (decisions, known regressions, the map-model choice) is copied
to the end of the new one, so a rerun replaces the numbers but never the reasoning."""

from pathlib import Path

NOTES_HEADING = "\n## Notes\n"


def kept_notes(path: Path) -> str:
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    at = text.find(NOTES_HEADING)
    return text[at:] if at != -1 else ""
