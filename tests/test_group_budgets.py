from datetime import date,timedelta
from ogk_agent.group_budgets import GroupBudgets
from ogk_agent.main import OfflineQueue
from ogk_agent.app_policy import AppSnapshot,ApplicationController

DAY='2026-12-02'
GAME=AppSnapshot(90010,1,'renamed.exe',r'LAB\child',r'C:\Lab\renamed.exe','a'*64)
SCHOOL=AppSnapshot(90011,1,'study.exe',r'LAB\child',r'C:\Lab\study.exe','b'*64)
RULES=[{'name':'Game','sha256':'a'*64,'action':'allow','reason':'Có ngân sách riêng','group':'games'}, {'name':'Study','sha256':'b'*64,'action':'allow','reason':'Học tập','group':'education'}]
POLICY={'application_budgets':{'education':None,'games':1},'application_rules':RULES,'group_usage_day':DAY,'group_usage':{'totals':{},'own':{}}}


def test_group_counters_independent_and_survive_restart(tmp_path):
    store=OfflineQueue(tmp_path/'cache.db',key=b'k'*32);runtime=GroupBudgets(store)
    assert runtime.sample(DAY,45,'renamed.exe',[GAME,SCHOOL],POLICY)==set()
    assert runtime.sample(DAY,300,'study.exe',[GAME,SCHOOL],POLICY)==set()
    assert runtime.sample(DAY,15,'renamed.exe',[GAME,SCHOOL],POLICY)=={'games'}
    restored=GroupBudgets(store)
    assert dict(restored.snapshots())[DAY]=={'games':60,'education':300}
    assert restored.sample(DAY,0,None,[],POLICY)=={'games'}
    assert restored.sample('2026-12-03',1,'renamed.exe',[GAME],POLICY)==set()
    store.connection.close()


def test_server_totals_merge_own_without_double_count_or_reset(tmp_path):
    store=OfflineQueue(tmp_path/'cache.db',key=b'k'*32);runtime=GroupBudgets(store)
    policy={**POLICY,'group_usage':{'totals':{'games':40},'own':{'games':20}}}
    assert runtime.sample(DAY,10,'renamed.exe',[GAME],policy)==set()
    assert runtime.days[DAY]['games']==30
    policy['group_usage']={'totals':{'games':50},'own':{'games':30}}
    assert runtime.sample(DAY,10,'renamed.exe',[GAME],policy)=={'games'}
    assert runtime.days[DAY]['games']==40
    store.connection.close()


def test_name_collision_cannot_impersonate_education_hash(tmp_path):
    from dataclasses import replace
    store=OfflineQueue(tmp_path/'cache.db',key=b'k'*32);runtime=GroupBudgets(store)
    runtime.sample(DAY,30,'renamed.exe',[GAME,replace(SCHOOL,name='renamed.exe')],POLICY)
    assert runtime.days[DAY]=={'unclassified':30}
    runtime.days['2025-01-01']={'games':10}
    assert '2025-01-01' not in dict(runtime.snapshots(DAY))
    runtime.clear();assert runtime.snapshots()==[]
    assert runtime.sample(DAY,30,'renamed.exe',[GAME],POLICY)==set() and runtime.days=={}
    store.connection.close()


def test_group_limit_notice_delay_and_opt_in_only():
    calls=[];messages=[];events=[]
    args=dict(username=r'LAB\child',valid=True,visible=True,enabled=False,notify=messages.append,terminate=lambda row:calls.append(row.pid) or True,record=lambda *row:events.append(row),exhausted_groups={'games'},updated_by='alice@example.com')
    controller=ApplicationController()
    controller.tick([GAME,SCHOOL],RULES,0,**args);controller.tick([GAME,SCHOOL],RULES,6,**args)
    assert calls==[] and 'alice@example.com' in messages[0]
    controller=ApplicationController();args['enabled']=True
    controller.tick([GAME,SCHOOL],RULES,10,**args);controller.tick([GAME,SCHOOL],RULES,14,**args);assert calls==[]
    controller.tick([GAME,SCHOOL],RULES,15,**args);controller.tick([GAME,SCHOOL],RULES,16,**args)
    assert calls==[GAME.pid] and ('blocked_app',GAME.name) in events
    controller.tick([GAME,SCHOOL],RULES,17,**{**args,'visible':False});assert calls==[GAME.pid]


def test_critical_app_notice_raises_explanation_window_without_os_actions():
    import queue
    from types import SimpleNamespace
    from tray.main import AgentWindow
    calls=[]
    fake=SimpleNamespace(worker=SimpleNamespace(is_alive=lambda:False),tray_ready=True,agent=SimpleNamespace(),messages=queue.Queue(),status=SimpleNamespace(set=lambda text:calls.append(('status',text))),remaining=SimpleNamespace(set=lambda text:None),tray_icon=SimpleNamespace(notify=lambda *args:calls.append(('notify',args))),root=SimpleNamespace(deiconify=lambda:calls.append(('show',)),lift=lambda:calls.append(('lift',)),after=lambda *args:None),ui_alive=True,heartbeat=lambda:None)
    fake.messages.put(('status',('Ứng dụng Lab: hết ngân sách nhóm Trò chơi · Người đặt: phụ huynh',None)))
    AgentWindow.heartbeat(fake)
    assert ('show',) in calls and ('lift',) in calls and any(row[0]=='notify' for row in calls)
