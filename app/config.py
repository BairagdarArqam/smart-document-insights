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
# JSON calls (map, reduce, section detection, translation) on gpt-oss models: with the
# default reasoning effort the model can spend its whole reply budget thinking and send
# no JSON at all (Groq then answers 400 "json_validate_failed"). Extraction needs little
# reasoning, so these calls use "low" effort and a larger reply budget. Answers keep the default.
JSON_REASONING_EFFORT: str = os.getenv("JSON_REASONING_EFFORT", "low")
JSON_MAX_TOKENS: int = _int("JSON_MAX_TOKENS", 4096)
# The model for the Overview's "map" step (reading the document part by part). Groq
# counts its daily request limit per model, so a second model gives the map step its own
# quota. gpt-oss-20b, chosen on 17 Dec 2026 from eval/overview.py: fact recall equal to the
# main model (73% vs 74%), and every Overview then costs the main model's quota 1 request
# (the reduce) instead of up to 5. See "Choosing the map model" in eval/results/overview.md.
MAP_MODEL: str = os.getenv("MAP_MODEL", "openai/gpt-oss-20b")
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
# All files of one upload together. Cloud Run refuses any request over 32 MiB before it
# reaches the app (with its own error page), so stay under that with a friendly message.
MAX_UPLOAD_MB: int = _int("MAX_UPLOAD_MB", 30)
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

# --- Overview (map-reduce) ---
# At most this many "map" calls per document. Short documents are read completely; for
# long ones the highest-ranked parts are read (plus the first part, which names the
# parties and dates), and the Overview says how much it covered.
OVERVIEW_MAX_MAP_CALLS: int = _int("OVERVIEW_MAX_MAP_CALLS", 4)
# One part = consecutive chunks up to about this many tokens. Groq's free tier allows
# 8,000 tokens a minute per model, and a call needs room for the prompt and the reply.
MAP_PART_TOKENS: int = _int("MAP_PART_TOKENS", 3000)
# The reduce call summarises this many top-ranked sections, each from up to this much text.
OVERVIEW_TOP_SECTIONS: int = _int("OVERVIEW_TOP_SECTIONS", 5)
REDUCE_SECTION_CHARS: int = _int("REDUCE_SECTION_CHARS", 1500)
# Section detection reads the first few chunks of a document.
# Upper limits on what one Overview shows, after merging duplicates.
OVERVIEW_MAX_FACTS: int = _int("OVERVIEW_MAX_FACTS", 40)
OVERVIEW_MAX_WARNINGS: int = _int("OVERVIEW_MAX_WARNINGS", 10)
DETECT_CHUNKS: int = _int("DETECT_CHUNKS", 3)
DETECT_CHUNK_CHARS: int = _int("DETECT_CHUNK_CHARS", 1500)
# Section ranking: score = 0.35 C + 0.25 D + 0.25 K + 0.15 Q (see docs/PLAN.md, Ranking).
RANK_WEIGHTS: dict[str, float] = {"C": 0.35, "D": 0.25, "K": 0.25, "Q": 0.15}
# Each answered question counts once for the sections of its top chunks (signal Q).
QUESTION_HIT_CHUNKS: int = _int("QUESTION_HIT_CHUNKS", 3)

# --- Reports ---
# Each heading's question is searched; this many top chunks per heading are sent.
REPORT_CHUNKS_PER_HEADING: int = _int("REPORT_CHUNKS_PER_HEADING", 3)
# All sources of one report go into one LLM call, so they must fit Groq's 8,000 tokens a
# minute together with the reply.
REPORT_MAX_SOURCE_TOKENS: int = _int("REPORT_MAX_SOURCE_TOKENS", 5000)
REPORT_MAX_DOCS: int = _int("REPORT_MAX_DOCS", 5)

# --- Compare ---
# A chunk of A and a chunk of B are "the same part" when each is the other's most similar
# chunk and the similarity is at least this. Measured on 16 Dec 2026: the service
# agreement v1/v2 pairs score 0.95 to 0.999, while v1 against the unrelated NDA still has
# mutual best pairs at 0.89 to 0.92 (contracts share boilerplate).
COMPARE_MATCH_MIN: float = _float("COMPARE_MATCH_MIN", 0.93)
# Changed and one-sided parts go into one LLM call; this caps their size (like reports).
COMPARE_MAX_SOURCE_TOKENS: int = _int("COMPARE_MAX_SOURCE_TOKENS", 5000)

# --- Logging ---
# DEBUG also logs each /ask step: translations made, top similarity, threshold decision.
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()

# --- Local storage ---
CHROMA_DIR: str = os.getenv("CHROMA_DIR", "chroma_data")
SQLITE_PATH: str = os.getenv("SQLITE_PATH", "data.sqlite")

# Workspaces idle for this many days are deleted by the cleanup job.
WORKSPACE_TTL_DAYS: int = _int("WORKSPACE_TTL_DAYS", 7)
# The cleanup runs inside ordinary requests, at most this often. There is no scheduler:
# on Cloud Run the CPU only runs during requests, so a request is the place to do it.
CLEANUP_EVERY_MINUTES: int = _int("CLEANUP_EVERY_MINUTES", 60)
