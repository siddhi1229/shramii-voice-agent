"""PostgreSQL engine, session factory, and schema initialization using SQLAlchemy 2.x."""

from __future__ import annotations

import os
from typing import Optional

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base

load_dotenv()


def get_database_url(database_url: Optional[str] = None) -> str:
    """Resolve DATABASE_URL from argument or environment without hardcoding credentials."""
    url = database_url or os.getenv("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL is not configured in environment variables.")
    return url


def create_db_engine(database_url: Optional[str] = None) -> Engine:
    """Create a SQLAlchemy 2.x engine for PostgreSQL (or SQLite in tests)."""
    url = get_database_url(database_url)
    return create_engine(url, future=True, pool_pre_ping=True)


def get_session_factory(engine: Engine) -> sessionmaker:
    """Create a configured SQLAlchemy sessionmaker."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def init_db(engine: Engine) -> None:
    """Initialize all relational tables and partial unique indexes."""
    Base.metadata.create_all(bind=engine)
