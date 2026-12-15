"""JWT verification and role checks.

The gateway already rejects a missing or badly signed token (401). The service checks it again
(defence in depth: a call that bypasses the gateway inside the network is still refused) and
enforces the role required by each endpoint (403). `admin` is allowed everywhere.
"""
import time
from dataclasses import dataclass

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.exceptions.errors import Forbidden, Unauthorized

ROLES = ("admin", "catalog_manager", "analyst", "logistics", "service_account", "customer")
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    subject: str
    role: str
    token: str
    customer_id: int | None = None      # `cid` claim, only present in customer tokens
    name: str | None = None


def issue_token(subject: str, role: str, ttl_seconds: int | None = None, extra: dict | None = None) -> str:
    s = get_settings()
    now = int(time.time())
    claims = {**(extra or {}), "sub": subject, "role": role, "iss": s.jwt_issuer, "iat": now,
              "exp": now + (ttl_seconds or s.jwt_ttl_seconds)}
    return jwt.encode(claims, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    s = get_settings()
    try:
        return jwt.decode(token, s.jwt_secret, algorithms=["HS256"], issuer=s.jwt_issuer,
                          options={"require": ["exp", "sub", "role", "iss"]})
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise Unauthorized("invalid token") from exc


def current_principal(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise Unauthorized("missing bearer token")
    claims = decode_token(creds.credentials)
    if claims["role"] not in ROLES:
        raise Forbidden("unknown role")
    cid = claims.get("cid")
    return Principal(subject=str(claims["sub"]), role=claims["role"], token=creds.credentials,
                     customer_id=cid if isinstance(cid, int) and cid > 0 else None, name=claims.get("name"))


def require_roles(*roles: str):
    """FastAPI dependency: 401 without a valid token, 403 when the role is not allowed."""
    allowed = set(roles) | {"admin"}

    def checker(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.role not in allowed:
            raise Forbidden(f"role '{principal.role}' is not allowed to perform this action")
        return principal

    return checker
