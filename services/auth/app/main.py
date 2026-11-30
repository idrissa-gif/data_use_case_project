"""Auth service: issues JWTs (HS256) and manages users and roles (RBAC)."""
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import get_engine
from app.core.observability import configure_logging, setup_observability
from app.exceptions.errors import register_exception_handlers
from app.repositories.user_repository import UserRepository
from app.routers import admin, auth
from app.services.auth_service import AuthService

SERVICE = "auth"
configure_logging(SERVICE)
log = logging.getLogger(__name__)


def _bootstrap():
    if not get_settings().demo_users_password:
        return
    for attempt in range(10):  # the database may still be starting
        try:
            with sessionmaker(bind=get_engine())() as db:
                AuthService(UserRepository(db)).bootstrap_demo_users()
            return
        except Exception as exc:
            log.warning("bootstrap attempt %d failed: %r", attempt + 1, exc)
            time.sleep(2)


@asynccontextmanager
async def lifespan(_: FastAPI):
    _bootstrap()
    yield


app = FastAPI(title="Market auth service", version="1.0.0", lifespan=lifespan,
              docs_url="/v1/auth/docs", openapi_url="/v1/auth/openapi.json")
register_exception_handlers(app)
setup_observability(app, SERVICE)
app.include_router(auth.router)
app.include_router(admin.router)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": SERVICE}
