import os

os.environ.setdefault("JWT_SECRET", "test-secret")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.routers.deps import get_auth_service  # noqa: E402
from app.security.jwt import issue_token  # noqa: E402
from app.services.auth_service import AuthService, hash_password  # noqa: E402


class FakeUserRepository:
    def __init__(self):
        self.users: dict[int, User] = {}

    def get(self, user_id):
        return self.users.get(user_id)

    def get_by_username(self, username):
        return next((u for u in self.users.values() if u.username == username), None)

    def list(self):
        return list(self.users.values())

    def count(self):
        return len(self.users)

    def add(self, user):
        from app.exceptions.errors import Conflict
        if self.get_by_username(user.username):
            raise Conflict("username already exists", code="username_taken")
        user.id = len(self.users) + 1
        self.users[user.id] = user
        return user

    def save(self, user):
        return user


@pytest.fixture
def repo():
    r = FakeUserRepository()
    r.add(User(username="alice", password_hash=hash_password("s3cret-pass"), role="analyst", active=True))
    r.add(User(username="admin", password_hash=hash_password("s3cret-pass"), role="admin", active=True))
    r.add(User(username="carol", password_hash=hash_password("s3cret-pass"), role="logistics", active=True))
    r.add(User(username="bob", password_hash=hash_password("s3cret-pass"), role="logistics", active=False))
    return r


@pytest.fixture
def client(repo):
    app.dependency_overrides[get_auth_service] = lambda: AuthService(repo)
    yield TestClient(app)
    app.dependency_overrides.clear()


def bearer(role, sub=None):
    sub = sub or {"admin": "admin", "analyst": "alice", "logistics": "carol"}.get(role, "tester")
    return {"Authorization": f"Bearer {issue_token(sub, role)}"}
