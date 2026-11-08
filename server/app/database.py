from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine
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
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

