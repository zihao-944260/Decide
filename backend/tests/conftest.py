from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client():
    settings = Settings(
        database_url="sqlite:///:memory:",
        db_auto_create=True,
        db_echo=False,
        auth_mode="header",
        scheduler_enabled=False,
        scheduler_token="test-token",
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def call(client: TestClient, fn: str, action: str, payload=None, open_id="alice"):
    headers = {} if open_id is None else {"X-Trusted-OpenId": open_id}
    return client.post(f"/api/{fn}/{action}", json={} if payload is None else payload, headers=headers)


def plan_payload(**overrides):
    payload = {
        "title": "测试计划",
        "blocks": [{"id": "b1", "type": "text", "text": "正文", "level": 1, "align": "left"}],
        "images": [],
        "deadline": int(time.time() * 1000) + 3_600_000,
        "optionsEnabled": False,
        "options": [],
    }
    payload.update(overrides)
    return payload


def create_plan(client: TestClient, open_id="author", **overrides):
    login = call(client, "user", "login", {}, open_id).json()
    assert login["code"] == 0, login
    response = call(client, "plan", "create", plan_payload(**overrides), open_id)
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0, body
    return body["data"]["planId"]
