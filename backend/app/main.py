from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session

from app.database import engine
from app.schemas import EvalTokenRequest, TokenResponse
from app.users import create_eval_user
from app.auth import current_user_id
from app.models import Profile

app = FastAPI(title="Twiggy Genie")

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