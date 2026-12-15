import json

import httpx

from app.core.config import Settings
from app.llm.ollama import OllamaEngine


def engine(handler):
    s = Settings(jwt_secret="x", llm_backend="ollama", ollama_url="http://gpu-pc:11434", ollama_model="phi4-mini")
    return OllamaEngine(s, transport=httpx.MockTransport(handler))


def ok_handler(request):
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "phi4-mini:latest"}, {"name": "mistral:latest"}]})
    body = json.loads(request.content)
    assert body["options"]["temperature"] == 0 and body["stream"] is False
    return httpx.Response(200, json={"message": {"content": " Le mug coûte 4,50 €. "}, "done_reason": "stop"})


def test_ready_when_model_is_installed_and_generates():
    e = engine(ok_handler)
    assert not e.ready and e.generate("s", "u") is None     # not checked yet: template fallback
    e.check()
    assert e.ready and e.generate("s", "u") == "Le mug coûte 4,50 €."


def test_error_when_model_missing():
    e = engine(lambda r: httpx.Response(200, json={"models": [{"name": "mistral:latest"}]}))
    e.check()
    assert e.state == "error" and "ollama pull phi4-mini" in e.error


def test_unreachable_host_is_an_error_not_a_crash():
    def down(request):
        raise httpx.ConnectError("no route")
    e = engine(down)
    e.check()
    assert e.state == "error" and "unreachable" in e.error and e.generate("s", "u") is None


def test_truncated_answer_is_discarded():
    def cut(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "phi4-mini"}]})
        return httpx.Response(200, json={"message": {"content": "Le mug coûte"}, "done_reason": "length"})
    e = engine(cut)
    e.check()
    assert e.generate("s", "u") is None


def test_failed_call_marks_error_until_next_check():
    e = engine(ok_handler)
    e.check()
    e._http = httpx.Client(base_url="http://gpu-pc:11434", transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    assert e.generate("s", "u") is None and e.state == "error"
