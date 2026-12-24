from typing import Literal

from pydantic import BaseModel, Field, field_validator

ALLERGEN_ALIASES = {
    "peanuts": ["peanut"],
    "groudnut": ["peanut"],
    "groundnuts": ["peanut"],
    "tree nut": ["tree_nut"],
    "tree nuts": ["tree_nut"],
    "tree_nut": ["tree_nut"],
    "nuts": ["peanut", "tree_nut"],
    "eggs": ["egg"],
    "milk": ["dairy"],
    "lactose": ["dairy"],
    "wheat": ["gluten"],
    "soya": ["soy"],
}

def normalize_allergens(values: list[str]) -> list[str]:
    result: set[str] = set()
    for value in values:
        key = value.strip().lower()
        if key:
            result.update(ALLERGEN_ALIASES.get(key, [key]))
    return sorted(result)

class EvalTokenRequest(BaseModel):
    diet: Literal["veg","jain","eggetarian","nonveg"]
    allergens: list[str]
    city: str = Field(min_length=1, max_length=100)
    budget: int = Field(ge=0, le=1_000_000)


    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, values: list[str]) -> list[str]:
        return normalize_allergens(values)

class TokenResponse(BaseModel):
    token: str
    