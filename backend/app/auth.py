from datetime import datetime,timezone

from fastapi import Depends,HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine
from app.models import AuthToken
from app.security import hash_token

bearer = HTTPBearer(auto_error=False)

def find_user_id(session: Session, token: str) -> int | None:
    query = select(AuthToken.user_id).where(
        AuthToken.token_hash == hash_token(token),
        AuthToken.expires_at > datetime.now(timezone.utc),
    )
    return session.execute(query).scalar_one_or_none()


def current_user_id(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> int:
    if credentials:
        with Session(engine) as session:
            user_id = find_user_id(session, credentials.credentials)
        if user_id is not None:
            return user_id
    raise HTTPException(401, "Invalid or missing token", headers={"WWW-Authenticate": "Bearer"}
)