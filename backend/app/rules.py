KNOWN_ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}


def diet_allows(diet: str, veg_type: str, jain_friendly: bool) -> bool:
    if diet == "nonveg":
        return veg_type in {"veg", "egg", "nonveg"}
    if diet == "eggetarian":
        return veg_type in {"veg", "egg"}
    if diet == "veg":
        return veg_type == "veg"
    if diet == "jain":
        return veg_type == "veg" and jain_friendly
    return False  # unknown diet: block


def dish_problems(dish, diet: str, user_allergens: list[str]) -> list[str]:
    """Reasons this user must not order this dish. An empty list means allowed."""
    problems = []
    if not diet_allows(diet, dish.veg_type, dish.jain_friendly):
        problems.append(f"not allowed for a {diet} diet")
    unknown = set(user_allergens) - KNOWN_ALLERGENS
    if unknown:
        problems.append(f"cannot verify allergen: {', '.join(sorted(unknown))}")
    found = set(user_allergens) & set(dish.allergens)
    if found:
        problems.append(f"contains {', '.join(sorted(found))}")
    return problems