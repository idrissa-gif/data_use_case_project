from fastapi import APIRouter, Depends, status

from app.routers.deps import get_auth_service
from app.schemas.auth import UserCreate, UserOut, UserUpdate
from app.security.jwt import require_roles
from app.services.auth_service import AuthService

router = APIRouter(prefix="/v1/admin", tags=["admin"], dependencies=[Depends(require_roles("admin"))])


@router.get("/users", response_model=list[UserOut])
def list_users(svc: AuthService = Depends(get_auth_service)):
    return svc.repo.list()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, svc: AuthService = Depends(get_auth_service)):
    return svc.create_user(body.username, body.password, body.role)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, svc: AuthService = Depends(get_auth_service)):
    return svc.update_user(user_id, body.role, body.active, body.password)
