import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Restaurant

_CITY_ALIASES = {"bangalore": "bengaluru"}


def list_cities(session: Session) -> list[str]:
    return list(
        session.scalars(
            select(Restaurant.city).distinct().order_by(Restaurant.city)
        )
    )


def canonical_city(session: Session, city: str | None) -> str | None:
    if city is None or not city.strip():
        return None

    requested = city.strip()
    cities = {name.casefold(): name for name in list_cities(session)}
    aliased = _CITY_ALIASES.get(requested.casefold(), requested)
    return cities.get(aliased.casefold(), cities.get(requested.casefold(), requested))


def city_from_text(session: Session, text: str) -> str | None:
    cities = {name.casefold(): name for name in list_cities(session)}
    candidates = {name: name for name in cities.values()}
    for alias, canonical in _CITY_ALIASES.items():
        match = cities.get(canonical.casefold())
        if match is not None:
            candidates[alias] = match

    matches: list[tuple[int, int, str]] = []
    for candidate, canonical in candidates.items():
        match = re.search(
            rf"(?<!\w){re.escape(candidate)}(?!\w)",
            text,
            flags=re.IGNORECASE,
        )
        if match is not None:
            matches.append((match.start(), -len(candidate), canonical))
    return min(matches)[2] if matches else None
