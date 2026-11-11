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
    Base.metadata.create_all(engine)
    # Additive upgrade: preserve existing demo databases and policies.
    if target.startswith("sqlite"):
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
        if 'deletion_token_hash' not in device_columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE devices ADD COLUMN deletion_token_hash TEXT NOT NULL DEFAULT ''"))
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

