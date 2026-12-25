import os
from collections.abc import Generator

from sqlalchemy import create_engine, inspect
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
    if target_engine.dialect.name == "sqlite":
        inspector = inspect(target_engine)
        if inspector.has_table("users"):
            user_columns = {
                column["name"] for column in inspector.get_columns("users")
            }
            if "default_budget" not in user_columns:
                with target_engine.begin() as connection:
                    connection.exec_driver_sql(
                        "ALTER TABLE users ADD COLUMN "
                        "default_budget INTEGER NOT NULL DEFAULT 500"
                    )
                    if "budget" in user_columns:
                        connection.exec_driver_sql(
                            "UPDATE users SET default_budget = budget"
                        )
    Base.metadata.create_all(bind=target_engine)
    inspector = inspect(target_engine)
    if inspector.has_table("genie_messages"):
        message_columns = {
            column["name"] for column in inspector.get_columns("genie_messages")
        }
        if "provider_data" not in message_columns:
            with target_engine.begin() as connection:
                connection.exec_driver_sql(
                    "ALTER TABLE genie_messages ADD COLUMN provider_data JSON"
                )


def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
