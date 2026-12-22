import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Base


def create_database_engine(database_url: str | None = None) -> Engine:
    url = database_url or os.getenv("DATABASE_URL") or "sqlite:///./twiggy_genie.db"
    parsed_url = make_url(url)
    if parsed_url.drivername in {"postgres", "postgresql"}:
        parsed_url = parsed_url.set(drivername="postgresql+psycopg")

    connect_args = (
        {"check_same_thread": False}
        if parsed_url.drivername.startswith("sqlite")
        else {}
    )
    return create_engine(parsed_url, connect_args=connect_args, pool_pre_ping=True)


engine = create_database_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db(target_engine: Engine = engine) -> None:
    Base.metadata.create_all(bind=target_engine)


def get_session() -> Generator[Session, None, None]:
    with SessionLocal.begin() as session:
        yield session
