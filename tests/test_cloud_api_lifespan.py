from __future__ import annotations

from fastapi.testclient import TestClient

from iras import cloud_api


def test_cloud_api_uses_lifespan_for_startup_and_shutdown(monkeypatch):
    calls: list[str] = []

    monkeypatch.setattr(cloud_api, "v5_startup_event", lambda: calls.append("startup"))
    monkeypatch.setattr(cloud_api, "shutdown_event", lambda: calls.append("shutdown"))

    with TestClient(cloud_api.app) as client:
        assert calls == ["startup"]
        resp = client.get("/health")
        assert resp.status_code == 200

    assert calls == ["startup", "shutdown"]
