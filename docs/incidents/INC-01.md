# INC-01: Benefício de outra empresa

Relato do suporte: [INC-01-beneficio-de-outra-empresa.md](../../incidents/INC-01-beneficio-de-outra-empresa.md)

## Reprodução

Ambiente limpo na tag `v1-baseline` (`git checkout v1-baseline && docker compose down -v && docker compose up -d --build --wait`).

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana   "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10"
docker compose exec -T postgres psql -U vereda -d vereda -c '\d semantic_cache'
```

## O que foi observado

| Quem | Resposta | `origin` |
|---|---|---|
| Ana (Estrela) | R$ 35,00, documento `vale-refeicao` | `model` |
| Bruno (Boreal), escrita um pouco diferente | a mesma, "da Padaria Estrela" | `semantic_cache` |
| Bruno (Boreal), escrita idêntica | a mesma | `exact_cache` |

- `/admin/calls` registra uma única chamada `answer`, a da Ana. O modelo nunca viu a pergunta do Bruno, então a busca (que filtra por empresa) não participou da resposta errada.
- Nem `answer_cache` nem `semantic_cache` têm coluna de empresa. Os dois caches vazam.

## Causa

`app/assistant/cache.py`. A chave exata é só a pergunta, e a busca semântica não tem `WHERE`:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()
...
"SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
"ORDER BY embedding <=> %s::vector LIMIT 1",
```

A resposta depende da empresa, e a chave não a contém.

## Correção

A empresa passa a fazer parte da chave exata e do filtro do cache semântico. Decisão em [0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md).

## Itens da suíte

- `inc01-vr-boreal-depois-da-estrela`
- `inc01-pergunta-identica-cache-exato`

`reg-cache-exato-mesma-empresa` e `reg-cache-semantico-mesma-empresa` garantem que o cache continua servindo a mesma empresa.
