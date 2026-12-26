"""Tests for POST /api/auth/login.

Covers:
- successful login with a valid demo account (200 + JWT + user payload)
- invalid password (401, no token)
- unknown username (401, no token)

These tests use the real SQLite database read-only for the demo accounts and
never print or assert on password hashes or the JWT secret.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)

DEMO_ADMIN = {"username": "admin", "password": "Admin@123"}


def test_login_success_returns_token_and_user():
    resp = client.post("/api/auth/login", json=DEMO_ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert body["expires_in"] > 0
    assert body["user"]["username"] == "admin"
    assert body["user"]["role"] == "admin"
    # Never expose the password hash in the response.
    assert "password_hash" not in resp.text
    assert "scrypt$" not in resp.text


def test_login_invalid_password_returns_401():
    resp = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "DefinitelyWrong999"},
    )
    assert resp.status_code == 401
    assert "access_token" not in resp.text


def test_login_unknown_user_returns_401():
    resp = client.post(
        "/api/auth/login",
        json={"username": "no_such_user_xyz", "password": "Whatever123"},
    )
    assert resp.status_code == 401
    assert "access_token" not in resp.text


def test_login_token_is_usable_for_protected_endpoint():
    login = client.post("/api/auth/login", json=DEMO_ADMIN)
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "admin"