"""Database engine, session factory and declarative base."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = "sqlite:///data.db"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(engine)


class Base(DeclarativeBase):
    """Declarative base for ORM models."""


def get_session():
    """FastAPI dependency yielding a database session."""
    with SessionLocal() as session:
        yield session
