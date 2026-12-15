"""Chatbot service: a Hugging Face model phrases answers built from the platform's own APIs (read-only)."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.observability import configure_logging, setup_observability
from app.exceptions.errors import register_exception_handlers
from app.routers import chat

SERVICE = "chatbot"
configure_logging(SERVICE)


@asynccontextmanager
async def lifespan(_: FastAPI):
    chat.get_engine().start()   # background load: /health answers while the model downloads
    yield


app = FastAPI(title="Market chatbot service", version="1.0.0", lifespan=lifespan,
              docs_url="/v1/chat/docs", openapi_url="/v1/chat/openapi.json")
register_exception_handlers(app)
setup_observability(app, SERVICE)
app.include_router(chat.router)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": SERVICE}
