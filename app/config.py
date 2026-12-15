"""All settings in one place.

Every value can be changed with an environment variable (or a line in `.env`).
Nothing here fails when a key is missing, so tests and CI run with no `.env` at all.
"""

import os

from dotenv import load_dotenv

# Read `.env` if it exists. Real environment variables win over the file.
load_dotenv()


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# --- LLM (Groq) ---
# Empty by default: only the code that actually calls Groq should complain.
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
# The groq client retries rate-limit and server errors this many times, waiting longer each time.
LLM_MAX_RETRIES: int = _int("LLM_MAX_RETRIES", 2)
LLM_TIMEOUT_SECONDS: int = _int("LLM_TIMEOUT_SECONDS", 60)

# --- Embeddings ---
EMBED_MODEL: str = os.getenv("EMBED_MODEL", "intfloat/multilingual-e5-small")
EMBED_DIM: int = 384  # fixed by the model, so not an env var
# Chunks embedded per step. Bigger is a little faster but uses more memory.
EMBED_BATCH_SIZE: int = _int("EMBED_BATCH_SIZE", 32)

# --- Chunking and retrieval ---
CHUNK_SIZE: int = _int("CHUNK_SIZE", 1200)
CHUNK_OVERLAP: int = _int("CHUNK_OVERLAP", 200)
TOP_K: int = _int("TOP_K", 8)
# Documents with no headings are grouped into sections of this many chunks for ranking.
CHUNKS_PER_SECTION: int = _int("CHUNKS_PER_SECTION", 5)
# Below this cosine similarity we say "not found" and skip the LLM entirely.
# Picked with eval/threshold.py (15 Dec 2026): every answerable eval question has a best
# chunk at 0.771 or above, so 0.76 never blocks one. Unanswerable eval questions score
# just as high (they ask about the same document), so the threshold only stops clearly
# off-topic questions; the LLM's NOT_FOUND rule handles the near misses.
SIMILARITY_THRESHOLD: float = _float("SIMILARITY_THRESHOLD", 0.76)
# Hybrid search: BM25 keyword search next to vector search, merged with reciprocal rank
# fusion. Keywords catch exact strings (clause 7.2, Rs 5,00,000, EBITDA) that vector
# search ranks too low. The similarity threshold still looks only at the vector score.
ENABLE_HYBRID: bool = _bool("ENABLE_HYBRID", True)
# Reciprocal rank fusion: a chunk scores 1 / (RRF_K + rank) in each list it is in.
# 60 is the usual value; it stops one first place from outweighing two good ranks.
RRF_K: int = _int("RRF_K", 60)
# Cross-language search: translate the question into the other languages of the
# documents searched and search each language with its own version. Off by default: it
# costs an extra LLM call per question, and the free Groq tier allows about 100 calls a
# day. Off, every question is searched as typed (Hindi/Marathi questions about Hindi/
# Marathi documents work fine; English questions about them can be missed in a mixed
# library, see eval/results/retrieval.md).
ENABLE_TRANSLATION: bool = _bool("ENABLE_TRANSLATION", False)
# Longer questions are refused: they cost tokens and are usually pasted documents.
MAX_QUESTION_CHARS: int = _int("MAX_QUESTION_CHARS", 1000)

# --- Uploads ---
MAX_FILE_MB: int = _int("MAX_FILE_MB", 20)
MAX_FILES_PER_UPLOAD: int = _int("MAX_FILES_PER_UPLOAD", 5)
# A PDF page with less text than this is treated as a scanned image (OCR in Phase 5).
MIN_PAGE_CHARS: int = _int("MIN_PAGE_CHARS", 20)
# Find tables in PDFs and write them as rows with their header. It costs about half a
# second for each page that has drawn lines, so it can be switched off.
DETECT_TABLES: bool = _bool("DETECT_TABLES", True)

# --- Rate limits (requests per IP per hour) ---
RATE_LIMIT_UPLOAD: int = _int("RATE_LIMIT_UPLOAD", 10)
RATE_LIMIT_OVERVIEW: int = _int("RATE_LIMIT_OVERVIEW", 20)
RATE_LIMIT_ASK: int = _int("RATE_LIMIT_ASK", 60)
RATE_LIMIT_REPORT: int = _int("RATE_LIMIT_REPORT", 10)
RATE_LIMIT_COMPARE: int = _int("RATE_LIMIT_COMPARE", 10)

# --- Logging ---
# DEBUG also logs each /ask step: translations made, top similarity, threshold decision.
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()

# --- Local storage ---
CHROMA_DIR: str = os.getenv("CHROMA_DIR", "chroma_data")
SQLITE_PATH: str = os.getenv("SQLITE_PATH", "data.sqlite")

# Workspaces idle for this many days are deleted by the cleanup job.
WORKSPACE_TTL_DAYS: int = _int("WORKSPACE_TTL_DAYS", 7)
