"""MCP tools. No business rules here: each tool calls the service layer."""
import os

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import cart, catalog, orders
from app.auth import find_user_id
from app.database import engine

BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "http://127.0.0.1:8000")


class Verifier:
    async def verify_token(self, token: str) -> AccessToken | None:
        with Session(engine) as session:
            user_id = find_user_id(session, token)
        return None if user_id is None else AccessToken(token=token, client_id=str(user_id), scopes=[])


mcp = MCPServer("twiggy", token_verifier=Verifier(), auth=AuthSettings(
    issuer_url=BASE_URL, resource_server_url=f"{BASE_URL}/mcp"))


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    rating: float
    eta_minutes: int
    cheapest_price: int
    matching_dishes: int


class DishOut(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: str
    spice_level: int
    allergens: list[str]
    rating: float
    eta_minutes: int


class LineOut(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    line_total: int


class CartOut(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[LineOut]
    total: int
    eta_minutes: int | None
    over_default_budget: bool
    above_high_value_limit: bool


class PreviewOut(CartOut):
    confirmation_id: str


class PlaceOut(BaseModel):
    status: str
    order_id: int | None
    total: int
    confirmation_id: str | None
    message: str


class OrderOut(BaseModel):
    order_id: int
    status: str
    total: int
    eta_minutes: int


def run(function, *args):
    """Run a service call in one transaction, as the user who owns the token."""
    user_id = int(get_access_token().client_id)
    try:
        with Session(engine) as session, session.begin():
            return function(session, user_id, *args)
    except ValueError as error:
        raise ToolError(str(error))


@mcp.tool()
def search_restaurants(cuisine: str | None = None, max_price: int | None = None,
                       min_rating: float | None = None, max_eta: int | None = None,
                       min_spice: int | None = None, veg_only: bool = False) -> list[RestaurantOut]:
    """Find open restaurants with dishes safe for this user. Spice is 0-5, prices in rupees."""
    return run(catalog.search_restaurants, cuisine, max_price, min_rating, max_eta, min_spice, veg_only)


@mcp.tool()
def get_menu(restaurant_id: str, max_price: int | None = None,
             min_spice: int | None = None) -> list[DishOut]:
    """List the dishes at a restaurant that are safe for this user."""
    return run(catalog.get_menu, restaurant_id, max_price, min_spice)


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1, max_total: int | None = None,
                replace_cart: bool = False) -> CartOut:
    """SET a dish's quantity in the cart (0 removes it). Pass max_total if the user gave a limit."""
    return run(cart.set_item, dish_id, quantity, max_total, replace_cart)


@mcp.tool()
def view_cart() -> CartOut:
    """Show the current cart."""
    return run(cart.view_cart)


@mcp.tool()
def preview_order() -> PreviewOut:
    """Preview the cart and get a confirmation_id. Show the preview and ask the user to confirm."""
    return run(orders.preview)


@mcp.tool()
def place_order(confirmation_id: str) -> PlaceOut:
    """Place the order. Only call after the user has explicitly said yes to the preview."""
    return run(orders.place, confirmation_id)


@mcp.tool()
def track_order(order_id: int) -> OrderOut:
    """Get the status of one of this user's orders."""
    return run(orders.track, order_id)


@mcp.tool()
def cancel_order(order_id: int) -> OrderOut:
    """Cancel an order that is not yet being prepared."""
    return run(orders.cancel, order_id)


# DNS rebinding protection is for local servers; here every request needs a bearer token.
mcp_app = mcp.streamable_http_app(
    stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
