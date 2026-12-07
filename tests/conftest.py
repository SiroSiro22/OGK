from __future__ import annotations

import secrets
import sys
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


if sys.platform != "win32" and not os.getenv("OGK_CACHE_KEY"):
    os.environ["OGK_CACHE_KEY"] = secrets.token_hex(32)


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT/'Agent') not in sys.path:
    sys.path.insert(0,str(ROOT/'Agent'))

# main creates a default app at import time. Keep its migration/seed away from a
# running lab server's database as well as the per-test databases below.
_import_database=tempfile.TemporaryDirectory(prefix='ogk-test-import-',ignore_cleanup_errors=True)
os.environ['OGK_DATABASE_URL']='sqlite:///'+(Path(_import_database.name)/'default.db').as_posix()
from server.app.main import create_app,app as _default_app  # noqa: E402


def pytest_sessionfinish(session,exitstatus):
    _default_app.state.SessionLocal.kw['bind'].dispose()
    _import_database.cleanup()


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

