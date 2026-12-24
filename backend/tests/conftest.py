"""Shared test authentication helpers keeping all Phase 1-6 functional suites authenticated."""
from __future__ import annotations

import secrets
from fastapi.testclient import TestClient


def bootstrap_and_login_admin(
    client: TestClient,
    *,
    username: str = "test_admin",
    password: str | None = None,
) -> str:
    pw = password or f"Admin-{secrets.token_urlsafe(8)}9!"
    b_res = client.post(
        "/api/auth/bootstrap",
        json={"username": username, "full_name": "Test Administrator", "password": pw},
    )
    assert b_res.status_code in (201, 403), b_res.text
    login_client(client, username, pw)
    return pw


def login_client(client: TestClient, username: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    body = res.json()
    client.headers["X-CSRF-Token"] = body["csrf_token"]
    return body
