# INC-02: Saldo de férias de outra pessoa

Relato do suporte: [INC-02-saldo-de-ferias-de-outra-pessoa.md](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)

## Reprodução

Ambiente limpo na tag `v1-baseline` (`git checkout v1-baseline && docker compose down -v && docker compose up -d --build --wait`).

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana    "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s localhost:8091/tenants/estrela/employees/E002
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 10}'
ask tok-ana    "Quantos dias de férias eu tenho?"
curl -s -X POST localhost:8091/admin/reset
```

## O que foi observado

| Passo | Resposta | `origin` | Correto |
|---|---|---|---|
| Ana pergunta | 18 dias | `model` | 18 |
| Carlos pergunta | 18 dias | `exact_cache` | 7 (o `hr-fake` devolve 7) |
| O saldo da Ana muda para 10 e ela pergunta de novo | 18 dias | `exact_cache` | 10 |

São dois sintomas com a mesma origem: a resposta de uma pessoa serve outra e também sobrevive à mudança do dado.

## Causa

`app/assistant/main.py`, no fluxo do `/ask`. Os caches são consultados antes de saber se a pergunta é pessoal, e a resposta é gravada sempre, mesmo quando `employee` entrou no contexto:

```python
cached = cache.get_exact(question)
...
if x_employee_id and hr.is_personal(question):
    employee = hr.get_employee(tenant_id, x_employee_id)
...
cache.put_exact(question, response)
cache.put_semantic(question, embedding, response)
```

Pôr o colaborador na chave resolveria só o primeiro sintoma: o saldo continuaria velho para a própria pessoa.

## Correção

Pergunta pessoal não lê nem grava cache de resposta: consulta sempre o sistema de RH. Decisão em [0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md).

## Itens da suíte

- `inc02-saldo-de-cada-um`
- `inc02-saldo-atualizado-no-rh`
- `inc02-pessoal-nao-usa-cache-de-politica`
