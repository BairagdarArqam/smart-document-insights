"""The Dockerfile and .dockerignore keep the choices Cloud Run depends on. Docker itself
isn't needed: these read the files (the image is built by docker or Cloud Build)."""

import re
from pathlib import Path

from app import config

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
IGNORED = [line.strip() for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
           if line.strip() and not line.startswith("#")]


def test_torch_is_the_cpu_build_installed_before_the_app():
    cpu = DOCKERFILE.index("download.pytorch.org/whl/cpu torch==")
    assert cpu < DOCKERFILE.index('pip install ".[ml]"')


def test_the_model_is_downloaded_at_build_time_and_never_at_runtime():
    assert f"ARG EMBED_MODEL={config.EMBED_MODEL}" in DOCKERFILE
    assert "SentenceTransformer('${EMBED_MODEL}')" in DOCKERFILE
    assert "HF_HUB_OFFLINE=1" in DOCKERFILE


def test_data_lives_in_tmp_and_the_server_trusts_the_proxy_for_client_ips():
    assert "CHROMA_DIR=/tmp/data/chroma" in DOCKERFILE
    assert "SQLITE_PATH=/tmp/data/data.sqlite" in DOCKERFILE
    command = DOCKERFILE[DOCKERFILE.index("CMD"):]
    for flag in ("--port ${PORT}", "--workers 1", "--proxy-headers", "--forwarded-allow-ips"):
        assert flag in command


def test_the_container_does_not_run_as_root():
    users = re.findall(r"^USER (\S+)", DOCKERFILE, re.M)
    assert users and users[-1] != "root"


def test_secrets_and_local_data_never_go_into_the_image():
    for pattern in (".env", "venv/", "chroma_data/", "*.sqlite", ".git/", "CLAUDE.md"):
        assert pattern in IGNORED
    assert not any(p.rstrip("/") in ("app", "app/static") for p in IGNORED)


def test_the_app_needs_nothing_from_the_folders_left_out():
    left_out = ("eval", "tests", "scripts")
    for path in (ROOT / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for folder in left_out:
            assert not re.search(rf"^\s*(from|import) {folder}\b", text, re.M), (path, folder)
