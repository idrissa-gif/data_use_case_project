"""Remote model served by Ollama (e.g. on a teammate's GPU machine reached over Tailscale).

Same interface as LLMEngine, so the chat service does not care where the model runs. Ollama has no
authentication: only ever point OLLAMA_URL at a private network (LAN, Tailscale, SSH tunnel).
"""
import logging
import threading
import time

import httpx

from app.core.config import Settings

log = logging.getLogger(__name__)


class OllamaEngine:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.s = settings
        self.model_name = settings.ollama_model
        self.state = "loading" if settings.llm_enabled else "disabled"   # disabled | loading | ready | error
        self.error: str | None = None
        self._lock = threading.Lock()   # one generation at a time, a busy model falls back to the template
        self._http = httpx.Client(base_url=settings.ollama_url.rstrip("/"), transport=transport,
                                  timeout=httpx.Timeout(settings.llm_timeout_seconds, connect=3.0))

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def start(self) -> None:
        if self.s.llm_enabled:
            threading.Thread(target=self._watch, name="ollama-watch", daemon=True).start()

    def _watch(self) -> None:
        while True:             # the remote PC can be switched on or off at any time: keep checking
            self.check()
            time.sleep(15)

    def check(self) -> None:
        try:
            names = [m["name"] for m in self._http.get("/api/tags").json().get("models", [])]
            wanted = self.s.ollama_model
            if wanted in names or f"{wanted}:latest" in names:
                self.state, self.error = "ready", None
            else:
                self.state, self.error = "error", f"model '{wanted}' not installed on the Ollama host (ollama pull {wanted})"
        except Exception as exc:
            self.state, self.error = "error", f"Ollama unreachable at {self.s.ollama_url}: {type(exc).__name__}"

    def generate(self, system: str, user: str) -> str | None:
        if not self.ready or not self._lock.acquire(timeout=2):
            return None
        try:
            r = self._http.post("/api/chat", json={
                "model": self.s.ollama_model, "stream": False, "think": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"temperature": 0, "num_predict": self.s.llm_max_new_tokens},
                "keep_alive": "30m"})
            r.raise_for_status()
            if r.json().get("done_reason") == "length":
                log.warning("answer cut at num_predict, discarded")
                return None
            return (r.json().get("message", {}).get("content") or "").strip() or None
        except Exception as exc:
            self.state, self.error = "error", f"{type(exc).__name__}"   # the watcher flips it back when reachable
            log.warning("ollama call failed: %s", exc)
            return None
        finally:
            self._lock.release()
