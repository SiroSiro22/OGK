"""Local operator recovery; passwords are prompted, never accepted on argv."""
import argparse
import getpass
import re
from sqlalchemy import delete
from .database import make_session_factory
from .auth import password_hash
from .models import LoginAccount,WebSession,AuditLog,ParentProfile


def reset(factory,identity,password):
    child=re.fullmatch(r'child:(\d+)',identity)
    if child:
        if not re.fullmatch(r'\d{4,12}',password):raise ValueError('PIN must contain 4-12 digits')
    elif not 10<=len(password)<=128 or not password.strip():
        raise ValueError('Parent/admin password must contain 10-128 characters')
    with factory() as db:
        account=db.get(LoginAccount,identity)
        if not account:raise ValueError('Account not found')
        if not child and identity!='admin@ogk.local' and not db.get(ParentProfile,identity):raise ValueError('Parent account not found')
        account.password_hash=password_hash(password)
        if child:db.execute(delete(WebSession).where(WebSession.child_id==int(child.group(1))))
        else:db.execute(delete(WebSession).where(WebSession.identity==identity))
        db.add(AuditLog(actor='local-operator',owner_identity=None if child else identity,action='credential_recovered',entity='child' if child else 'account',entity_id=child.group(1) if child else identity))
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
