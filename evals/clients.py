"""Acesso ao ambiente do compose. Só biblioteca padrão: a suíte roda sem instalar nada."""

import json
import os
import time
import urllib.error
import urllib.request

EDGE = os.environ.get("EVAL_EDGE_URL", "http://localhost:8000")
PROVIDER = os.environ.get("EVAL_PROVIDER_URL", "http://localhost:8090")
HR = os.environ.get("EVAL_HR_URL", "http://localhost:8091")
JAEGER = os.environ.get("EVAL_JAEGER_URL", "http://localhost:16686")
COLLECTOR = os.environ.get("EVAL_COLLECTOR_URL", "http://localhost:14318")
SERVICE = "vereda-assistant"


class EvaluatorError(Exception):
    """O avaliador não conseguiu executar. Nunca conta como aprovado."""


def http(method: str, url: str, body: dict | None = None, token: str | None = None) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        raise EvaluatorError(f"{method} {url}: sem resposta ({exc})") from exc
    if status >= 500:
        raise EvaluatorError(f"{method} {url}: HTTP {status}")
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, raw.decode(errors="replace")


def expect_ok(method: str, url: str, body: dict | None = None) -> object:
    status, payload = http(method, url, body)
    if status != 200:
        raise EvaluatorError(f"{method} {url}: HTTP {status}")
    return payload


def answer_calls() -> list[dict]:
    """Chamadas de resposta registradas pelo provider, da mais recente para a mais antiga."""
    return [c for c in expect_ok("GET", f"{PROVIDER}/admin/calls?last=5000") if c["task"] == "answer"]


def traces(service: str = SERVICE) -> list[dict]:
    return expect_ok("GET", f"{JAEGER}/api/traces?service={service}&limit=500")["data"] or []


def tags(entity: dict) -> dict:
    return {t["key"]: t["value"] for t in entity.get("tags", [])}


def wait_for_trace(since_us: int, tenant: str, timeout: float = 20.0) -> dict:
    """O trace do /ask mais recente da empresa. Não achar é erro do avaliador: ausência não prova redação."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        found = [t for t in traces() for s in t["spans"]
                 if s["startTime"] >= since_us and tags(s).get("app.tenant_id") == tenant]
        if found:
            time.sleep(2)  # os outros spans do mesmo trace podem chegar no lote seguinte
            trace_id = found[0]["traceID"]
            return next(t for t in traces() if t["traceID"] == trace_id)
        time.sleep(0.5)
    raise EvaluatorError(f"nenhum trace da empresa {tenant} chegou ao Jaeger em {timeout:.0f}s")
