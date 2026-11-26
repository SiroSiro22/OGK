"""Device access/rotating refresh credentials; only hashes are stored."""
import hashlib
import hmac
import secrets
from pathlib import Path
from datetime import timedelta
from sqlalchemy import update
from .models import DeviceCredential,utc_now


def policy_key(db,device_id):
    from Agent.ogk_agent.cache_crypto import cache_key
    database=db.get_bind().url.database
    path=Path(str(database)+'.policy') if database and database!=':memory:' else Path('.local/server-policy')
    path.parent.mkdir(parents=True,exist_ok=True)
    return hmac.new(cache_key(path),device_id.encode(),hashlib.sha256).hexdigest()


def issue(db,device,old_refresh=None):
    previous_revision=device.credential_revision or 0
    access=secrets.token_urlsafe(32);refresh=secrets.token_urlsafe(48);now=utc_now()
    refresh_hash=hashlib.sha256(refresh.encode()).hexdigest()
    cleanup=None
    if old_refresh:
        count=db.execute(update(DeviceCredential).where(DeviceCredential.device_id==device.id,DeviceCredential.refresh_hash==hashlib.sha256(old_refresh.encode()).hexdigest(),DeviceCredential.refresh_expires>now).values(refresh_hash=refresh_hash,access_expires=now+timedelta(minutes=15),refresh_expires=now+timedelta(days=30))).rowcount
        if count!=1: return None
    else:
        cleanup=secrets.token_urlsafe(32)
        existing=db.get(DeviceCredential,device.id)
        if existing:db.delete(existing);db.flush()
        db.add(DeviceCredential(device_id=device.id,access_expires=now+timedelta(minutes=15),refresh_hash=refresh_hash,refresh_expires=now+timedelta(days=30)))
    device.token_hash=hashlib.sha256(access.encode()).hexdigest()
    device.credential_revision=previous_revision+1
    if cleanup:device.deletion_token_hash=hashlib.sha256(cleanup.encode()).hexdigest()
    result={'device_id':device.id,'device_token':access,'refresh_token':refresh,'policy_key':policy_key(db,device.id),'expires_in':900}
    if cleanup:result['cleanup_token']=cleanup
    from .audit import change
    change(db,actor='agent:'+device.id,action='device_token_rotated' if old_refresh else 'device_credentials_issued',entity='device',entity_id=device.id,old={'credential_revision':previous_revision},new={'credential_revision':device.credential_revision,'access_enabled':True,'access_expires_at':(now+timedelta(minutes=15)).isoformat()+'Z','refresh_expires_at':(now+timedelta(days=30)).isoformat()+'Z'})
    return result
