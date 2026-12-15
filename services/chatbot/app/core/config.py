"""Configuration read from the environment (.env is never committed, see .env.example)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "chatbot"
    jwt_secret: str
    jwt_issuer: str = "market-auth"
    jwt_ttl_seconds: int = 900

    # Downstream services (called directly on the internal network, like the orders service does).
    catalog_url: str = "http://catalog:8000"
    orders_url: str = "http://orders:8000"
    inventory_url: str = "http://inventory:8000"
    http_timeout_seconds: float = 4.0

    # Hugging Face model. Small instruct model so it runs on CPU next to the rest of the platform.
    llm_enabled: bool = True
    llm_backend: str = "hf"              # hf = transformers in this container | ollama = remote Ollama server
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "phi4-mini"      # any model installed there, incl. `ollama pull hf.co/<repo>:<quant>`
    llm_model: str = "Qwen/Qwen2.5-0.5B-Instruct"
    llm_device: str = "cpu"              # cpu | cuda (NVIDIA GPU, see docker-compose.gpu.yml)
    llm_dtype: str = "bfloat16"          # float32 on CPUs without bf16 support
    llm_max_new_tokens: int = 150
    llm_timeout_seconds: float = 30.0    # past this the answer falls back to the template
    llm_threads: int = 4                 # 0 = torch default; capped so it does not starve the other services
    max_message_chars: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings()
