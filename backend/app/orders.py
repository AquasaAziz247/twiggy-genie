import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cart import CartError, locked_cart, view_cart
from app.database import engine
from app.models import Dish, Profile, Restaurant
from app.order_models import CartItem, Confirmation, Order, OrderEvent, OrderItem
from app.rules import dish_problems
from app.security import hash_token

FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
STEP = timedelta(seconds=60)  # simulated time spent in each status
LIFETIME = timedelta(minutes=10)  # how long a confirmation id is valid
has_active_orders = True  # lets the simulator leave the database alone when idle


def now() -> datetime:
    return datetime.now(timezone.utc)


def checked_cart(session: Session, user_id: int) -> dict:
    """The cart, only if every dish is still safe and its restaurant is open."""
    view = view_cart(session, user_id)
    if not view["items"]:
        raise CartError("Your cart is empty")
    profile = session.get(Profile, user_id)
    for item in view["items"]:
        dish = session.get(Dish, item["dish_id"])
        problems = dish_problems(dish, profile.diet, profile.allergens)
        if problems:
            raise CartError(f"{dish.name}: {'; '.join(problems)}")
    if not session.get(Restaurant, view["restaurant_id"]).is_open:
        raise CartError("Restaurant is closed")
    return view


def new_confirmation(session, user_id, version, total, second_step=False) -> str:
    code = secrets.token_urlsafe(16)
    session.add(Confirmation(id=hash_token(code), user_id=user_id, cart_version=version,
                             total=total, high_value_step=second_step, expires_at=now() + LIFETIME))
    return code


def preview(session: Session, user_id: int) -> dict:
    cart = locked_cart(session, user_id)
    view = checked_cart(session, user_id)
    return view | {"confirmation_id": new_confirmation(session, user_id, cart.version, view["total"])}


def place(session: Session, user_id: int, confirmation_id: str) -> dict:
    global has_active_orders
    cart = locked_cart(session, user_id)  # one order at a time per user
    conf = session.get(Confirmation, hash_token(confirmation_id), with_for_update=True)
    if conf is None or conf.user_id != user_id:
        raise CartError("Invalid confirmation id. Call preview_order first")
    if conf.used_at is not None:
        raise CartError("This confirmation id was already used")
    if conf.expires_at <= now():
        raise CartError("This confirmation id has expired")
    if conf.cart_version != cart.version:
        raise CartError("The cart changed after the preview. Preview again")
    view = checked_cart(session, user_id)
    if view["total"] != conf.total:
        raise CartError("Prices changed. Preview again")
    conf.used_at = now()

    needs_more = view["over_default_budget"] or view["above_high_value_limit"]
    if needs_more and not conf.high_value_step:
        code = new_confirmation(session, user_id, cart.version, view["total"], second_step=True)
        return {"status": "CONFIRMATION_REQUIRED", "order_id": None, "total": view["total"],
                "confirmation_id": code,
                "message": "Above your budget or ₹2,000. NOT placed. Ask the user again, "
                           "then call place_order with this new confirmation_id."}

    order = Order(user_id=user_id, restaurant_id=view["restaurant_id"], status=FLOW[0],
                  total=view["total"], eta_minutes=view["eta_minutes"])
    session.add(order)
    session.flush()
    for i in view["items"]:
        session.add(OrderItem(order_id=order.id, dish_id=i["dish_id"], name=i["name"],
                              price=i["price"], quantity=i["quantity"]))
    session.add(OrderEvent(order_id=order.id, status=FLOW[0]))
    for item in session.scalars(select(CartItem).where(CartItem.user_id == user_id)):
        session.delete(item)
    cart.restaurant_id, cart.version = None, cart.version + 1
    has_active_orders = True
    return {"status": FLOW[0], "order_id": order.id, "total": order.total,
            "confirmation_id": None, "message": "Order placed"}


def own_order(session: Session, user_id: int, order_id: int) -> Order:
    order = session.get(Order, order_id, with_for_update=True)
    if order is None or order.user_id != user_id:
        raise CartError("Order not found")
    return order


def summary(order: Order) -> dict:
    return {"order_id": order.id, "status": order.status, "total": order.total,
            "eta_minutes": order.eta_minutes}


def track(session: Session, user_id: int, order_id: int) -> dict:
    return summary(own_order(session, user_id, order_id))


def cancel(session: Session, user_id: int, order_id: int) -> dict:
    order = own_order(session, user_id, order_id)
    if order.status not in ("PLACED", "ACCEPTED"):
        raise CartError(f"Cannot cancel an order that is {order.status}")
    order.status = "CANCELLED"
    session.add(OrderEvent(order_id=order.id, status=order.status))
    return summary(order)


def advance_orders() -> None:
    """Move each due order forward by exactly one status."""
    global has_active_orders
    with Session(engine) as session, session.begin():
        active = session.scalars(select(Order).where(Order.status.in_(FLOW[:-1]))
                                 .with_for_update(skip_locked=True)).all()
        has_active_orders = bool(active)
        for order in active:
            step = FLOW.index(order.status)
            if now() >= order.created_at + STEP * (step + 1):
                order.status = FLOW[step + 1]
                session.add(OrderEvent(order_id=order.id, status=order.status))


async def simulator() -> None:
    while True:
        if has_active_orders:
            try:
                await asyncio.to_thread(advance_orders)
            except Exception:
                logging.exception("order simulator failed")
        await asyncio.sleep(15)
