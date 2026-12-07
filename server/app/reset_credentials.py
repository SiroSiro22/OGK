"""Local operator recovery; passwords are prompted, never accepted on argv."""
import argparse
import getpass
import re
from sqlalchemy import delete
from .database import make_session_factory
from .auth import password_hash,digest
from .models import LoginAccount,LoginAttempt,WebSession,AuditLog,ParentProfile


def reset(factory,identity,password):
    child=re.fullmatch(r'child:(\d+)',identity)
    if child:
        if not re.fullmatch(r'\d{4,12}',password):raise ValueError('PIN must contain 4-12 digits')
    elif not 10<=len(password)<=128 or not password.strip():
        raise ValueError('Parent/admin password must contain 10-128 characters')
    with factory() as db:
        from .request_workflow import begin_write
        begin_write(db)
        account=db.get(LoginAccount,identity)
        if not account:raise ValueError('Account not found')
        profile=db.get(ParentProfile,identity) if not child else None
        if not child and identity!='admin@ogk.local' and not profile:raise ValueError('Parent account not found')
        previous=account.credential_revision
        previous_recovery=profile.recovery_revision if profile else None
        previous_totp=bool(profile and profile.totp_secret)
        account.password_hash=password_hash(password);account.credential_revision+=1
        if profile:
            profile.recovery_hash='';profile.recovery_revision+=1
            profile.totp_secret=None;profile.totp_pending=None;profile.totp_pending_until=None;profile.totp_last_counter=-1
        if child:db.execute(delete(WebSession).where(WebSession.child_id==int(child.group(1))))
        else:db.execute(delete(WebSession).where(WebSession.identity==identity))
        db.execute(delete(LoginAttempt).where(LoginAttempt.key==digest('account:'+identity)))
        from .audit import change
        change(db,actor='local-operator',owner=None if child else identity,action='credential_recovered',entity='child' if child else 'account',entity_id=child.group(1) if child else identity,old={'credential_revision':previous,**({'recovery_revision':previous_recovery,'totp_enabled':previous_totp} if profile else {})},new={'credential_revision':account.credential_revision,'sessions_revoked':True,**({'recovery_revision':profile.recovery_revision,'recovery_configured':False,'totp_enabled':False} if profile else {})})
        db.commit()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Recover an existing local OGK account and revoke its sessions')
    parser.add_argument('--role',choices=['parent','admin','child'],default='parent');parser.add_argument('--child-id',type=int)
    parser.add_argument('--email',help='Registered parent email; parent@ogk.local if omitted')
    args=parser.parse_args()
    if args.role=='child' and not args.child_id:parser.error('--child-id is required')
    first=getpass.getpass('New password/PIN: ');second=getpass.getpass('Confirm: ')
    if first!=second:raise SystemExit('Values do not match')
    identity=f'child:{args.child_id}' if args.role=='child' else ((args.email or 'parent@ogk.local').strip().lower() if args.role=='parent' else 'admin@ogk.local')
    reset(make_session_factory(),identity,first)
    print('Credential updated. Existing sessions for this account were revoked.')
