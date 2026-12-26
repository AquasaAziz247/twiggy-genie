from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.catalog import city_key, travel_minutes
from app.models import Dish, Profile, Restaurant
from app.order_models import Cart, CartItem
from app.rules import dish_problems

MAX_QUANTITY = 50
HIGH_VALUE_LIMIT = 2000


class CartError(ValueError):
    """A cart change that the rules do not allow."""


def locked_cart(session: Session, user_id: int) -> Cart:
    """Create the cart if needed, then lock its row until the transaction ends."""
    session.execute(insert(Cart).values(user_id=user_id, version=0).on_conflict_do_nothing())
    return session.scalars(select(Cart).where(Cart.user_id == user_id).with_for_update()).one()


def view_cart(session: Session, user_id: int) -> dict:
    profile = session.get(Profile, user_id)
    rows = session.execute(
        select(CartItem, Dish)
        .join(Dish, CartItem.dish_id == Dish.id)
        .where(CartItem.user_id == user_id)
        .order_by(Dish.id)
    ).all()
    items = [
        {"dish_id": dish.id, "name": dish.name, "price": dish.price,
         "quantity": item.quantity, "line_total": dish.price * item.quantity}
        for item, dish in rows
    ]
    total = sum(item["line_total"] for item in items)
    restaurant = session.get(Restaurant, rows[0][1].restaurant_id) if rows else None
    eta = None
    if restaurant:
        eta = max(dish.prep_minutes for _, dish in rows) + travel_minutes(session, profile, restaurant)
    return {
        "restaurant_id": restaurant.id if restaurant else None,
        "restaurant_name": restaurant.name if restaurant else None,
        "items": items,
        "total": total,
        "eta_minutes": eta,
        "over_default_budget": profile.default_budget is not None and total > profile.default_budget,
        "above_high_value_limit": total > HIGH_VALUE_LIMIT,
    }


def set_item(session: Session, user_id: int, dish_id: str, quantity: int,
             max_total: int | None = None, replace_cart: bool = False) -> dict:
    """Set a dish to this quantity (0 removes it). The caller owns the transaction."""
    if not 0 <= quantity <= MAX_QUANTITY:
        raise CartError(f"Quantity must be between 0 and {MAX_QUANTITY}")
    cart = locked_cart(session, user_id)
    existing = session.get(CartItem, (user_id, dish_id))

    if quantity == 0:
        if existing is None:
            raise CartError("That dish is not in your cart")
        session.delete(existing)
        session.flush()
        if not session.scalars(select(CartItem).where(CartItem.user_id == user_id)).first():
            cart.restaurant_id = None
    else:
        profile = session.get(Profile, user_id)
        dish = session.get(Dish, dish_id)
        restaurant = session.get(Restaurant, dish.restaurant_id) if dish else None
        if restaurant is None or restaurant.city.lower() != city_key(profile.city):
            raise CartError("Dish not found in your city")
        if not restaurant.is_open:
            raise CartError("Restaurant is closed")
        problems = dish_problems(dish, profile.diet, profile.allergens)
        if problems:
            raise CartError(f"{dish.name}: {'; '.join(problems)}")

        if cart.restaurant_id not in (None, restaurant.id):
            if not replace_cart:
                raise CartError("Your cart has dishes from another restaurant; "
                                "set replace_cart to start a new cart")
            for old in session.scalars(select(CartItem).where(CartItem.user_id == user_id)):
                session.delete(old)
            session.flush()
            existing = None
        cart.restaurant_id = restaurant.id
        if existing:
            existing.quantity = quantity
        else:
            session.add(CartItem(user_id=user_id, dish_id=dish_id, quantity=quantity))

    cart.version += 1
    session.flush()
    result = view_cart(session, user_id)
    if max_total is not None and quantity > 0 and result["total"] > max_total:
        raise CartError(f"Cart total would be ₹{result['total']}, above your limit of ₹{max_total}")
    return result