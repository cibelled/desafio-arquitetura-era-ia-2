# INC-03: Política revogada continua sendo oferecida

Relato do suporte: [INC-03-politica-revogada.md](../../incidents/INC-03-politica-revogada.md)

## Reprodução

Ambiente limpo na tag `v1-baseline` (`git checkout v1-baseline && docker compose down -v && docker compose up -d --build --wait`).

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT c.doc_id, c.ordinal FROM chunks c LEFT JOIN documents d USING (tenant_id, doc_id) WHERE d.doc_id IS NULL"
```

## O que foi observado

- A remoção responde 200 com `"reindex": {"indexed": [], "unchanged": ["ferias", "home-office", "plano-saude", "vale-refeicao"]}`, e o documento some da lista. O retorno não menciona o que saiu.
- Pergunta repetida: R$ 80,00, `origin: exact_cache`. A cópia ficou no cache.
- Pergunta inédita: R$ 80,00, `origin: model`, citando `auxilio-academia`. O trecho ficou no índice.
- A consulta ao banco devolve dois trechos órfãos (`auxilio-academia`, ordinais 0 e 1).

São duas cópias independentes do documento revogado. Corrigir só uma deixa o incidente aberto.

## Causa

`app/assistant/knowledge.py`, função `reindex`. O laço percorre só os documentos que existem, então o que deixou de existir nunca é visitado:

```python
for doc_id, title, content, doc_hash in documents:
    if indexed.get(doc_id) == doc_hash:
        summary["unchanged"].append(doc_id)
        continue
```

`app/assistant/main.py`, em `publish_document` e `revoke_document`: nenhum dos dois toca em `answer_cache` ou `semantic_cache`. Por isso um documento alterado também continua com a resposta antiga para perguntas já feitas.

## Correção

A reindexação remove trechos órfãos e, na mesma transação, avança a versão da base, que faz parte da chave dos caches. Decisão em [0002](../adr/0002-invalidacao-de-derivados-da-base.md).

## Itens da suíte

- `inc03-revogado-pergunta-repetida`
- `inc03-revogado-pergunta-nova`
- `inc03-versao-nova-substitui`
