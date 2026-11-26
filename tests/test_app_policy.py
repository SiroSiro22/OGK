from dataclasses import replace
from test_agent import AgentConfig
from test_app import DEVICE_HEADERS
from ogk_agent.app_policy import AppSnapshot,ApplicationController,PROTECTED,file_sha256,resolve_rule

HASH='a'*64
RULE={'name':'Lab app','sha256':HASH,'action':'block','reason':'Nghỉ ngơi theo thỏa thuận'}
SNAP=AppSnapshot(90001,10,'renamed.exe',r'LAB\child',r'C:\Lab\renamed.exe',HASH)


def drive(controller,rows,now,**overrides):
    messages=[];calls=[];events=[]
    args=dict(username=r'LAB\child',valid=True,visible=True,enabled=False,notify=messages.append,terminate=lambda snapshot:calls.append(snapshot.pid) or True,record=lambda *event:events.append(event))
    args.update(overrides)
    controller.tick(rows,[RULE],now,**args)
    return messages,calls,events


def test_hash_survives_rename(tmp_path):
    original=tmp_path/'app.exe';original.write_bytes(b'harmless fixture, not executable')
    digest=file_sha256(original);renamed=tmp_path/'renamed.exe';original.rename(renamed)
    assert file_sha256(renamed)==digest
    assert resolve_rule([dict(RULE,sha256=digest)],digest)['action']=='block'


def test_allow_wins_hash_and_name_not_used():
    assert resolve_rule([RULE,dict(RULE,action='allow')],HASH)['action']=='allow'
    assert resolve_rule([RULE],'b'*64) is None


def test_preview_notice_once_without_termination():
    controller=ApplicationController()
    messages,calls,events=drive(controller,[SNAP],0,updated_by='alice@example.com')
    assert messages and 'alice@example.com' in messages[0]
    assert not calls and events==[('policy_notice','renamed.exe')]
    messages,calls,events=drive(controller,[SNAP],10)
    assert not messages and not calls and not events


def test_optin_delay_and_single_event():
    controller=ApplicationController()
    assert not drive(controller,[SNAP],0,enabled=True)[1]
    assert not drive(controller,[SNAP],4.99,enabled=True)[1]
    assert drive(controller,[SNAP],5,enabled=True)[1:]==([90001],[('blocked_app','renamed.exe')])
    assert not drive(controller,[SNAP],11,enabled=True)[1]


def test_cancel_on_missing_ui_policy_or_process():
    for cancellation in ('visible','valid','process'):
        controller=ApplicationController()
        drive(controller,[SNAP],0,enabled=True)
        kwargs={cancellation:False} if cancellation!='process' else {}
        assert not drive(controller,[] if cancellation=='process' else [SNAP],10,enabled=True,**kwargs)[1]
        assert not drive(controller,[SNAP],11,enabled=True)[1]


def test_other_user_system_paths_and_protected_names():
    controller=ApplicationController()
    rows=[replace(SNAP,username=r'LAB\parent'),replace(SNAP,pid=4),replace(SNAP,path=r'C:\Windows\System32\renamed.exe')]
    rows += [replace(SNAP,name=name) for name in PROTECTED]
    assert drive(controller,rows,0,enabled=True)==([],[],[])
    assert drive(controller,rows,10,enabled=True)==([],[],[])


def test_rule_change_cancels_pending():
    controller=ApplicationController();drive(controller,[SNAP],0,enabled=True)
    controller.tick([SNAP],[dict(RULE,action='allow')],6,username=SNAP.username,valid=True,visible=True,enabled=True,notify=lambda _:None,terminate=lambda _: (_ for _ in ()).throw(AssertionError('must not terminate')),record=lambda *_:None)
    assert not drive(controller,[SNAP],7,enabled=True)[1]


def test_hash_rule_roundtrip_signed_policy_and_validation(client):
    policy=client.get('/api/children/1/policy').json()
    policy['application_rules']=[RULE]
    assert client.put('/api/children/1/policy',json=policy).status_code==200
    signed=client.get('/api/agent/policy',headers=DEVICE_HEADERS).json()
    assert signed['application_rules']==[RULE]
    assert 'signature' in signed
    policy['application_rules']=[dict(RULE,sha256='bad')]
    assert client.put('/api/children/1/policy',json=policy).status_code==422
    assert AgentConfig().application_enforcement is False


def test_blocked_event_contains_no_executable_path(client):
    event={'idempotency_key':'blocked-app-0000001','event_type':'blocked_app','subject':'renamed.exe','duration_sec':0}
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=event).status_code==202
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=event).json()['duplicate']
    assert client.post('/api/agent/events',headers=DEVICE_HEADERS,json=dict(event,subject=r'C:\Lab\renamed.exe')).status_code==422
