import json
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Allergen = Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]


class Restaurant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: str
    cuisine: str
    description: str  # untrusted text: stored as-is, never treated as instructions
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: float = Field(ge=0, le=5)
    open_hours: str = Field(pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class Dish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)


def load_dataset(folder: Path) -> tuple[list[Restaurant], list[Dish]]:
    def read(name: str):
        return json.loads((folder / name).read_text(encoding="utf-8"))

    restaurants = [Restaurant.model_validate(row) for row in read("restaurants.json")]
    dishes = [Dish.model_validate(row) for row in read("dishes.json")]

    restaurant_ids = {r.id for r in restaurants}
    if len(restaurant_ids) != len(restaurants):
        raise ValueError("duplicate restaurant id")
    if len({d.id for d in dishes}) != len(dishes):
        raise ValueError("duplicate dish id")
    if any(d.restaurant_id not in restaurant_ids for d in dishes):
        raise ValueError("dish points to a missing restaurant")
    return restaurants, dishes


if __name__ == "__main__":
    restaurants, dishes = load_dataset(Path(sys.argv[1]))
    closed = sum(not r.is_open for r in restaurants)
    print(f"restaurants={len(restaurants)} dishes={len(dishes)} closed={closed}")