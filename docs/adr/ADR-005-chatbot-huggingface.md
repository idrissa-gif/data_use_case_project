# ADR-005 – Chatbot: Hugging Face model phrasing answers built from the platform APIs

- Status: accepted
- Scope: Volet 3 (services, gateway, frontend), reads data from Volets 1 and 4

## Context

Two audiences want to ask questions in plain language: **customers** (find a product, know whether it is
available, follow an order) and **staff** (stock of a reference, alerts, warehouse fill, revenue). The assistant
must use a **Hugging Face model** that runs on the project's laptops (4 GB of RAM shared with Kafka, Spark and the
databases), must not become a way around the RBAC matrix, and must not invent figures about stock or orders.

## Decision

- New `chatbot` microservice (FastAPI, same structure and observability as the others) behind Kong.
  - `POST /v1/chat` – staff, JWT required. The caller's **own token** is forwarded to catalog, orders and
    inventory, so each service applies the RBAC matrix to the person asking.
  - `POST /v1/chat/shop` – customers, public, 20 requests/min/IP at the gateway, 500 characters max. Read-only
    calls with a `service_account` token; no personal data and no stock quantities are returned.
- **The model never chooses what is called.** Intent and identifiers (product `P012`, order `ORD-…`, price
  limits) are extracted by rules; the model only turns the returned facts into a sentence. A 0.5B model is not
  reliable at tool calling, and this also means a message cannot trigger another tool (prompt injection can at
  worst change the wording of an answer that contains only data the caller may already read).
- Model: `Qwen/Qwen2.5-0.5B-Instruct` through `transformers` + CPU PyTorch, bfloat16 (~1 GB), greedy decoding,
  configurable with `CHAT_MODEL`. Downloaded once into the `hf_models` volume and loaded in a background thread,
  so the service and the gateway start without waiting for it.
- **Grounding guard**: an answer containing a number found neither in the facts nor in the question is
  rejected. Together with the 30 s generation limit and the model not being loaded yet, it falls back to the
  deterministic template answer (`source: "template"`). The UI shows which one was used.
- Order tracking for customers needs the order number **and** the customer number; an unknown order and an order
  belonging to someone else give the same answer, so the endpoint cannot be used to probe orders.

- **Where the model runs is a setting** (`CHAT_BACKEND`): `hf` loads it in the container (CPU, or GPU with
  `docker-compose.gpu.yml`); `ollama` calls an Ollama server, e.g. a teammate's GPU PC over Tailscale. Ollama can
  serve Hugging Face weights (`ollama pull hf.co/<repo>:<quant>`). The remote address is only in `.env`; Ollama has
  no authentication, so it is reached over a private network only. Same fallbacks and guards in both cases.

## Consequences

- Answers are limited to the supported intents (stock, product, search, categories, alerts, warehouses,
  projections, revenue, orders); anything else returns the help text instead of a made-up answer.
- A 0.5B model writes plain French but can phrase badly; the guard only checks numbers, not wording.
- First start downloads ~1 GB and needs internet; `CHAT_LLM_ENABLED=false` keeps the chat on templates.
- CPU generation takes a few seconds per answer, hence the 60 s gateway timeout and no retry on this route.

## Alternatives considered

- *Hosted LLM API*: rejected, the requirement is a Hugging Face model and customer questions should stay inside the platform.
- *LLM tool calling* (model picks the API): rejected for reliability on a small model and for the security argument above.
- *RAG over documents*: the questions are about live data (stock, orders), which an index would make stale.
- *Larger model (1.5B–7B)*: better wording, but does not fit next to the rest of the stack in 4 GB.
