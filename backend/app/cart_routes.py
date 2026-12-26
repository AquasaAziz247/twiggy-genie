from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import cart
from app.auth import current_user_id
from app.database import engine

router = APIRouter(prefix="/api/cart")


class CartItemRequest(BaseModel):
    dish_id: str
    quantity: int
    max_total: int | None = None
    replace_cart: bool = False


@router.get("")
def get_cart(user_id: int = Depends(current_user_id)) -> dict:
    with Session(engine) as session:
        return cart.view_cart(session, user_id)


@router.put("/items")
def put_item(data: CartItemRequest, user_id: int = Depends(current_user_id)) -> dict:
    try:
        with Session(engine) as session, session.begin():
            return cart.set_item(session, user_id, data.dish_id, data.quantity,
                                 data.max_total, data.replace_cart)
    except cart.CartError as error:
        raise HTTPException(409, str(error))