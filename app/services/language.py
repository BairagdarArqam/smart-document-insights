"""Which language a text is in: English, Hindi or Marathi.

Used for documents (stored on the Document) and for questions (to decide which
translations retrieval needs, and which language "auto" answers in).
"""

import re

LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "mr": "Marathi"}


def output_language(choice: str, document_languages: list[str]) -> str:
    """The language to write a report or comparison in.

    "auto" = the documents' own language when they all share one we support, else
    English. Anything other than auto, en, hi or mr returns "" (the caller refuses it).
    """
    if choice == "auto":
        shared = set(document_languages)
        only = shared.pop() if len(shared) == 1 else "en"
        return only if only in LANGUAGE_NAMES else "en"
    return choice if choice in LANGUAGE_NAMES else ""

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")
# Very common words that exist in only one of the two languages. Both are written in
# Devanagari, so the script alone can't tell Hindi from Marathi.
MARATHI_WORDS = {"आहे", "आणि", "नाही", "आहेत", "करण्यात", "हे", "तसेच", "म्हणून", "असेल", "केले"}
HINDI_WORDS = {"है", "और", "नहीं", "हैं", "के", "की", "में", "से", "को", "किया"}


def detect_language(text: str) -> str:
    """Return "hi", "mr" or "en" from the letters and common words in the text.

    Good enough for the three languages we support; anything written in Latin letters
    counts as English.
    """
    if len(DEVANAGARI.findall(text)) <= len(LATIN.findall(text)):
        return "en"
    words = re.findall(r"[\u0900-\u097F]+", text)
    marathi = sum(word in MARATHI_WORDS for word in words)
    hindi = sum(word in HINDI_WORDS for word in words)
    return "mr" if marathi > hindi else "hi"
