import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.auth import current_user_id
from app.cart_routes import router as cart_router
from app import catalog, orders
from app.mcp_server import mcp, mcp_app
from app.database import engine
from app.models import Profile
from app.schemas import EvalTokenRequest, TokenResponse
from app.users import create_eval_user

@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(orders.simulator())
    async with mcp.session_manager.run():
        yield
    task.cancel()


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.include_router(cart_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/eval/token", response_model=TokenResponse)
def eval_token(data: EvalTokenRequest) -> TokenResponse:
    with Session(engine) as session, session.begin():
        token = create_eval_user(session, data)
    return TokenResponse(token=token)


@app.get("/api/me")
def me(user_id: int = Depends(current_user_id)) -> dict:
    with Session(engine) as session:
        profile = session.get(Profile, user_id)
        return {"user_id": user_id, "diet": profile.diet, "allergens": profile.allergens, "city": profile.city}


@app.get("/api/restaurants")
def restaurants(
    cuisine: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    min_spice: int | None = None,
    veg_only: bool = False,
    user_id: int = Depends(current_user_id),
) -> list[dict]:
    with Session(engine) as session:
        return catalog.search_restaurants(
            session, user_id, cuisine, max_price, min_rating, max_eta, min_spice, veg_only
        )


@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(
    restaurant_id: str,
    max_price: int | None = None,
    min_spice: int | None = None,
    user_id: int = Depends(current_user_id),
) -> list[dict]:
    with Session(engine) as session:
        try:
            return catalog.get_menu(session, user_id, restaurant_id, max_price, min_spice)
        except ValueError as error:
            raise HTTPException(404, str(error))


app.mount("/", mcp_app)  # serves /mcp; keep this as the last line
