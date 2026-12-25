import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Profile, Restaurant
from app.rules import dish_problems

SPEED_KMPH = 20  # assumed average delivery speed in city traffic
CITY_ALIASES = {"bangalore": "bengaluru", "bombay": "mumbai", "new delhi": "delhi", "madras": "chennai"}


def city_key(city: str) -> str:
    key = city.strip().lower()
    return CITY_ALIASES.get(key, key)


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line distance on a sphere (haversine formula)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def travel_minutes(session: Session, profile: Profile, restaurant: Restaurant) -> int:
    if profile.lat is not None and profile.lng is not None:
        lat, lng = profile.lat, profile.lng
    else:  # no saved address: use the middle of the city's restaurants
        lat, lng = session.execute(
            select(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
            .where(func.lower(Restaurant.city) == city_key(profile.city))
        ).one()
    km = distance_km(lat, lng, restaurant.lat, restaurant.lng)
    return math.ceil(km / SPEED_KMPH * 60)


def dish_view(dish: Dish, travel: int) -> dict:
    return {
        "dish_id": dish.id, "name": dish.name, "price": dish.price, "veg_type": dish.veg_type,
        "spice_level": dish.spice_level, "allergens": dish.allergens, "rating": dish.rating,
        "eta_minutes": dish.prep_minutes + travel,
    }


def allowed_dishes(session: Session, profile: Profile, restaurant: Restaurant,
                   max_price: int | None = None, min_spice: int | None = None,
                   veg_only: bool = False) -> list[dict]:
    travel = travel_minutes(session, profile, restaurant)
    query = select(Dish).where(Dish.restaurant_id == restaurant.id).order_by(Dish.price, Dish.id)
    if max_price is not None:
        query = query.where(Dish.price <= max_price)
    if min_spice is not None:
        query = query.where(Dish.spice_level >= min_spice)
    if veg_only:
        query = query.where(Dish.veg_type == "veg")
    return [dish_view(d, travel) for d in session.scalars(query)
            if not dish_problems(d, profile.diet, profile.allergens)]


def search_restaurants(session: Session, user_id: int, cuisine: str | None = None,
                       max_price: int | None = None, min_rating: float | None = None,
                       max_eta: int | None = None, min_spice: int | None = None,
                       veg_only: bool = False, limit: int = 10) -> list[dict]:
    profile = session.get(Profile, user_id)
    query = select(Restaurant).where(
        func.lower(Restaurant.city) == city_key(profile.city), Restaurant.is_open.is_(True)
    ).order_by(Restaurant.rating.desc(), Restaurant.id)
    if cuisine:
        query = query.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)

    results = []
    for restaurant in session.scalars(query):
        dishes = allowed_dishes(session, profile, restaurant, max_price, min_spice, veg_only)
        if max_eta is not None:
            dishes = [d for d in dishes if d["eta_minutes"] <= max_eta]
        if dishes:
            results.append({
                "restaurant_id": restaurant.id, "name": restaurant.name,
                "cuisine": restaurant.cuisine, "rating": restaurant.rating,
                "eta_minutes": min(d["eta_minutes"] for d in dishes),
                "cheapest_price": dishes[0]["price"], "matching_dishes": len(dishes),
            })
        if len(results) == limit:
            break
    return results


def get_menu(session: Session, user_id: int, restaurant_id: str,
             max_price: int | None = None, min_spice: int | None = None) -> list[dict]:
    profile = session.get(Profile, user_id)
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None or restaurant.city.lower() != city_key(profile.city):
        raise ValueError("Restaurant not found in your city")
    if not restaurant.is_open:
        raise ValueError("Restaurant is closed")
    return allowed_dishes(session, profile, restaurant, max_price, min_spice)