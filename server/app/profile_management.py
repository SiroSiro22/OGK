"""Parent-owned profile metadata; independent from policy and device credentials."""
from typing import Annotated

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .audit import change
from .models import Device
from .request_workflow import begin_write


class NameUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    expected_revision: int = Field(ge=1, strict=True)

    @field_validator('name')
    @classmethod
    def visible_name(cls, value):
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ValueError('Tên không được chứa ký tự điều khiển')
        return value


class ChildUpdate(NameUpdate):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    age: int = Field(ge=6, le=17, strict=True)


def child_metadata(child):
    return {'id': child.id, 'name': child.name, 'age': child.age,
            'profile_revision': child.profile_revision}


def device_metadata(device):
    return {'id': device.id, 'child_id': device.child_id, 'name': device.name,
            'profile_revision': device.profile_revision}


def install_profile_management(app, get_db, get_child):
    @app.get('/api/children/{child_id}/profile')
    def get_profile(child_id: int, db=Depends(get_db)):
        return child_metadata(get_child(db, child_id))

    @app.put('/api/children/{child_id}/profile')
    def update_profile(child_id: int, payload: ChildUpdate, db=Depends(get_db)):
        begin_write(db)
        child = get_child(db, child_id)
        if (child.name, child.age) == (payload.name, payload.age):
            return {**child_metadata(child), 'duplicate': True}
        if payload.expected_revision != child.profile_revision:
            raise HTTPException(409, 'Hồ sơ đã đổi ở tab khác. Tải thông tin mới trước khi lưu.')
        old = child_metadata(child)
        child.name, child.age = payload.name, payload.age
        child.profile_revision += 1
        change(db, actor=db.info.get('identity') or 'parent@ogk.local',
               action='child_profile_updated', entity='child', entity_id=child.id,
               old=old, new=child_metadata(child))
        db.commit()
        return {**child_metadata(child), 'duplicate': False}

    @app.get('/api/devices/{device_id}/profile')
    def get_device_profile(device_id: str, db=Depends(get_db)):
        device = db.get(Device, device_id)
        if not device:
            raise HTTPException(404, 'Không tìm thấy thiết bị')
        return device_metadata(device)

    @app.put('/api/devices/{device_id}/profile')
    def update_device(device_id: str, payload: NameUpdate, db=Depends(get_db)):
        begin_write(db)
        device = db.get(Device, device_id)
        if not device:
            raise HTTPException(404, 'Không tìm thấy thiết bị')
        if device.name == payload.name:
            return {**device_metadata(device), 'duplicate': True}
        if payload.expected_revision != device.profile_revision:
            raise HTTPException(409, 'Tên thiết bị đã đổi ở tab khác. Tải thông tin mới trước khi lưu.')
        old = device_metadata(device)
        device.name = payload.name
        device.profile_revision += 1
        change(db, actor=db.info.get('identity') or 'parent@ogk.local',
               action='device_profile_updated', entity='device', entity_id=device.id,
               old=old, new=device_metadata(device))
        db.commit()
        return {**device_metadata(device), 'duplicate': False}
