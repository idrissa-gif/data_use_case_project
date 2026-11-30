"""Logs, request ids, Prometheus metrics and OpenTelemetry traces, identical in every service."""
import logging
import os
import uuid

from fastapi import FastAPI, Request
from prometheus_fastapi_instrumentator import Instrumentator

log = logging.getLogger(__name__)


def configure_logging(service: str) -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format=f"%(asctime)s %(levelname)s service={service} %(name)s %(message)s",
    )


def setup_observability(app: FastAPI, service: str) -> None:
    @app.middleware("http")
    async def request_id(request: Request, call_next):
        # Kong's correlation-id plugin sets X-Request-ID; generate one when called directly.
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response

    # http_requests_total / http_request_duration_seconds, scraped by Prometheus on /metrics.
    Instrumentator(excluded_handlers=["/metrics", "/health"]).instrument(app).expose(app, include_in_schema=False)

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": service}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True)))
        trace.set_tracer_provider(provider)
        FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")
        HTTPXClientInstrumentor().instrument()  # propagates the trace context to downstream services
    except Exception:  # tracing must never stop the service from starting
        log.warning("OpenTelemetry disabled", exc_info=True)
