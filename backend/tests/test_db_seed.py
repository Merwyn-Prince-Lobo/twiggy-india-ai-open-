import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session

from app.db.database import create_database_engine, init_db
from app.db.models import Diet, Dish, Restaurant, User
from app.db.seed import DEFAULT_DATA_DIR, seed_database


@pytest.fixture
def session():
    test_engine = create_engine("sqlite://")
    init_db(test_engine)
    with Session(test_engine) as test_session:
        yield test_session
    test_engine.dispose()


def test_seed_preserves_dataset_ids_and_is_repeatable(session: Session) -> None:
    seed_database(session)
    session.flush()
    seed_database(session)

    assert session.scalar(select(func.count()).select_from(Restaurant)) == 120
    assert session.scalar(select(func.count()).select_from(Dish)) == 3000

    restaurant = session.get(Restaurant, "R001")
    dish = session.get(Dish, "D0001")
    assert restaurant is not None
    assert dish is not None
    assert dish.restaurant is restaurant
    assert dish.allergens == []
    assert restaurant.name == "Chaat Hub 1"


def test_user_profile_defaults_support_eval_profiles(session: Session) -> None:
    user = User(city="Bengaluru")
    session.add(user)
    session.flush()

    assert user.diet is Diet.veg
    assert user.allergens == []
    assert user.budget == 500
    assert user.default_budget == 500

    eggetarian = User(diet=Diet.eggetarian)
    session.add(eggetarian)
    session.flush()
    assert eggetarian.diet is Diet.eggetarian


def test_seed_rejects_non_array_dataset_file(session: Session, tmp_path: Path) -> None:
    (tmp_path / "restaurants.json").write_text(
        json.dumps({"id": "R001"}), encoding="utf-8"
    )
    (tmp_path / "dishes.json").write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="restaurants.json must contain a JSON array"):
        seed_database(session, tmp_path)


def test_default_data_directory_exists() -> None:
    assert (DEFAULT_DATA_DIR / "restaurants.json").is_file()
    assert (DEFAULT_DATA_DIR / "dishes.json").is_file()


def test_postgres_urls_use_psycopg_three() -> None:
    test_engine = create_database_engine("postgresql://user:password@localhost/db")

    assert test_engine.url.drivername == "postgresql+psycopg"
    test_engine.dispose()


def test_empty_database_url_uses_the_local_sqlite_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    test_engine = create_database_engine("")

    assert test_engine.url.drivername == "sqlite"
    assert test_engine.url.database == "./twiggy_genie.db"
    test_engine.dispose()


def test_sqlite_init_migrates_legacy_budget_column() -> None:
    test_engine = create_engine("sqlite://")
    with test_engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE users (
                id VARCHAR(36) PRIMARY KEY,
                email VARCHAR(320),
                password_hash VARCHAR(255),
                city VARCHAR(100),
                address TEXT,
                latitude NUMERIC(9, 6),
                longitude NUMERIC(9, 6),
                diet VARCHAR(20) NOT NULL,
                allergens JSON NOT NULL,
                budget INTEGER NOT NULL DEFAULT 500,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.exec_driver_sql(
            "INSERT INTO users (id, diet, allergens, budget, created_at) "
            "VALUES ('legacy-user', 'veg', '[]', 1250, CURRENT_TIMESTAMP)"
        )

    init_db(test_engine)
    with test_engine.begin() as connection:
        assert connection.exec_driver_sql(
            "SELECT default_budget FROM users WHERE id = 'legacy-user'"
        ).scalar_one() == 1250
    with Session(test_engine) as session:
        new_user = User(city="Bengaluru", default_budget=750)
        session.add(new_user)
        session.flush()
        assert new_user.legacy_budget == 750
    test_engine.dispose()


def test_sqlite_init_adds_provider_data_to_saved_genie_messages() -> None:
    test_engine = create_engine("sqlite://")
    with test_engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE genie_conversations (
                id VARCHAR(36) PRIMARY KEY,
                user_id VARCHAR(36) NOT NULL,
                pending_confirmation_id VARCHAR(36),
                pending_total INTEGER,
                pending_stage VARCHAR(32),
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """
        )
        connection.exec_driver_sql(
            """
            CREATE TABLE genie_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id VARCHAR(36) NOT NULL,
                role VARCHAR(16) NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )

    init_db(test_engine)

    assert "provider_data" in {
        column["name"] for column in inspect(test_engine).get_columns("genie_messages")
    }
    test_engine.dispose()


def test_schema_includes_commerce_and_confirmation_tables(session: Session) -> None:
    table_names = inspect(session.get_bind()).get_table_names()
    inspector = inspect(session.get_bind())

    assert {
        "users",
        "restaurants",
        "dishes",
        "carts",
        "cart_items",
        "order_confirmations",
        "orders",
        "order_items",
    } <= set(table_names)
    assert {
        "email",
        "password_hash",
        "address",
        "city",
        "diet",
        "allergens",
        "default_budget",
    } <= {column["name"] for column in inspector.get_columns("users")}
    assert inspector.get_foreign_keys("carts")[0]["referred_table"] == "users"
    assert inspector.get_foreign_keys("orders")[0]["referred_table"] == "users"
    assert inspector.get_foreign_keys("order_confirmations")[0][
        "referred_table"
    ] == "users"
