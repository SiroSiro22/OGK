import sqlite3
from datetime import datetime
from sqlalchemy import select
from server.app import main
from server.app.models import Policy
from server.app.database import make_session_factory
from test_app import DEVICE_HEADERS
from test_agent import AgentConfig, TransparentAgent
from ogk_agent.active_time import ActiveCounter, schedule_allows


def test_weekly_policy_roundtrip_and_strict_dimensions(client):
    policy=client.get('/api/children/1/policy').json()
    policy['weekend_limit_minutes']=180
    policy['weekly_slots']=[[True]*48 for _ in range(7)]
    policy['weekly_slots'][0][14]=False
    assert client.put('/api/children/1/policy',json=policy).status_code==200
    synced=client.get('/api/agent/policy',headers=DEVICE_HEADERS).json()
    assert synced['weekend_limit_minutes']==180
    assert synced['weekly_slots'][0][14] is False
    policy['weekly_slots'][0].pop()
    assert client.put('/api/children/1/policy',json=policy).status_code==422
    policy['weekly_slots']=[[1]*48 for _ in range(7)]
    assert client.put('/api/children/1/policy',json=policy).status_code==422


def test_weekend_quota_uses_vietnam_day(client,monkeypatch):
    monkeypatch.setattr(main,'utc_now',lambda:datetime(2026,11,13,18)) # Saturday 01:00 UTC+7
    with client.app.state.SessionLocal() as db:
        policy=db.scalar(select(Policy))
        policy.weekend_limit_minutes=180
        assert main.base_quota(policy)==180
        assert main.today_key()=='2026-11-14'


def test_active_counter_idle_lock_sleep_and_fractional_time():
    counter=ActiveCounter()
    for second in range(3601):
        counter.sample(second,True,'code.exe')
    assert counter.drain()==[('code.exe',3600)]
    counter.sample(3601,False,None)
    counter.sample(3901,False,None)
    counter.sample(3902,True,'code.exe')
    assert counter.drain()==[]
    counter.sample(3902.6,True,'code.exe')
    assert counter.drain()==[]
    counter.sample(3903.2,True,'code.exe')
    assert counter.drain()==[('code.exe',1)]


def test_one_shot_does_not_invent_usage(tmp_path,monkeypatch):
    agent=TransparentAgent(AgentConfig(cache_path=tmp_path/'cache.db'),callback=lambda *_:None)
    sent=[]
    monkeypatch.setattr(agent,'refresh',lambda:None)
    monkeypatch.setattr(agent,'send_event',lambda *args:sent.append(args))
    agent.run_once()
    assert not any(args[0]=='app_usage' for args in sent)


def test_legacy_policy_additive_migration(tmp_path):
    path=tmp_path/'old.db'
    factory=make_session_factory('sqlite:///'+path.as_posix())
    with sqlite3.connect(path) as db:
        db.execute('ALTER TABLE policies DROP COLUMN weekend_limit_minutes')
        db.execute('ALTER TABLE policies DROP COLUMN weekly_slots_json')
    upgraded=make_session_factory('sqlite:///'+path.as_posix())
    with upgraded() as db:
        assert db.scalar(select(Policy)) is None


def test_half_hour_boundary():
    slots=[[True]*48 for _ in range(7)]
    slots[0][15]=False
    assert schedule_allows(slots,datetime(2026,11,16,7,29,59))
    assert not schedule_allows(slots,datetime(2026,11,16,7,30))
    assert schedule_allows(slots,datetime(2026,11,16,8,0))


def test_warning_thresholds_once(tmp_path):
    messages=[]
    agent=TransparentAgent(AgentConfig(cache_path=tmp_path/'warn.db'),callback=lambda message,_:messages.append(message))
    for minutes in (10,10,5,5,1,1):
        agent.policy={'remaining_minutes':minutes}
        agent.check_policy_notice('code.exe')
    assert len(messages)==3
