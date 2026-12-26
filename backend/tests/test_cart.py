"""Uses the real database, but rolls everything back so nothing is saved."""
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import find_user_id
from app.cart import CartError, set_item, view_cart
from app.database import engine
from app.models import Dish, Restaurant
from app.schemas import EvalTokenRequest
from app.users import create_eval_user


@pytest.fixture
def session():
    with Session(engine) as s:
        yield s
        s.rollback()


@pytest.fixture
def user_id(session):
    data = EvalTokenRequest(diet="veg", allergens=["peanuts"], city="Pune", budget=500)
    return find_user_id(session, create_eval_user(session, data))


def dishes(session, *conditions, is_open=True):
    query = (select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
             .where(Restaurant.city == "Pune", Restaurant.is_open.is_(is_open), *conditions)
             .order_by(Dish.id))
    return session.scalars(query).all()


def safe_dishes(session):
    return dishes(session, Dish.veg_type == "veg", ~Dish.allergens.contains(["peanut"]))


def test_quantity_is_set_not_added(session, user_id):
    dish = safe_dishes(session)[0]
    set_item(session, user_id, dish.id, 1)
    result = set_item(session, user_id, dish.id, 2)
    assert result["total"] == dish.price * 2
    assert set_item(session, user_id, dish.id, 0)["items"] == []


def test_wrong_diet_and_allergen_are_blocked(session, user_id):
    meat = dishes(session, Dish.veg_type == "nonveg")[0]
    peanut = dishes(session, Dish.veg_type == "veg", Dish.allergens.contains(["peanut"]))[0]
    for dish in (meat, peanut):
        with pytest.raises(CartError):
            set_item(session, user_id, dish.id, 1)


def test_request_limit_is_enforced(session, user_id):
    dish = safe_dishes(session)[0]
    with pytest.raises(CartError, match="above your limit"):
        set_item(session, user_id, dish.id, 2, max_total=dish.price)


def test_one_restaurant_per_cart(session, user_id):
    all_safe = safe_dishes(session)
    first = all_safe[0]
    other = next(d for d in all_safe if d.restaurant_id != first.restaurant_id)
    set_item(session, user_id, first.id, 1)
    with pytest.raises(CartError, match="another restaurant"):
        set_item(session, user_id, other.id, 1)
    assert set_item(session, user_id, other.id, 1, replace_cart=True)["restaurant_id"] == other.restaurant_id


def test_closed_restaurant_cannot_take_items(session, user_id):
    query = (select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
             .where(Restaurant.is_open.is_(False), Restaurant.city == "Pune", Dish.veg_type == "veg"))
    dish = session.scalars(query).first()
    if dish is None:
        pytest.skip("no closed restaurant in Pune")
    with pytest.raises(CartError, match="closed"):
        set_item(session, user_id, dish.id, 1)
    assert view_cart(session, user_id)["items"] == []