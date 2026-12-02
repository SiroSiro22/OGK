from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text, event
from sqlalchemy.orm import Session, sessionmaker

from .models import Base


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE = ROOT / "ogk.db"


def database_url() -> str:
    return os.getenv("OGK_DATABASE_URL", f"sqlite:///{DEFAULT_DATABASE.as_posix()}")


def make_session_factory(url: str | None = None) -> sessionmaker[Session]:
    target = url or database_url()
    connect_args = {"check_same_thread": False} if target.startswith("sqlite") else {}
    engine = create_engine(target, connect_args=connect_args, future=True)
    if target.startswith('sqlite'):
        @event.listens_for(engine,'connect')
        def sqlite_constraints(connection,_record):
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute('PRAGMA busy_timeout=5000')
            connection.execute('PRAGMA secure_delete=ON')
            connection.execute('PRAGMA journal_mode=WAL')
    Base.metadata.create_all(engine)
    # Additive upgrade: preserve existing demo databases and policies.
    if target.startswith("sqlite"):
        upgrades={'web_sessions':{'identity':"TEXT NOT NULL DEFAULT ''"},'children':{'parent_identity':"TEXT NOT NULL DEFAULT 'parent@ogk.local'"},'policies':{'updated_by':"TEXT NOT NULL DEFAULT 'parent@ogk.local'"},'audit_logs':{'owner_identity':"TEXT NOT NULL DEFAULT 'parent@ogk.local'"},'data_deletions':{'owner_identity':"TEXT NOT NULL DEFAULT 'parent@ogk.local'"}}
        for table,additions in upgrades.items():
            present={column['name'] for column in inspect(engine).get_columns(table)}
            with engine.begin() as connection:
                for name,definition in additions.items():
                    if name not in present:connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {definition}'))
        with engine.begin() as connection:
            for table,column,definition in [('policies','application_budgets_json',"TEXT NOT NULL DEFAULT '{}'"),('parent_profiles','totp_secret','TEXT'),('parent_profiles','totp_pending','TEXT'),('parent_profiles','totp_pending_until','DATETIME'),('parent_profiles','totp_last_counter','INTEGER NOT NULL DEFAULT -1')]:
                if column not in {item['name'] for item in inspect(engine).get_columns(table)}:
                    connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {definition}'))
        with engine.begin() as connection:
            for table,column,definition in (('children','profile_revision','INTEGER NOT NULL DEFAULT 1'),('devices','profile_revision','INTEGER NOT NULL DEFAULT 1'),('children','avatar',"TEXT NOT NULL DEFAULT 'cat'"),('devices','activity',"TEXT NOT NULL DEFAULT 'unknown'"),('devices','credential_revision','INTEGER NOT NULL DEFAULT 0'),('login_accounts','credential_revision','INTEGER NOT NULL DEFAULT 1'),('parent_profiles','recovery_revision','INTEGER NOT NULL DEFAULT 0'),('parent_profiles','profile_revision','INTEGER NOT NULL DEFAULT 1')):
                if column not in {item['name'] for item in inspect(engine).get_columns(table)}:
                    connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {definition}'))
            connection.execute(text("UPDATE parent_profiles SET recovery_revision=1 WHERE recovery_revision=0 AND recovery_hash!=''"))
            connection.execute(text("UPDATE web_sessions SET identity=CASE WHEN role='parent' THEN 'parent@ogk.local' WHEN role='admin' THEN 'admin@ogk.local' ELSE 'child:'||child_id END WHERE identity=''"))
            for table,column in (('children','parent_identity'),('audit_logs','owner_identity'),('data_deletions','owner_identity')):
                connection.exec_driver_sql(f'CREATE INDEX IF NOT EXISTS ix_{table}_{column} ON {table}({column})')
        columns = {column["name"] for column in inspect(engine).get_columns("policies")}
        with engine.begin() as connection:
            if "weekend_limit_minutes" not in columns:
                connection.execute(text("ALTER TABLE policies ADD COLUMN weekend_limit_minutes INTEGER"))
            if "weekly_slots_json" not in columns:
                connection.execute(text("ALTER TABLE policies ADD COLUMN weekly_slots_json TEXT NOT NULL DEFAULT ''"))
            if "version" not in columns:
                connection.execute(text("ALTER TABLE policies ADD COLUMN version INTEGER NOT NULL DEFAULT 1"))
            if 'application_rules_json' not in columns:
                connection.execute(text("ALTER TABLE policies ADD COLUMN application_rules_json TEXT NOT NULL DEFAULT '[]'"))
            if 'dns_options_json' not in columns:
                connection.execute(text("ALTER TABLE policies ADD COLUMN dns_options_json TEXT NOT NULL DEFAULT '{}'"))
        device_columns={column['name'] for column in inspect(engine).get_columns('devices')}
        request_columns={column['name'] for column in inspect(engine).get_columns('child_requests')}
        for name,default in (('target_type',''),('resolution_json','{}'),('decision_fingerprint','')):
            if name not in request_columns:
                with engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE child_requests ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'"))
        if 'fingerprint_hash' not in device_columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE devices ADD COLUMN fingerprint_hash TEXT NOT NULL DEFAULT ''"))
        if 'source_ip' not in {column['name'] for column in inspect(engine).get_columns('audit_logs')}:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE audit_logs ADD COLUMN source_ip TEXT NOT NULL DEFAULT 'unknown-before-upgrade'"))
        if 'deletion_token_hash' not in device_columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE devices ADD COLUMN deletion_token_hash TEXT NOT NULL DEFAULT ''"))
        for index in inspect(engine).get_indexes('devices'):
            if index['unique'] and index['column_names']==['child_id']:
                name=engine.dialect.identifier_preparer.quote(index['name'])
                with engine.begin() as connection:
                    connection.exec_driver_sql('BEGIN IMMEDIATE')
                    connection.exec_driver_sql('DROP INDEX '+name)
                    connection.exec_driver_sql('CREATE INDEX '+name+' ON devices(child_id)')
    from .storage_crypto import migrate_sensitive_text
    from . import audit_context  # Register audit provenance before any ORM writes.
    from . import ownership  # Apply ownership to every scoped ORM SELECT.
    migrate_sensitive_text(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

