"""Section packs: what the Overview extracts and how sections are ranked, per domain.

Each pack is one folder with four small files:
- schema.py     FACT_KINDS: the kinds of fact to extract, with a short description each
- prompts.py    NAME, FOCUS (what matters in this kind of document), WARNING_FOCUS
- keywords.py   KEYWORDS: word starts that signal obligations, risks or findings (signal K)
- questions.py  STARTER_QUESTIONS shown in Ask
legal/ also has reference.py, the checked list of Indian Acts.
Adding a new section (say Medical) means adding one folder and one line in PACKS.
"""

from importlib import import_module

from pydantic import BaseModel

from app.schemas import Section

SECTIONS: tuple[Section, ...] = ("legal", "research", "financial", "business", "general")


class SectionPack(BaseModel):
    key: Section
    name: str
    focus: str
    warning_focus: str
    fact_kinds: dict[str, str]
    keywords: list[str]
    starter_questions: list[str]
    uses_acts: bool  # legal only: pick related Acts from our checked list


def _load(key: Section) -> SectionPack:
    schema = import_module(f"app.sections.{key}.schema")
    prompts = import_module(f"app.sections.{key}.prompts")
    keywords = import_module(f"app.sections.{key}.keywords")
    questions = import_module(f"app.sections.{key}.questions")
    return SectionPack(
        key=key,
        name=prompts.NAME,
        focus=prompts.FOCUS,
        warning_focus=prompts.WARNING_FOCUS,
        fact_kinds=schema.FACT_KINDS,
        keywords=keywords.KEYWORDS,
        starter_questions=questions.STARTER_QUESTIONS,
        uses_acts=key == "legal",
    )


PACKS: dict[str, SectionPack] = {key: _load(key) for key in SECTIONS}


def get_pack(section: str) -> SectionPack:
    """The pack for a section; anything unknown gets the general pack."""
    return PACKS.get(section, PACKS["general"])
