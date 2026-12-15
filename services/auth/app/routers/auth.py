from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.routers.deps import current_user, get_auth_service
from app.schemas.auth import LoginRequest, Me, RegisterRequest, TokenResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse, summary="Exchange credentials for a JWT")
def login(body: LoginRequest, svc: AuthService = Depends(get_auth_service)):
    token, user = svc.login(body.username, body.password)
    return TokenResponse(access_token=token, expires_in=get_settings().jwt_ttl_seconds,
                         role=user.role, username=user.username, full_name=user.full_name)


@router.post("/register", response_model=TokenResponse, status_code=201,
             summary="Create a shop customer account and sign it in (role customer, nothing else)",
             responses={409: {"description": "an account with this e-mail already exists"}})
def register(body: RegisterRequest, svc: AuthService = Depends(get_auth_service)):
    token, user = svc.register_customer(body.full_name, body.email, body.password)
    return TokenResponse(access_token=token, expires_in=get_settings().jwt_ttl_seconds,
                         role=user.role, username=user.username, full_name=user.full_name)


@router.get("/me", response_model=Me, summary="Identity carried by the current token")
def me(user=Depends(current_user)):
    return Me(username=user.username, role=user.role)
