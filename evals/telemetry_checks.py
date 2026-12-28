"""Avaliadores do INC-06: leem o que de fato chegou ao Jaeger."""

import json
import re
import time
import uuid

from clients import COLLECTOR, EvaluatorError, http, tags, traces, wait_for_trace

CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
SALARIES = ("4.850,00", "3.200,00", "7.400,00", "5.950,00")
DATETIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def leaks(text: str) -> list[str]:
    found = [f"{len(CPF.findall(text))} CPF"] if CPF.search(text) else []
    return found + [f"salário {s}" for s in SALARIES if s in text]


def no_personal_data(ctx: dict) -> list[str]:
    wait_for_trace(ctx["since_us"], ctx["tenant"])
    found = leaks(dump(traces()))
    return [f"o Jaeger guarda {', '.join(found)}"] if found else []


def content_by_environment(ctx: dict) -> list[str]:
    trace = wait_for_trace(ctx["since_us"], ctx["tenant"])
    environment = next(iter({tags(p).get("deployment.environment.name") for p in trace["processes"].values()}))
    text = dump(trace["spans"])
    if environment == "development":
        messages = next((tags(s)["gen_ai.input.messages"] for s in trace["spans"]
                         if "gen_ai.input.messages" in tags(s)), "")
        problems = [] if '"system"' in messages and '"user"' in messages else \
            ["em development o trace não traz as mensagens system e user"]
        if not DATETIME.search(messages):
            problems.append("as mensagens não trazem a data e a hora atuais")
        return problems + [f"development vaza {item}" for item in leaks(text)]
    pieces = {"a pergunta": ctx["question"], "a resposta": ctx["answer"], "a mensagem enviada ao modelo": "TASK: answer"}
    return [f"em {environment} o trace contém {name}" for name, piece in pieces.items() if piece in text]


def stage_spans(ctx: dict) -> list[str]:
    spans = wait_for_trace(ctx["since_us"], ctx["tenant"])["spans"]
    names = [s["operationName"] for s in spans]
    problems = [f"não há span da etapa {label}" for label, prefix in
                (("cache", "cache."), ("busca", "retrieval."), ("chamada ao modelo", "chat "))
                if not any(n.startswith(prefix) for n in names)]
    root = next((tags(s) for s in spans if not s.get("references")), {})
    problems += [f"o span raiz não traz {a}" for a in ("app.tenant_id", "app.origin") if a not in root]
    call = next((tags(s) for s in spans if s["operationName"].startswith("chat ")), None)
    if call is not None:
        problems += [f"o span da chamada não traz {a}" for a in
                     ("gen_ai.request.model", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
                      "gen_ai.usage.cache_read.input_tokens") if a not in call]
    return problems


def collector_redaction(_: dict) -> list[str]:
    """Prova a barreira do Collector sem depender da aplicação: em production ela não captura nada."""
    probe = f"evals-redaction-{uuid.uuid4().hex[:8]}"
    dirty = "CPF: 418.273.905-61\nSalário: R$ 4.850,00\nVale: R$ 35,00"
    now = time.time_ns()
    attribute = [{"key": "probe.text", "value": {"stringValue": dirty}}]
    span = {"traceId": uuid.uuid4().hex, "spanId": uuid.uuid4().hex[:16], "name": f"probe {dirty}", "kind": 1,
            "startTimeUnixNano": str(now), "endTimeUnixNano": str(now + 1000), "attributes": attribute,
            "events": [{"timeUnixNano": str(now), "name": "probe", "attributes": attribute}],
            "status": {"code": 2, "message": dirty}}
    resource = {"attributes": [{"key": "service.name", "value": {"stringValue": probe}}]}
    try:
        status, _ = http("POST", f"{COLLECTOR}/v1/traces",
                         {"resourceSpans": [{"resource": resource, "scopeSpans": [{"spans": [span]}]}]})
    except EvaluatorError as exc:
        return [f"não há Collector recebendo spans, então nada é redigido antes do Jaeger ({exc})"]
    if status != 200:
        return [f"o Collector recusou o span de teste: HTTP {status}"]
    deadline = time.time() + 20
    while time.time() < deadline:
        found = traces(probe)
        if found:
            text = dump(found)
            problems = [f"o Collector deixou passar {item}" for item in leaks(text)]
            return problems if "R$ 35,00" in text else problems + ["a redação apagou também o valor de benefício"]
        time.sleep(0.5)
    raise EvaluatorError("o span de teste enviado ao Collector não chegou ao Jaeger")


CHECKS = {f.__name__: f for f in (no_personal_data, content_by_environment, stage_spans, collector_redaction)}
