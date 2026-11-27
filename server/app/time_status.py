"""Read-only countdown snapshot. Browser estimates never create usage or enforce rules."""
from datetime import timedelta

from fastapi import Depends
from sqlalchemy import select

from .family import presence
from .models import Device, Policy, utc_now


def install_time_status(app, get_db, get_child, used_today, policy_payload):
    @app.get('/api/children/{child_id}/time-status')
    def time_status(child_id: int, db=Depends(get_db)):
        get_child(db, child_id)
        now = utc_now()
        local = now + timedelta(hours=7)
        policy = policy_payload(db.scalar(select(Policy).where(Policy.child_id == child_id)))
        used = max(0, used_today(db, child_id))
        allowed = policy['weekly_slots'][local.weekday()][local.hour * 2 + local.minute // 30]
        devices = list(db.scalars(select(Device).where(Device.child_id == child_id)))
        states = [presence(device, now) for device in devices]
        active = sum(state['online'] and state['activity'] == 'active' for state in states)
        # Stop interpolation at a timetable/day boundary, or shortly after the last fetch.
        boundary = (30 - local.minute % 30) * 60 - local.second - local.microsecond / 1_000_000
        return {
            'child_id': child_id, 'policy_version': policy['version'],
            'server_time': now.isoformat() + 'Z', 'used_seconds': used,
            'usage_date': local.date().isoformat(),
            'quota_seconds': policy['effective_limit_minutes'] * 60,
            'remaining_seconds': max(0, policy['effective_limit_minutes'] * 60 - used),
            'allowed_now': allowed, 'active_devices': active,
            'online': any(state['online'] for state in states),
            'estimate_valid_seconds': max(0, min(15, boundary)),
            'note': 'Ước tính giữa các lần đồng bộ; Agent quyết định thời gian và thực thi.',
        }
