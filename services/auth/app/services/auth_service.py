"""Authentication and user administration."""
import logging

import bcrypt

from app.core.config import get_settings
from app.exceptions.errors import NotFound, Unauthorized
from app.models.user import User
from app.security.jwt import issue_token

log = logging.getLogger(__name__)
# Compared against when the username does not exist, so a wrong username and a wrong password
# take the same time (no user enumeration through response timing).
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()
DEMO_ACCOUNTS = [("admin", "admin"), ("catalog", "catalog_manager"), ("analyst", "analyst"),
                 ("logistics", "logistics"), ("orders-service", "service_account")]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


class AuthService:
    def __init__(self, repo):
        self.repo = repo

    def login(self, username: str, password: str) -> tuple[str, User]:
        user = self.repo.get_by_username(username)
        ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
        if not user or not ok or not user.active:
            raise Unauthorized("invalid credentials", code="invalid_credentials")
        return issue_token(user.username, user.role), user

    def create_user(self, username: str, password: str, role: str) -> User:
        return self.repo.add(User(username=username, password_hash=hash_password(password), role=role, active=True))

    def update_user(self, user_id: int, role: str | None, active: bool | None, password: str | None) -> User:
        user = self.repo.get(user_id)
        if not user:
            raise NotFound("user not found")
        if role is not None:
            user.role = role
        if active is not None:
            user.active = active
        if password is not None:
            user.password_hash = hash_password(password)
        return self.repo.save(user)

    def bootstrap_demo_users(self) -> int:
        password = get_settings().demo_users_password
        if not password or self.repo.count() > 0:
            return 0
        for username, role in DEMO_ACCOUNTS:
            self.create_user(username, password, role)
        log.info("created %d demo accounts", len(DEMO_ACCOUNTS))
        return len(DEMO_ACCOUNTS)
