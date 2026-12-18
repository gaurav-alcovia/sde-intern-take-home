from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alcovia_tools.app import create_app
from alcovia_tools.config import Settings
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


@pytest.fixture(scope="session")
def actions_log_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("logs") / "actions_log.jsonl"


@pytest.fixture(scope="session")
def _session_client(actions_log_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        app_host="127.0.0.1",
        app_port=8000,
        log_level="WARNING",
        environment="test",
        data_dir=DATA_DIR,
        actions_log_path=actions_log_path,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def client(_session_client: TestClient) -> TestClient:
    response = _session_client.post("/reset")
    assert response.status_code == 200
    return _session_client


def call_tool(
    client: TestClient,
    tool: str,
    caller_id: str,
    role: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "caller_id": caller_id,
        "role": role,
        "args": {} if args is None else args,
    }
    response = client.post(f"/tools/{tool}", json=payload)
    assert response.status_code == 200
    return response.json()


def load_sample_calls() -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / "sample_calls.json").read_text(encoding="utf-8"))
