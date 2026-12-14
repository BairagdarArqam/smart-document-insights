"""Tests for main.py: health, error handlers and the workspace header."""

import uuid

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient

from app.errors import AppError
from app.main import app, get_meta_store, get_vector_store, get_workspace_id
from tests.fakes import InMemoryMetaStore, InMemoryVectorStore


# Test-only routes that trigger each kind of error.
router = APIRouter()


@router.get("/_test/app-error")
def _raise_app_error():
    raise AppError("That file is too big.", status_code=413)


@router.get("/_test/crash")
def _crash():
    raise RuntimeError("secret internal detail")


@router.get("/_test/workspace")
def _workspace(workspace_id: str = Depends(get_workspace_id)):
    return {"workspace_id": workspace_id}


# Put the test routes first: the static files mount at "/" would otherwise catch them.
app.router.routes[0:0] = router.routes


@pytest.fixture
def client():
    app.dependency_overrides[get_vector_store] = InMemoryVectorStore
    app.dependency_overrides[get_meta_store] = InMemoryMetaStore
    # No `with` block: the startup hook (real Chroma + SQLite) does not run.
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_app_error_becomes_its_plain_text_message(client):
    response = client.get("/_test/app-error")
    assert response.status_code == 413
    assert response.text == "That file is too big."


def test_unexpected_error_hides_the_details(client):
    response = client.get("/_test/crash")
    assert response.status_code == 500
    assert "secret" not in response.text


def test_valid_workspace_header_is_accepted(client):
    ws = str(uuid.uuid4())
    response = client.get("/_test/workspace", headers={"X-Workspace-Id": ws})
    assert response.json() == {"workspace_id": ws}


@pytest.mark.parametrize("headers", [{}, {"X-Workspace-Id": ""}, {"X-Workspace-Id": "abc"}])
def test_missing_or_bad_workspace_header_is_rejected(client, headers):
    response = client.get("/_test/workspace", headers=headers)
    assert response.status_code == 400
