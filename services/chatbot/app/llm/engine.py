"""Hugging Face causal LM (default: Qwen2.5-0.5B-Instruct) running on CPU with transformers.

The model loads in a background thread so the service answers /health immediately; until it is ready
(first start downloads it into the /models volume) the chat falls back to template answers.
"""
import logging
import threading

from app.core.config import Settings

log = logging.getLogger(__name__)


class LLMEngine:
    def __init__(self, settings: Settings):
        self.s = settings
        self.model_name = settings.llm_model
        self.state = "loading" if settings.llm_enabled else "disabled"   # disabled | loading | ready | error
        self.error: str | None = None
        self._lock = threading.Lock()   # one generation at a time: a CPU model does not parallelise
        self._tok = self._model = None

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def start(self) -> None:
        if self.s.llm_enabled:
            threading.Thread(target=self._load, name="llm-loader", daemon=True).start()

    def _load(self) -> None:
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            if self.s.llm_threads:
                torch.set_num_threads(self.s.llm_threads)
            log.info("loading %s (%s on %s)", self.s.llm_model, self.s.llm_dtype, self.s.llm_device)
            self._tok = AutoTokenizer.from_pretrained(self.s.llm_model)
            self._model = AutoModelForCausalLM.from_pretrained(
                self.s.llm_model, torch_dtype=getattr(torch, self.s.llm_dtype), low_cpu_mem_usage=True).eval().to(self.s.llm_device)
            self.state = "ready"
            log.info("model ready")
        except Exception as exc:  # no network, not enough memory...: the chat keeps working with templates
            self.state, self.error = "error", f"{type(exc).__name__}: {exc}"
            log.exception("model failed to load")

    def generate(self, system: str, user: str) -> str | None:
        """Greedy decoding (deterministic, grounded). Returns None when the model is unusable in time.

        A hard deadline (the caller stops waiting) backs up `max_time`, which only applies between tokens: on a
        busy machine the prompt pass alone can be slow. A busy model is never queued behind: the caller falls
        back to the template at once, which keeps the request under the gateway timeout."""
        if not self.ready or not self._lock.acquire(timeout=2):
            return None
        stop = threading.Event()
        result: dict = {}

        def work():
            try:
                result["text"] = self._generate(system, user, stop)
            except Exception:
                log.exception("generation failed")
            finally:
                self._lock.release()   # released only when the thread really ends

        thread = threading.Thread(target=work, name="llm-generate", daemon=True)
        thread.start()
        thread.join(self.s.llm_timeout_seconds)
        if thread.is_alive():
            stop.set()                 # the thread stops at the next token
            log.warning("generation exceeded %.0fs, using the template answer", self.s.llm_timeout_seconds)
            return None
        return result.get("text")

    def _generate(self, system: str, user: str, stop: threading.Event) -> str | None:
        import torch
        from transformers import StoppingCriteria, StoppingCriteriaList

        class Stop(StoppingCriteria):
            def __call__(self, input_ids, scores, **kw):
                return stop.is_set()

        prompt = self._tok.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tokenize=False, add_generation_prompt=True)
        inputs = self._tok(prompt, return_tensors="pt").to(self.s.llm_device)
        with torch.inference_mode():
            out = self._model.generate(
                **inputs, max_new_tokens=self.s.llm_max_new_tokens, do_sample=False, repetition_penalty=1.05,
                stopping_criteria=StoppingCriteriaList([Stop()]), pad_token_id=self._tok.eos_token_id)
        if stop.is_set():
            return None                # cut short by the deadline: never return half a sentence
        text = self._tok.decode(out[0][inputs["input_ids"].shape[1]:].cpu(), skip_special_tokens=True).strip()
        return text or None
