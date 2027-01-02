from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def cloud(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    from iras import cloud_api

    return cloud_api


def test_cloud_api_uses_lifespan_for_startup_and_shutdown(cloud, monkeypatch):
    calls: list[str] = []

    monkeypatch.setattr(cloud, "v5_startup_event", lambda: calls.append("startup"))
    monkeypatch.setattr(cloud, "shutdown_event", lambda: calls.append("shutdown"))

    with TestClient(cloud.app) as client:
        assert calls == ["startup"]
        resp = client.get("/health")
        assert resp.status_code == 200

    assert calls == ["startup", "shutdown"]

    # Repeated lifespan entry/exit remains safe and ordered.
    calls.clear()
    with TestClient(cloud.app) as client:
        assert calls == ["startup"]
        resp = client.get("/health")
        assert resp.status_code == 200

    assert calls == ["startup", "shutdown"]
