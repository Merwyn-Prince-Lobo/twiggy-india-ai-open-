from app.services.errors import ServiceError

_ALLERGEN_ALIASES: dict[str, tuple[str, ...]] = {
    "peanut": ("peanut",),
    "peanuts": ("peanut",),
    "groundnut": ("peanut",),
    "groundnuts": ("peanut",),
    "tree nut": ("tree_nut",),
    "tree nuts": ("tree_nut",),
    "tree_nut": ("tree_nut",),
    "nut": ("tree_nut", "peanut"),
    "nuts": ("tree_nut", "peanut"),
    "dairy": ("dairy",),
    "milk": ("dairy",),
    "lactose": ("dairy",),
    "gluten": ("gluten",),
    "wheat": ("gluten",),
    "egg": ("egg",),
    "eggs": ("egg",),
    "shellfish": ("shellfish",),
    "prawn": ("shellfish",),
    "prawns": ("shellfish",),
    "soy": ("soy",),
    "soya": ("soy",),
}


def normalize_allergens(allergens: list[str] | None) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for value in allergens or []:
        allergen = " ".join(value.strip().casefold().replace("-", " ").split())
        if not allergen or allergen in {"-", "none"}:
            continue
        aliases = _ALLERGEN_ALIASES.get(allergen)
        if aliases is None:
            raise ServiceError(
                f"Unknown allergen '{value.strip()}'. "
                "Use a supported allergen such as peanut, tree_nut, dairy, "
                "gluten, egg, shellfish, or soy.",
                status_code=422,
            )
        for canonical in aliases:
            if canonical not in seen:
                seen.add(canonical)
                normalized.append(canonical)
    return normalized
