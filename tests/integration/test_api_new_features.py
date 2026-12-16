"""
Integration tests for the Batch Ingest and Log Fold API endpoints.
Uses FastAPI TestClient (no real server needed).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from wiki.main import create_app


@pytest.fixture
def client():
    app = create_app()
    return TestClient(app)


# ── Batch Ingest API ──────────────────────────────────────────────────────────

class TestBatchIngestAPI:
    def test_batch_endpoint_exists(self, client: TestClient):
        """Endpoint /api/ingest/batch must exist (not 404/405)."""
        resp = client.post("/api/ingest/batch", json={
            "project_id": "nonexistent",
            "source_paths": ["raw/a.md"]
        })
        # 404 because the project does not exist — but not 405 (Method Not Allowed)
        assert resp.status_code != 405

    def test_batch_validation_empty_list(self, client: TestClient):
        """Empty source_paths → 422 Unprocessable Entity."""
        resp = client.post("/api/ingest/batch", json={
            "project_id": "any",
            "source_paths": []
        })
        assert resp.status_code == 422

    def test_batch_validation_too_many_files(self, client: TestClient):
        """More than 50 files → the project must be validated first (404 because no project)."""
        resp = client.post("/api/ingest/batch", json={
            "project_id": "nonexistent",
            "source_paths": [f"raw/file{i}.md" for i in range(51)],
        })
        # 404 project validation runs before the 400 size check
        assert resp.status_code in (400, 404)

    def test_batch_project_not_found(self, client: TestClient):
        resp = client.post("/api/ingest/batch", json={
            "project_id": "does-not-exist",
            "source_paths": ["raw/a.md", "raw/b.md"],
        })
        assert resp.status_code == 404

    def test_single_ingest_still_works(self, client: TestClient):
        """POST /api/ingest still works normally after adding the batch endpoint."""
        resp = client.post("/api/ingest", json={
            "project_id": "nonexistent",
            "source_path": "raw/a.md",
        })
        assert resp.status_code in (202, 404, 503)


# ── Log Fold API ──────────────────────────────────────────────────────────────

class TestLogFoldAPI:
    def test_fold_endpoint_exists(self, client: TestClient):
        resp = client.post("/api/log/fold/nonexistent", json={})
        assert resp.status_code != 405

    def test_fold_project_not_found(self, client: TestClient):
        resp = client.post("/api/log/fold/does-not-exist", json={"k": 4})
        assert resp.status_code == 404

    def test_list_folds_endpoint_exists(self, client: TestClient):
        resp = client.get("/api/log/folds/nonexistent")
        assert resp.status_code != 405

    def test_list_folds_project_not_found(self, client: TestClient):
        resp = client.get("/api/log/folds/does-not-exist")
        assert resp.status_code == 404

    def test_fold_k_validation(self, client: TestClient):
        """k must be within [1, 6]."""
        resp = client.post("/api/log/fold/any", json={"k": 0})
        assert resp.status_code == 422

        resp = client.post("/api/log/fold/any", json={"k": 7})
        assert resp.status_code == 422

    def test_fold_default_k(self, client: TestClient):
        """Request without k → use default k=4 (does not raise an error about field k)."""
        resp = client.post("/api/log/fold/nonexistent", json={})
        # 404 because the project does not exist, not 422
        assert resp.status_code == 404


# ── Research API — multi-round ────────────────────────────────────────────────

class TestResearchAPIMultiRound:
    def test_research_project_not_found(self, client: TestClient):
        resp = client.post("/api/research", json={
            "project_id": "nonexistent",
            "topic": "Machine Learning",
        })
        assert resp.status_code == 404

    def test_research_endpoint_exists(self, client: TestClient):
        """POST /api/research must exist and accept requests."""
        resp = client.post("/api/research", json={
            "project_id": "nonexistent-project",
            "topic": "AI",
        })
        # 404 because the project does not exist — not 405 Method Not Allowed
        assert resp.status_code != 405
        assert resp.status_code == 404


# ── Lint API — enhanced checks ────────────────────────────────────────────────

class TestStructuralLintAPI:
    def test_structural_lint_project_not_found(self, client: TestClient):
        resp = client.get("/api/lint/nonexistent/structural")
        assert resp.status_code == 404

    def test_structural_lint_returns_list(self, client: TestClient, tmp_path, monkeypatch):
        """With a valid project but no wiki pages → returns []."""
        from wiki.infra.project_store import ProjectStore
        from wiki.domain.models import WikiProject
        import asyncio

        project = WikiProject(id="test-proj", name="Test", path=str(tmp_path))

        async def mock_get(pid):
            if pid == "test-proj":
                return project
            return None

        monkeypatch.setattr(ProjectStore, "get_project", staticmethod(mock_get))

        resp = client.get("/api/lint/test-proj/structural")
        assert resp.status_code == 200
        assert resp.json() == []
