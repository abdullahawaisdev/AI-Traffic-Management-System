"""FastAPI authentication and authorisation dependencies."""
from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import decode_access_token
from ..models import User

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_HIERARCHY = {"admin": 3, "operator": 2, "viewer": 1}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid authentication token")
    user = db.execute(select(User).where(User.id == int(user_id))).scalars().first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="This account is inactive or no longer exists")
    return user


def require_roles(*roles: str) -> Callable[..., User]:
    allowed = set(roles)

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role_name not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Your role '{user.role_name}' is not permitted to perform this action. "
                    f"Required: {', '.join(sorted(allowed))}."
                ),
            )
        return user

    return dependency


require_admin = require_roles("admin")
require_operator = require_roles("admin", "operator")
require_viewer = require_roles("admin", "operator", "viewer")