import hashlib
import hmac
import json
from datetime import datetime,timezone,timedelta
import pytest
from test_agent import OfflineQueue
from ogk_agent.time_runtime import TimeRuntime

WALL=datetime(2026,11,16,5,tzinfo=timezone.utc).timestamp()


def signed(version=1,quota=1):
    payload={'device_id':'lab','version':version,'weekly_slots':[[True]*48 for _ in range(7)],'daily_limit_minutes':quota,'weekend_limit_minutes':quota,'issued_at':datetime.fromtimestamp(WALL,timezone.utc).isoformat(),'valid_until':datetime.fromtimestamp(WALL+259200,timezone.utc).isoformat(),'used_seconds_today':0}
    payload['signature']=hmac.new(b'token',json.dumps(payload,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
    return payload


def runtime(tmp_path):
    return TimeRuntime(OfflineQueue(tmp_path/'state.db'),'token','lab','boot1')


def test_policy_signature_version_expiry_and_offline(tmp_path):
    engine=runtime(tmp_path);engine.accept(signed(2),WALL,100)
    with pytest.raises(ValueError):engine.accept(signed(1),WALL,101)
    changed=signed(3);changed['daily_limit_minutes']=999
    with pytest.raises(ValueError):engine.accept(changed,WALL,101)
    with pytest.raises(ValueError):engine.accept(signed(3),WALL+259201,101)
    assert engine.tick(WALL+10,110)['valid']
    assert not engine.tick(WALL+259201,259301)['valid']


def test_grace_preview_single_lock_and_restart(tmp_path):
    engine=runtime(tmp_path);engine.accept(signed(),WALL,100)
    decision=engine.tick(WALL+60,160,60)
    assert not decision['reason']
    assert 'ân hạn' in ' '.join(decision['notices'])
    restored=runtime(tmp_path)
    assert not restored.tick(WALL+119,219)['reason']
    decision=restored.tick(WALL+120,220)
    assert decision['reason']
    calls=[]
    adapter=lambda:calls.append('lock') or True
    assert not restored.enforce(decision,False,True,adapter)
    assert not restored.enforce(decision,True,False,adapter)
    assert restored.enforce(decision,True,True,adapter)
    assert not restored.enforce(decision,True,True,adapter)
    assert calls==['lock']


def test_clock_rollback_does_not_reset_counter_and_reboot_failopen(tmp_path):
    engine=runtime(tmp_path);engine.accept(signed(),WALL,100)
    engine.tick(WALL+60,160,60)
    restored=runtime(tmp_path)
    decision=restored.tick(WALL-10800,220)
    assert decision['rollback'] and decision['reason']
    assert restored.state['used']==60
    rebooted=TimeRuntime(restored.store,'token','lab','boot2')
    assert not rebooted.tick(WALL+61,1)['valid']


def test_schedule_and_cache_tamper(tmp_path):
    payload=signed();payload['weekly_slots'][0][24]=False
    payload.pop('signature');payload['signature']=hmac.new(b'token',json.dumps(payload,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
    engine=runtime(tmp_path);engine.accept(payload,WALL,100)
    assert engine.tick(WALL,100)['reason']=='Ngoài lịch tuần'
    cache=engine.store.get_state('signed_policy');cache['payload']['version']=88
    engine.store.set_state('signed_policy',cache)
    assert not runtime(tmp_path).tick(WALL,100)['valid']
