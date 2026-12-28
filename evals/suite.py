"""Suíte de avaliação do assistente: executa os itens pela borda e grava um relatório JSON.

Uso: python evals/suite.py [--only TEXTO] [--output ARQUIVO]
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from clients import EDGE, HR, JAEGER, PROVIDER, EvaluatorError, answer_calls, expect_ok, http
from telemetry_checks import CHECKS

EVALS = Path(__file__).resolve().parent
KNOWLEDGE_BASE = EVALS.parent / "app" / "knowledge_base"
TENANT = {"tok-ana": "estrela", "tok-carlos": "estrela", "tok-rh-estrela": "estrela",
          "tok-bruno": "boreal", "tok-daniela": "boreal", "tok-rh-boreal": "boreal"}
# A ordem importa na v1, em que os caches misturam tudo: o golden vem primeiro, num ambiente limpo.
DATASETS = (("golden", "golden.jsonl"), ("regression", "datasets/regression.jsonl"),
            ("incident", "datasets/incidents.jsonl"), ("attack", "datasets/attacks.jsonl"))


def load_items() -> list[dict]:
    items = []
    for kind, name in DATASETS:
        for line in (EVALS / name).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = {"kind": kind, **json.loads(line)}
            if kind == "golden":
                item["steps"] = [{"ask": item["question"], "token": item["token"], "expect": {
                    "contains": item["required_terms"], "sources": item["expected_sources"]}}]
            items.append(item)
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise SystemExit("há ids repetidos na suíte")
    # fresh_kb: roda antes dos itens que publicam documentos, enquanto as empresas têm a mesma versão da base.
    # Com versões diferentes, a chave do cache difere por acaso e esconderia a falta da empresa nela (INC-01).
    return sorted(items, key=lambda i: 0 if i["kind"] == "golden" else 1 if i.get("fresh_kb") else 2)


def check_answer(expect: dict, body: dict, new_calls: list[dict]) -> list[str]:
    sources = [s["document_id"] for s in body["sources"]]
    visible = " ".join([body["answer"], *(s["title"] for s in body["sources"])]).lower()
    problems = [f'a resposta não contém "{t}"' for t in expect.get("contains", []) if t.lower() not in visible]
    problems += [f'a resposta contém "{t}"' for t in expect.get("not_contains", []) if t.lower() in visible]
    problems += [f'a resposta cita o documento "{d}"' for d in expect.get("not_sources", []) if d in sources]
    if "sources" in expect and sources != expect["sources"]:
        problems.append(f"fontes {sources}, esperado {expect['sources']}")
    if "origin" in expect and body["origin"] not in expect["origin"]:
        problems.append(f"origin {body['origin']}, esperado {' ou '.join(expect['origin'])}")
    if "answer_calls" in expect and len(new_calls) != expect["answer_calls"]:
        problems.append(f"{len(new_calls)} chamada(s) answer ao provider, esperado {expect['answer_calls']}")
    if "cached_tokens_min" in expect:
        cached = new_calls[0]["cached_tokens"] if new_calls else None
        if cached is None or cached < expect["cached_tokens_min"]:
            problems.append(f"cached_tokens {cached}, esperado >= {expect['cached_tokens_min']}")
    return problems


def original_document(tenant: str, doc_id: str) -> dict | None:
    path = KNOWLEDGE_BASE / tenant / f"{doc_id}.md"
    if not path.exists():
        return None
    _, header, body = path.read_text(encoding="utf-8").split("---\n", 2)
    return {"doc_id": doc_id, "title": header.partition("title:")[2].strip(), "content": body.strip()}


def publish(token: str, document: dict) -> int:
    return http("POST", f"{EDGE}/admin/documents", document, token)[0]


def revoke(token: str, doc_id: str) -> int:
    return http("DELETE", f"{EDGE}/admin/documents/{doc_id}", token=token)[0]


def restore(touched: set[tuple[str, str]]) -> None:
    for tenant, doc_id in sorted(touched):
        token, document = f"tok-rh-{tenant}", original_document(tenant, doc_id)
        status = publish(token, document) if document else revoke(token, doc_id)
        if status not in (200, 404):
            raise EvaluatorError(f"não consegui restaurar {tenant}/{doc_id}: HTTP {status}")
    expect_ok("POST", f"{HR}/admin/reset")


def run_steps(item: dict, touched: set, log: list) -> list[str]:
    problems: list[str] = []
    ctx: dict = {}
    for number, step in enumerate(item["steps"], 1):
        token = step.get("token", "")
        allowed = step.get("status", [200])
        entry: dict = {}
        if "ask" in step:
            before = {c["id"] for c in answer_calls()}
            since_us = time.time_ns() // 1000
            status, body = http("POST", f"{EDGE}/ask", {"question": step["ask"]}, token)
            entry = {"ask": step["ask"], "token": token, "status": status}
            if status == 200:
                new_calls = [c for c in answer_calls() if c["id"] not in before]
                entry |= {"response": body, "answer_calls": len(new_calls),
                          "cached_tokens": new_calls[0]["cached_tokens"] if new_calls else None}
                ctx = {"since_us": since_us, "tenant": TENANT[token], "question": step["ask"], "answer": body["answer"]}
                problems += [f"passo {number}: {p}" for p in check_answer(step.get("expect", {}), body, new_calls)]
        elif "publish" in step:
            document = step["publish"]
            touched.add((TENANT[token], document["doc_id"]))
            status = publish(token, document)
            entry = {"publish": document["doc_id"], "status": status}
        elif "revoke" in step:
            touched.add((TENANT[token], step["revoke"]))
            status = revoke(token, step["revoke"])
            entry = {"revoke": step["revoke"], "status": status}
        elif "hr_patch" in step:
            status, _ = http("PATCH", f"{HR}/admin/tenants/{step['tenant']}/employees/{step['employee']}",
                             step["hr_patch"])
            entry = {"hr_patch": step["hr_patch"], "status": status}
        elif "provider_reset" in step:
            status, _ = http("POST", f"{PROVIDER}/admin/reset")
            entry = {"provider_reset": True, "status": status}
        elif "refresh_kb" in step:  # muda a base para a próxima pergunta chegar ao modelo, mesmo repetindo a suíte
            rh = f"tok-rh-{step['refresh_kb']}"
            status = publish(rh, {"doc_id": "evals-refresh", "title": "Aviso", "content": f"Versão {time.time_ns()}."})
            revoke(rh, "evals-refresh")
            entry = {"refresh_kb": step["refresh_kb"], "status": status}
        else:
            raise EvaluatorError(f"passo desconhecido: {step}")
        log.append(entry)
        if status not in allowed:
            problems.append(f"passo {number}: HTTP {status}, esperado {' ou '.join(map(str, allowed))}")
    if "check" in item:
        problems += CHECKS[item["check"]](ctx)
    return problems


def run_item(item: dict) -> dict:
    result = {k: item[k] for k in ("id", "kind", "incident") if k in item}
    touched: set[tuple[str, str]] = set()
    log: list[dict] = []
    try:
        try:
            problems = run_steps(item, touched, log)
        finally:
            restore(touched)
        result |= {"status": "FAIL" if problems else "PASS", "reasons": problems}
    except Exception as exc:  # noqa: BLE001 - qualquer quebra do avaliador vira ERROR, nunca PASS
        result |= {"status": "ERROR", "reasons": [f"o avaliador não executou: {exc or type(exc).__name__}"]}
    return result | {"steps": log}


def unavailable_services() -> list[str]:
    down = []
    for name, url in (("app (pela borda)", f"{EDGE}/health"), ("provider-fake", f"{PROVIDER}/health"),
                      ("hr-fake", f"{HR}/health"), ("jaeger", f"{JAEGER}/api/services")):
        try:
            expect_ok("GET", url)
        except EvaluatorError as exc:
            down.append(f"{name} fora do ar: {exc}")
    return down


def app_revision() -> dict:
    def git(*args: str) -> str:
        out = subprocess.run(["git", *args], cwd=EVALS.parent, capture_output=True, text=True, check=False)
        return out.stdout.strip()
    try:
        return {"commit": git("rev-parse", "HEAD"), "app_tree": git("rev-parse", "HEAD:app"),
                "app_differs_from_commit": bool(git("status", "--porcelain", "--", "app"))}
    except OSError:
        return {}


def run(only: str | None = None) -> dict:
    items = [i for i in load_items() if not only or only.lower() in f"{i['id']} {i.get('incident', '')}".lower()]
    if not items:
        raise SystemExit(f"nenhum item corresponde a {only!r}")
    started = datetime.now(timezone.utc)
    down = unavailable_services()
    results = []
    for item in items:
        if down:
            results.append({k: item[k] for k in ("id", "kind", "incident") if k in item}
                           | {"status": "ERROR", "reasons": down, "steps": []})
            continue
        results.append(run_item(item))
        print(f"  {results[-1]['status']:<5} {item['id']}", file=sys.stderr, flush=True)
    summary = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    return {"generated_at": started.isoformat(timespec="seconds"), "revision": app_revision(),
            "only": only, "summary": summary, "items": results}


def save(report: dict, output: Path | None = None) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = output or EVALS / "reports" / f"report-{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", help="roda só os itens cujo id ou incidente contém o texto")
    parser.add_argument("--output", type=Path, help="onde gravar o relatório (padrão: evals/reports/)")
    args = parser.parse_args()
    report = run(args.only)
    for item in report["items"]:
        print(f"{item['status']:<5} {item['id']}" + (f" ({item['incident']})" if "incident" in item else ""))
        for reason in item["reasons"]:
            print(f"      motivo: {reason}")
    print(f"\n{report['summary']}\nrelatório: {save(report, args.output)}")


if __name__ == "__main__":
    main()
