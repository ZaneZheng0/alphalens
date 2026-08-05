"""Shared synchronous SQLAlchemy bootstrap for API and Worker runtimes."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def create_database_engine(database_url: str) -> Engine:
    """Create a bounded engine without opening a connection eagerly."""

    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return the only supported transaction/session factory."""

    return sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
    )
