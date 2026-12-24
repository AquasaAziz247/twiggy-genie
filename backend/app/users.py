from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import AuthToken, Profile, User
from app.schemas import EvalTokenRequest
from app.security import hash_token, new_token

TOKEN_LIFETIME = timedelta(days=90)

def issue_token(session: Session, user_id: int) -> str:
    token = new_token()
    expires_at = datetime.now(timezone.utc) + TOKEN_LIFETIME
    session.add(AuthToken(token_hash=hash_token(token), user_id=user_id, expires_at=expires_at))
    return token

def create_eval_user(session: Session, data: EvalTokenRequest) -> str:
    user = User()
    session.add(user)
    session.flush()
    session.add(
        Profile(
            user_id=user.id,
            diet= data.diet,
            allergens=data.allergens,
            city=data.city.strip(),
            default_budget=data.budget,
        )
    )
    session.flush()
    return issue_token(session, user.id)
    