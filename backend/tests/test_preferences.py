import pytest

from app.services.errors import ServiceError
from app.services.preferences import normalize_allergens


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("peanuts", ["peanut"]),
        ("groundnut", ["peanut"]),
        ("tree nuts", ["tree_nut"]),
        ("nuts", ["tree_nut", "peanut"]),
        ("milk", ["dairy"]),
        ("lactose", ["dairy"]),
        ("wheat", ["gluten"]),
        ("eggs", ["egg"]),
        ("soya", ["soy"]),
        ("prawns", ["shellfish"]),
    ],
)
def test_allergen_aliases_normalize_to_catalogue_labels(
    value: str, expected: list[str]
) -> None:
    assert normalize_allergens([value]) == expected


def test_allergen_aliases_deduplicate_and_ignore_empty_placeholders() -> None:
    assert normalize_allergens(["peanuts", "groundnut", "-", " NONE ", ""]) == [
        "peanut"
    ]


def test_unknown_allergen_is_rejected_with_actionable_error() -> None:
    with pytest.raises(ServiceError, match="Unknown allergen 'pollen'"):
        normalize_allergens(["pollen"])
