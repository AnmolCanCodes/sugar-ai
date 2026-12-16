# Copyright (C) 2026 Sugar Labs, Inc.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""Tests for the admin-only model change endpoint."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import settings
from app.routes import api as api_routes


def make_client(monkeypatch):
    monkeypatch.setattr(
        settings,
        "API_KEYS",
        {
            "admin-key": {"name": "admin", "can_change_model": True},
            "user-key": {"name": "user", "can_change_model": False},
        },
    )
    monkeypatch.setattr(settings, "MODEL_CHANGE_PASSWORD", "correct-password")
    monkeypatch.setattr(api_routes, "agent", None)

    app = FastAPI()
    app.include_router(api_routes.router)
    return TestClient(app)


def test_change_model_requires_api_key_header(monkeypatch):
    client = make_client(monkeypatch)
    response = client.post(
        "/change-model",
        json={"model": "example/model", "password": "correct-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "API key is missing"


def test_change_model_requires_password_in_json_body(monkeypatch):
    client = make_client(monkeypatch)
    response = client.post(
        "/change-model",
        headers={"X-API-Key": "admin-key"},
        json={"model": "example/model"},
    )

    assert response.status_code == 422


def test_change_model_rejects_invalid_api_key(monkeypatch):
    client = make_client(monkeypatch)
    response = client.post(
        "/change-model",
        headers={"X-API-Key": "invalid-key"},
        json={"model": "example/model", "password": "correct-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid API key"


def test_change_model_rejects_invalid_password(monkeypatch):
    client = make_client(monkeypatch)
    response = client.post(
        "/change-model",
        headers={"X-API-Key": "admin-key"},
        json={"model": "example/model", "password": "wrong-password"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid model change password"


def test_change_model_preserves_admin_permission_check(monkeypatch):
    client = make_client(monkeypatch)
    response = client.post(
        "/change-model",
        headers={"X-API-Key": "user-key"},
        json={"model": "example/model", "password": "correct-password"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "User doesn't have permission to change model"


def test_change_model_succeeds_for_authorized_admin(monkeypatch):
    client = make_client(monkeypatch)

    class FakeAgent:
        def __init__(self):
            self.provider_factory = None

        async def replace_provider(self, provider_factory):
            self.provider_factory = provider_factory

    fake_agent = FakeAgent()
    monkeypatch.setattr(api_routes, "agent", fake_agent)

    response = client.post(
        "/change-model",
        headers={"X-API-Key": "admin-key"},
        json={"model": "example/model", "password": "correct-password"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "Model changed to example/model",
        "user": "admin",
    }
    assert fake_agent.provider_factory is not None
    assert fake_agent.provider_factory.keywords["model_name"] == "example/model"
