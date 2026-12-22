import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import SessionLocal, init_db
from app.db.models import Dish, Restaurant, VegType


DEFAULT_DATA_DIR = (
    Path(__file__).resolve().parents[3] / "data" / "twiggy_genie_v1"
)


def _load_records(data_dir: Path, filename: str) -> list[dict[str, Any]]:
    path = data_dir / filename
    with path.open(encoding="utf-8-sig") as data_file:
        records = json.load(data_file)
    if not isinstance(records, list):
        raise ValueError(f"{path} must contain a JSON array")
    return records


def seed_database(session: Session, data_dir: Path = DEFAULT_DATA_DIR) -> None:
    restaurants = _load_records(data_dir, "restaurants.json")
    dishes = _load_records(data_dir, "dishes.json")

    existing_restaurant_ids = set(session.scalars(select(Restaurant.id)))
    session.add_all(
        Restaurant(
            id=record["id"],
            name=record["name"],
            city=record["city"],
            cuisine=record["cuisine"],
            description=record["description"],
            latitude=record["lat"],
            longitude=record["lng"],
            rating=record["rating"],
            open_hours=record["open_hours"],
            is_open=record["is_open"],
            price_band=record["price_band"],
        )
        for record in restaurants
        if record["id"] not in existing_restaurant_ids
    )
    session.flush()

    existing_dish_ids = set(session.scalars(select(Dish.id)))
    session.add_all(
        Dish(
            id=record["id"],
            restaurant_id=record["restaurant_id"],
            name=record["name"],
            veg_type=VegType(record["veg_type"]),
            jain_friendly=record["jain_friendly"],
            spice_level=record["spice_level"],
            allergens=record["allergens"],
            price=record["price"],
            prep_minutes=record["prep_minutes"],
            rating=record["rating"],
        )
        for record in dishes
        if record["id"] not in existing_dish_ids
    )
    session.flush()


def main() -> None:
    init_db()
    with SessionLocal.begin() as session:
        seed_database(session)


if __name__ == "__main__":
    main()
