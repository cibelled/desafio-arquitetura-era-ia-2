"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item da baseline da v1.

Uso: python evals/gate.py [--only TEXTO]
Código de saída: 0 aprovado, 1 reprovado.
"""

import argparse
import json
import sys

import suite

BASELINE = suite.EVALS / "baselines" / "v1-baseline.json"
NEW = "NOVO"


def compare(baseline: dict, report: dict) -> list[dict]:
    """Uma linha por item, com o motivo da reprovação quando ela existe."""
    before = {i["id"]: i for i in baseline["items"]}
    rows = []
    for item in report["items"]:
        previous = before.pop(item["id"], None)
        state = previous["status"] if previous else NEW
        critical = "incident" in item or (previous is not None and "incident" in previous)
        rule = None
        if item["status"] not in ("PASS", "FAIL"):
            rule = "avaliador não executou"
        elif item["status"] == "FAIL":
            if state == "PASS":
                rule = "passava na baseline"
            elif critical:
                rule = "item de incidente ou ataque"
            elif state == NEW:
                rule = "item novo precisa passar"
        rows.append({**item, "baseline": state, "rule": rule})
    if not report["only"]:
        rows += [{**i, "baseline": i["status"], "status": "AUSENTE", "rule": "item sumiu da suíte",
                  "reasons": ["o item existe na baseline e não foi executado"]} for i in before.values()]
    return rows


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", help="compara só os itens cujo id ou incidente contém o texto")
    args = parser.parse_args()
    try:
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
        report = suite.run(args.only)
    except (OSError, ValueError, KeyError) as exc:
        print(f"gate: REPROVADO (não consegui avaliar: {type(exc).__name__}: {exc})")
        return 1

    rows = compare(baseline, report)
    failed = [r for r in rows if r["rule"]]
    width = max(len(r["id"]) for r in rows) + 10
    for row in sorted(rows, key=lambda r: bool(r["rule"])):
        name = row["id"] + (f" ({row['incident']})" if "incident" in row else "")
        print(f"{row['status']:<7} {name:<{width}} baseline: {row['baseline']:<5} agora: {row['status']}")
        if row["rule"]:
            print(f"        reprova por: {row['rule']}")
        for reason in row["reasons"]:
            print(f"        motivo: {reason}")

    report["gate"] = {"approved": not failed, "failed": [{"id": r["id"], "rule": r["rule"], "baseline": r["baseline"]}
                                                          for r in failed]}
    print(f"\nrelatório: {suite.save(report)}")
    if failed:
        rules = {rule: sum(r["rule"] == rule for r in failed) for rule in dict.fromkeys(r["rule"] for r in failed)}
        print("gate: REPROVADO (" + ", ".join(f"{n} por {rule}" for rule, n in rules.items()) + ")")
        return 1
    print(f"gate: APROVADO ({len(rows)} itens)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
