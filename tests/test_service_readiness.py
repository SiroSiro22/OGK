import json
import queue
import threading
import time
import pytest
from test_agent import AgentConfig,TransparentAgent
from ogk_agent.service_ui import ServiceUIProxy
from ogk_agent.service_bridge import SessionBridge,ipc_server
from ogk_agent.service_config import replace_pair_code


def proxy(tmp_path,monkeypatch,callback=lambda *_:None):
    path=tmp_path/'client.json'
    path.write_text(json.dumps({'server_url':'http://127.0.0.1:8000','port':12345,'token':'t'*48}))
    monkeypatch.setenv('OGK_SERVICE_UI_CONFIG',str(path))
    return ServiceUIProxy(AgentConfig(),callback)


def test_disconnect_drops_stale_policy_and_pending_lock(tmp_path,monkeypatch):
    item=proxy(tmp_path,monkeypatch)
    item.visible=lambda:True
    item.accept_response({'message':'Ready','policy':{'child_id':2,'remaining_minutes':10,'version':3},'action':{'id':'pending','kind':'lock','expires_mono':time.monotonic()+1}})
    assert item.connected and not item.actions.empty()
    item.disconnect()
    assert not item.connected and item.policy=={} and item.actions.empty() and item.lock_ack is None
    calls=[];monkeypatch.setattr(TransparentAgent,'windows_lock',lambda:calls.append(True))
    item.actions.put({'id':'raced','kind':'lock','expires_mono':time.monotonic()+1})
    item.perform_ui_actions()
    assert not calls and item.lock_ack=={'id':'raced','ok':False}
    item.accept_response({'message':'Ready','policy':{},'action':None})
    item.last_success-=2
    item.actions.put({'id':'stale-link','kind':'lock','expires_mono':time.monotonic()+1})
    item.perform_ui_actions()
    assert not calls and item.lock_ack=={'id':'stale-link','ok':False}


@pytest.mark.parametrize('bad',[
    [],
    {'message':'ok','policy':{'device_token':'secret'},'action':None},
    {'message':'ok','policy':{'remaining_minutes':True},'action':None},
    {'message':'ok','policy':{},'action':{'id':'x','kind':'lock','expires_mono':float('nan')}},
    {'message':'ok','policy':{},'action':{'id':'x','kind':'lock','expires_mono':1<<1200}},
    {'message':'ok','policy':{},'action':{'id':'x','kind':'lock','expires_mono':time.monotonic()+1000}},
])
def test_malformed_ipc_response_cannot_schedule_lock(tmp_path,monkeypatch,bad):
    item=proxy(tmp_path,monkeypatch)
    with pytest.raises(ValueError):item.accept_response(bad)
    assert item.actions.empty() and not item.connected


def test_bridge_clears_policy_and_inactive_subject():
    bridge=SessionBridge('t'*48)
    bridge.notify('Ready',{'child_id':2,'remaining_minutes':8,'version':1})
    result=bridge.exchange({'sequence':1,'visible':True,'active':False,'subject':'private.exe'})
    assert bridge.probe()==(False,None) and result['policy']['child_id']==2
    bridge.notify('Policy unavailable',None)
    assert bridge.exchange({'sequence':2,'visible':True,'active':False,'subject':None})['policy']=={}


def test_ui_waits_for_connected_service_before_reading_session_metadata(tmp_path,monkeypatch):
    from ogk_agent import service_ui
    calls=[];item=proxy(tmp_path,monkeypatch);item.visible=lambda:True
    monkeypatch.setattr(service_ui,'active_session',lambda:calls.append('active') or True)
    monkeypatch.setattr(service_ui,'foreground_process_name',lambda:calls.append('foreground') or 'sample.exe')
    assert item.session_sample()['subject'] is None and not calls
    item.accept_response({'message':'Ready','policy':{},'action':None})
    assert item.session_sample()['subject']=='sample.exe' and calls==['active','foreground']
    item.disconnect()
    assert item.session_sample()['subject'] is None and calls==['active','foreground']


def test_real_ipc_loss_clears_ui_and_idle_does_not_probe_foreground(tmp_path,monkeypatch):
    from ogk_agent import service_ui
    bridge=SessionBridge('t'*48);bridge.notify('Connected',{'child_id':2,'remaining_minutes':7,'version':1})
    server=ipc_server(bridge,0)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    lost=threading.Event();connected=threading.Event();calls=[]
    def callback(message,policy):
        if policy:connected.set()
        elif connected.is_set():lost.set()
    item=proxy(tmp_path,monkeypatch,callback);item.port=server.server_port;item.visible=lambda:True
    monkeypatch.setattr(service_ui,'active_session',lambda:False)
    monkeypatch.setattr(service_ui,'foreground_process_name',lambda:calls.append(True) or 'unexpected.exe')
    stop=threading.Event();worker=threading.Thread(target=item.run_forever,args=(stop,));worker.start()
    try:
        assert connected.wait(3) and item.policy['child_id']==2
        server.shutdown();server.server_close();thread.join(2)
        assert lost.wait(4)
        assert item.policy=={} and not item.connected and not calls
    finally:
        stop.set();worker.join(4)
        server.server_close()
    assert not worker.is_alive()


def config(tmp_path):
    path=tmp_path/'service.json'
    values={'server_url':'http://127.0.0.1:8000','child_windows_user':'LAB\\OGKLab','ipc_token':'private-ipc-token','port':18765,'pair_code':'OLD23456','enforcement_enabled':False}
    path.write_text(json.dumps(values),encoding='utf-8-sig')
    return path,values


def test_pair_code_repair_preserves_other_settings_and_cache(tmp_path):
    path,values=config(tmp_path)
    cache=tmp_path/'cache.db';cache.write_bytes(b'opaque encrypted cache fixture')
    key=tmp_path/'cache.db.key.dpapi';key.write_bytes(b'opaque DPAPI fixture')
    replace_pair_code(path,' abcd2345 ')
    assert json.loads(path.read_text(encoding='utf-8'))=={**values,'pair_code':'ABCD2345'}
    assert cache.read_bytes()==b'opaque encrypted cache fixture' and key.read_bytes()==b'opaque DPAPI fixture'
    assert not list(tmp_path.glob('.ogk-service-*'))


def test_failed_pair_repair_keeps_original_and_cleans_temporary_file(tmp_path,monkeypatch):
    from ogk_agent import service_config
    path,_=config(tmp_path);original=path.read_bytes()
    with pytest.raises(ValueError):replace_pair_code(path,'bad')
    assert path.read_bytes()==original
    def denied(*_):raise PermissionError('simulated locked config')
    monkeypatch.setattr(service_config.os,'replace',denied)
    with pytest.raises(PermissionError):replace_pair_code(path,'ABCD2345')
    assert path.read_bytes()==original and not list(tmp_path.glob('.ogk-service-*'))


def test_child_view_waits_for_own_profile_instead_of_defaulting_to_child_one(monkeypatch):
    from tray.main import AgentWindow
    from types import SimpleNamespace
    calls=[];messages=[]
    window=AgentWindow.__new__(AgentWindow)
    window.status=SimpleNamespace(set=messages.append)
    window.agent=SimpleNamespace(policy={},config=SimpleNamespace(server_url='http://127.0.0.1:8000'))
    monkeypatch.setattr('tray.main.webbrowser.open',calls.append)
    window.open_child_view();assert not calls and messages
    window.agent.policy={'child_id':2}
    window.open_child_view();assert calls==['http://127.0.0.1:8000/child-view/2']
