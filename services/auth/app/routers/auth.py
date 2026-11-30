from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.routers.deps import get_auth_service
from app.schemas.auth import LoginRequest, Me, TokenResponse
from app.security.jwt import Principal, current_principal
from app.services.auth_service import AuthService

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse, summary="Exchange credentials for a JWT")
def login(body: LoginRequest, svc: AuthService = Depends(get_auth_service)):
    token, user = svc.login(body.username, body.password)
    return TokenResponse(access_token=token, expires_in=get_settings().jwt_ttl_seconds,
                         role=user.role, username=user.username)


@router.get("/me", response_model=Me, summary="Identity carried by the current token")
def me(principal: Principal = Depends(current_principal)):
    return Me(username=principal.subject, role=principal.role)
