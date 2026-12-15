"""Two entry points, one engine.

POST /v1/chat       staff assistant, JWT required (any role); downstream RBAC applies to the caller's own token.
POST /v1/chat/shop  customer assistant, public (rate limited at the gateway); read-only, no personal data.
GET  /v1/chat/status  model state, for the UI.
"""
import threading
import time
from functools import lru_cache

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.llm.engine import LLMEngine
from app.llm.ollama import OllamaEngine
from app.security.jwt import Principal, current_principal, issue_token
from app.services.chat_service import ChatService
from app.tools.clients import Caller, Downstream
from app.tools.handlers import Tools

router = APIRouter(prefix="/v1/chat", tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ChatOut(BaseModel):
    answer: str
    intent: str
    source: str = Field(description="llm = written by the Hugging Face model, template = deterministic fallback")
    model: str | None
    data: dict = Field(description="Facts returned by the platform APIs; the only context the model sees")
    fallback_answer: str | None = None


@lru_cache
def get_engine() -> LLMEngine | OllamaEngine:
    s = get_settings()
    return OllamaEngine(s) if s.llm_backend == "ollama" else LLMEngine(s)


@lru_cache
def get_chat_service() -> ChatService:
    return ChatService(Tools(Downstream()), get_engine())


_shop_token = {"value": "", "at": 0.0}
_shop_lock = threading.Lock()


def _shop_caller(request: Request) -> Caller:
    with _shop_lock:
        if time.time() - _shop_token["at"] > 300:
            _shop_token.update(value=issue_token("chatbot-shop", "service_account"), at=time.time())
    return Caller(_shop_token["value"], "customer", "customer", getattr(request.state, "request_id", None))


def _limit(message: str) -> str:
    return message.strip()[: get_settings().max_message_chars]


@router.post("", response_model=ChatOut, summary="Staff assistant (role-aware)")
def staff_chat(body: ChatIn, request: Request, principal: Principal = Depends(current_principal),
               svc: ChatService = Depends(get_chat_service)):
    caller = Caller(principal.token, principal.role, "staff", getattr(request.state, "request_id", None))
    return svc.answer(_limit(body.message), caller)


@router.post("/shop", response_model=ChatOut, summary="Customer assistant (public, read-only)")
def shop_chat(body: ChatIn, request: Request, svc: ChatService = Depends(get_chat_service)):
    return svc.answer(_limit(body.message), _shop_caller(request))


@router.get("/status", summary="Language model state")
def status(_: Principal = Depends(current_principal), engine=Depends(get_engine)):
    return {"model": engine.model_name, "backend": get_settings().llm_backend, "state": engine.state, "error": engine.error}


@router.get("/shop/status", summary="Language model state (public)")
def shop_status(engine=Depends(get_engine)):
    return {"state": engine.state}
