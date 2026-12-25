from types import SimpleNamespace

from app.rules import dish_problems


def dish(veg_type="veg", jain=False, allergens=()):
    return SimpleNamespace(veg_type=veg_type, jain_friendly=jain, allergens=list(allergens))


def test_veg_user_cannot_order_egg_or_meat():
    assert dish_problems(dish("egg"), "veg", [])
    assert dish_problems(dish("nonveg"), "veg", [])


def test_eggetarian_can_order_egg_but_not_meat():
    assert dish_problems(dish("egg"), "eggetarian", []) == []
    assert dish_problems(dish("nonveg"), "eggetarian", [])


def test_jain_needs_jain_friendly_dish():
    assert dish_problems(dish(jain=False), "jain", [])
    assert dish_problems(dish(jain=True), "jain", []) == []


def test_allergen_is_blocked():
    assert dish_problems(dish(allergens=["peanut"]), "nonveg", ["peanut"])


def test_unrecognised_allergen_blocks_everything():
    assert dish_problems(dish(), "nonveg", ["sesame"])