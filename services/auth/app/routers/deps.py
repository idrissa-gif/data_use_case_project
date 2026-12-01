from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.exceptions.errors import Forbidden, Unauthorized
from app.repositories.user_repository import UserRepository
from app.security.jwt import Principal, current_principal
from app.services.auth_service import AuthService


def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(UserRepository(db))


def current_user(principal: Principal = Depends(current_principal), svc: AuthService = Depends(get_auth_service)):
    """JWTs are stateless: the auth service re-reads the user so a disabled or demoted account
    loses access to its endpoints immediately instead of when the token expires."""
    user = svc.repo.get_by_username(principal.subject)
    if not user or not user.active:
        raise Unauthorized("account disabled or deleted", code="account_disabled")
    if user.role != principal.role:
        raise Unauthorized("role changed, please log in again", code="stale_token")
    return user


def require_admin(user=Depends(current_user)):
    if user.role != "admin":
        raise Forbidden("admin role required")
    return user
