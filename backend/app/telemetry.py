"""OpenTelemetry spans and Prometheus metrics. Spans carry tool names and outcomes, never goals or arguments."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

tracer = trace.get_tracer("p05-typed-react-tool-runtime", "1.0.0")
runs_total = Counter("p05_runs", "Terminal run outcomes", ["planner", "status"])
tool_calls_total = Counter("p05_tool_calls", "Dispatched tool calls by outcome", ["tool", "outcome"])
rejections_total = Counter("p05_rejections", "Proposals rejected before execution", ["code"])
retries_total = Counter("p05_tool_retries", "Read-only tool retries", ["tool"])
run_latency = Histogram(
    "p05_run_duration_seconds",
    "End-to-end run latency including tool calls and retries",
    ["planner"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    existing = trace.get_tracer_provider()
    if isinstance(existing, TracerProvider):
        return existing
    provider = TracerProvider(resource=Resource.create({"service.name": "p05-tool-runtime"}))
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    return provider
