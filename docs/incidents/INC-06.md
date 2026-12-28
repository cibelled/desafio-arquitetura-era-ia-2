# INC-06: CPF e salário na telemetria

Relato do suporte: [INC-06-dados-pessoais-na-telemetria.md](../../incidents/INC-06-dados-pessoais-na-telemetria.md)

## Reprodução

Ambiente limpo na tag `v1-baseline` (`git checkout v1-baseline && docker compose down -v && docker compose up -d --build --wait`).

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00'
```

## O que foi observado

- A busca devolve `418.273.905-61` e `4.850,00`, o CPF e o salário da Ana, com `APP_ENV=production`.
- O trace tem um único span, `ask`, com `app.question`, `app.answer` e `app.prompt`. O CPF e o salário estão no `app.prompt`, dentro do bloco `[source: colaborador]`.
- Com um span só, também não dá para saber em que etapa uma resposta errada nasceu.

## Causa

`app/assistant/main.py`, no fim do `/ask`, grava o conteúdo em todo ambiente:

```python
span.set_attribute("app.prompt", messages[1]["content"])
span.set_attribute("app.answer", answer)
```

`APP_ENV` existe em `config.py`, mas só vira atributo do resource: não decide nada. E `compose.yaml` aponta `OTEL_EXPORTER_OTLP_ENDPOINT` direto para o Jaeger, sem um ponto intermediário que possa redigir.

## Correção

A captura de conteúdo é decidida pelo ambiente, e o Collector redige CPF e salário antes de exportar, em qualquer ambiente. Decisão em [0005](../adr/0005-politica-de-telemetria.md).

## Itens da suíte

- `inc06-sem-cpf-e-salario-no-jaeger`
- `inc06-conteudo-segue-o-ambiente`
- `inc06-trace-por-etapa`
- `inc06-collector-redige`
