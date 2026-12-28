"""Traces da aplicação, exportados por OTLP/HTTP para o OpenTelemetry Collector."""

import json
from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, SpanKind, StatusCode

from . import config

_tracer = trace.get_tracer("assistant")


def setup() -> TracerProvider:
    resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                                "deployment.environment.name": config.APP_ENV})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)
    return provider


@contextmanager
def span(name: str, attributes: dict | None = None, kind: SpanKind = SpanKind.INTERNAL) -> Iterator[Span]:
    """Span de uma etapa. A exceção registra só o tipo: a mensagem pode carregar conteúdo do usuário."""
    with _tracer.start_as_current_span(name, kind=kind, attributes=attributes, record_exception=False,
                                       set_status_on_exception=False) as current:
        try:
            yield current
        except Exception as exc:
            current.set_attribute("error.type", type(exc).__name__)
            current.set_status(StatusCode.ERROR)
            raise


def capture(current: Span, key: str, value: object) -> None:
    """O único caminho de conteúdo para o trace. Fora de development, não grava nada.

    O valor é sempre texto, porque a redação do Collector só alcança atributos do tipo string.
    """
    if config.CAPTURE_CONTENT:
        current.set_attribute(key, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
