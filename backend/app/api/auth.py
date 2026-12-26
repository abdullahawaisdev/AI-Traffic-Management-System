"""Authentication, self-service profile and administrator user management."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import get_db
from ..core.deps import get_current_user, require_admin
from ..core.security import create_access_token, hash_password, verify_password
from ..models import Role, User
from ..schemas.auth import (
    AdminUserCreate,
    LoginIn,
    PasswordChange,
    RegisterIn,
    TokenOut,
    UserAdminUpdate,
    UserOut,
    UserUpdateSelf,
)
from ..services.logging_service import log_info, log_warning
from ..services.serializers import user_payload

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
users_router = APIRouter(prefix="/api/users", tags=["Users"])


def _role(db: Session, name: str) -> Role:
    role = db.execute(select(Role).where(Role.name == name)).scalars().first()
    if role is None:
        raise HTTPException(status_code=500, detail=f"Role '{name}' is missing from the database")
    return role


def _token_response(user: User) -> TokenOut:
    token = create_access_token(str(user.id), {"role": user.role_name, "username": user.username})
    return TokenOut(
        access_token=token,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserOut(**user_payload(user)),
    )


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: Session = Depends(get_db)) -> TokenOut:
    if not settings.allow_self_registration:
        raise HTTPException(
            status_code=403,
            detail="Self-registration is disabled. Ask an administrator to create your account.",
        )
    if payload.role == "admin":
        raise HTTPException(status_code=403, detail="Administrator accounts cannot be self-registered")
    exists = db.execute(
        select(User).where(
            or_(
                func.lower(User.username) == payload.username.lower(),
                func.lower(User.email) == str(payload.email).lower(),
            )
        )
    ).scalars().first()
    if exists:
        raise HTTPException(status_code=409, detail="That username or email address is already registered")
    user = User(
        username=payload.username,
        email=str(payload.email),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role_id=_role(db, payload.role).id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_info("New account registered", username=user.username, role=user.role_name)
    return _token_response(user)


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    identifier = payload.username.strip().lower()
    # In production, demo credentials are disabled even if demo users exist in DB.
    env = (settings.environment or "").lower()
    if env in {"production", "prod"} and not settings.allow_demo_credentials:
        if identifier in {"admin", "operator", "viewer"}:
            log_warning("Blocked demo credential sign-in attempt in production", identifier=identifier[:80])
            raise HTTPException(status_code=401, detail="Incorrect username or password")

    user = db.execute(
        select(User).where(
            or_(func.lower(User.username) == identifier, func.lower(User.email) == identifier)
        )
    ).scalars().first()
    if user is None or not verify_password(payload.password, user.password_hash):
        log_warning("Failed sign-in attempt", identifier=identifier[:80])
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated")
    from ..core.database import utcnow

    user.last_login = utcnow()
    db.commit()
    db.refresh(user)
    log_info("User signed in", username=user.username, role=user.role_name)
    return _token_response(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(**user_payload(user))


@router.put("/me", response_model=UserOut)
def update_me(
    payload: UserUpdateSelf,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    if payload.email:
        email = str(payload.email).lower()
        clash = db.execute(
            select(User).where(func.lower(User.email) == email, User.id != user.id)
        ).scalars().first()
        if clash:
            raise HTTPException(status_code=409, detail="That email address is already in use")
        user.email = email
    if payload.full_name is not None:
        user.full_name = payload.full_name
    db.commit()
    db.refresh(user)
    return UserOut(**user_payload(user))


@router.post("/me/password", response_model=dict)
def change_password(
    payload: PasswordChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="The current password is incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="The new password must differ from the current one")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    log_info("Password changed", username=user.username)
    return {"detail": "Password updated successfully"}


# --------------------------------------------------------------- admin users
@users_router.get("", response_model=list[UserOut])
def list_users(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[UserOut]:
    users = db.execute(select(User).order_by(User.created_at)).scalars().all()
    return [UserOut(**user_payload(user)) for user in users]


@users_router.post("", response_model=UserOut, status_code=201)
def create_user(
    payload: AdminUserCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserOut:
    exists = db.execute(
        select(User).where(
            or_(
                func.lower(User.username) == payload.username.lower(),
                func.lower(User.email) == str(payload.email).lower(),
            )
        )
    ).scalars().first()
    if exists:
        raise HTTPException(status_code=409, detail="That username or email address already exists")
    user = User(
        username=payload.username,
        email=str(payload.email),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role_id=_role(db, payload.role).id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_info("Administrator created a user", actor=admin.username, username=user.username, role=user.role_name)
    return UserOut(**user_payload(user))


@users_router.put("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserAdminUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.email:
        email = str(payload.email).lower()
        clash = db.execute(
            select(User).where(func.lower(User.email) == email, User.id != user.id)
        ).scalars().first()
        if clash:
            raise HTTPException(status_code=409, detail="That email address is already in use")
        user.email = email
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.role is not None and payload.role != user.role_name:
        if user.id == admin.id and payload.role != "admin":
            raise HTTPException(status_code=400, detail="You cannot change your own administrator role")
        if user.role_name == "admin":
            active_admins = db.execute(
                select(func.count(User.id)).where(
                    User.role_id == user.role_id, User.is_active.is_(True)
                )
            ).scalar_one()
            if active_admins <= 1:
                raise HTTPException(
                    status_code=400, detail="At least one active administrator must remain"
                )
        user.role_id = _role(db, payload.role).id
    if payload.is_active is not None:
        if user.id == admin.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
        user.is_active = payload.is_active
    if payload.password:
        user.password_hash = hash_password(payload.password)
    db.commit()
    db.refresh(user)
    log_info("Administrator updated a user", actor=admin.username, username=user.username)
    return UserOut(**user_payload(user))


@users_router.delete("/{user_id}", response_model=dict)
def deactivate_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
    if user.role_name == "admin":
        admin_count = db.execute(
            select(func.count(User.id)).where(User.role_id == user.role_id, User.is_active.is_(True))
        ).scalar_one()
        if admin_count <= 1:
            raise HTTPException(status_code=400, detail="At least one active administrator must remain")
    user.is_active = False
    db.commit()
    log_info("Administrator deactivated a user", actor=admin.username, username=user.username)
    return {"detail": f"User '{user.username}' has been deactivated. Records are preserved."}
