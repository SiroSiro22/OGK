"""Explicit change snapshots. Credentials are represented by revisions, never secrets."""
import json
from .models import AuditLog

SECRET_FIELDS={'password','password_hash','current_password','new_password','password_confirm','pin','device_token','refresh_token','cleanup_token','token_hash','policy_key','recovery_code','recovery_hash','code','code_hash','signature'}
SECRET_FIELDS.update({'totp_secret','totp_pending','totp_code','provisioning_uri','secret'})


def _check(value):
    if isinstance(value,dict):
        if SECRET_FIELDS.intersection(value):raise ValueError('Secret fields must not enter audit snapshots')
        for item in value.values():_check(item)
    elif isinstance(value,(list,tuple)):
        for item in value:_check(item)


def change(db,*,actor,action,entity,entity_id,old,new,owner=None):
    _check(old);_check(new)
    db.add(AuditLog(actor=actor,owner_identity=owner,action=action,entity=entity,entity_id=str(entity_id),old_value_json=json.dumps(old,ensure_ascii=False),new_value_json=json.dumps(new,ensure_ascii=False)))


def parent_profile(row):
    # Contact details are not required to explain an account change.
    return {'full_name':row.full_name,'relationship':row.relationship,'phone_configured':bool(row.phone),'profile_revision':row.profile_revision or 1}
