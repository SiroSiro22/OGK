from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.app.main import create_app  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path):
    database = tmp_path / "test.db"
    app = create_app(f"sqlite:///{database.as_posix()}", seed=True, loopback_only=False)
    with TestClient(app) as test_client:
        test_client.headers['X-CSRF-Token']=test_client.get('/auth/csrf').json()['csrf_token']
        response = test_client.post('/auth/login', json={'email':'parent@ogk.local','password':'Lab-Only-Change-Me-123'})
        assert response.status_code == 200
        from server.app.auth import digest
        test_client.headers['X-CSRF-Token'] = digest('csrf:' + test_client.cookies.get('ogk_session'))
        yield test_client

