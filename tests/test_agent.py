from __future__ import annotations

import sys
import urllib.error
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AGENT_ROOT = ROOT / "agent"
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from ogk_agent.main import AgentConfig, OfflineQueue, TransparentAgent  # noqa: E402


def test_offline_queue_round_trip(tmp_path):
    queue = OfflineQueue(tmp_path / "cache.db")
    payload = {"event_type": "app_usage", "subject": "code.exe", "duration_sec": 15}
    queue.put(payload)
    assert queue.count() == 1
    item_id, saved = queue.items()[0]
    assert {key: value for key, value in saved.items() if key != 'idempotency_key'} == payload
    assert len(saved['idempotency_key']) == 32
    queue.remove(item_id)
    assert queue.count() == 0


def test_failed_send_is_cached(tmp_path, monkeypatch):
    config = AgentConfig(cache_path=tmp_path / "agent.db")
    agent = TransparentAgent(config, callback=lambda *_: None)

    def offline(_payload):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(agent.client, "event", offline)
    agent.send_event("app_usage", "code.exe", 10)
    assert agent.queue.count() == 1
    assert agent.queue.items()[0][1]["subject"] == "code.exe"

