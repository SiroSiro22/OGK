from sqlalchemy import inspect,text,select,func
from server.app.models import Device,Child,UsageEvent,DataDeletion
from server.app.database import make_session_factory


def test_multiple_profiles_devices_and_full_profile_delete(client):
    second=client.post('/api/children',json={'name':'Hồ sơ thứ hai','age':12,'pin':'123456'}).json()
    result=client.post('/api/children/1/devices',json={'name':'Thiết bị lab B'})
    assert result.status_code==201
    extra=result.json()['id']
    assert 'Thiết bị lab B' in client.get('/?child_id=1&device_id='+extra).text
    assert 'Hồ sơ thứ hai' in client.get('/?child_id='+str(second['id'])).text
    assert client.get('/?child_id=1&device_id='+second['device_id']).status_code==404
    assert client.delete('/api/children/1',headers={'X-Confirm-Delete':'1'}).status_code==200
    with client.app.state.SessionLocal() as db:
        assert db.get(Child,second['id'])
        assert db.scalar(select(func.count()).select_from(Device))==1
        assert db.scalar(select(func.count()).select_from(DataDeletion))==2


def test_legacy_unique_device_index_is_upgraded_without_row_loss(client):
    bind=client.app.state.SessionLocal.kw['bind']
    with bind.begin() as connection:
        connection.execute(text('DROP INDEX ix_devices_child_id'))
        connection.execute(text('CREATE UNIQUE INDEX ix_devices_child_id ON devices(child_id)'))
    upgraded=make_session_factory(str(bind.url))
    assert not next(index for index in inspect(upgraded.kw['bind']).get_indexes('devices') if index['name']=='ix_devices_child_id')['unique']
    with upgraded() as db:
        original=db.get(Device,'demo-device-001')
        assert original and original.child_id==1
        db.add(Device(id='second-lab-device',child_id=1,name='B',token_hash=''))
        db.commit()
