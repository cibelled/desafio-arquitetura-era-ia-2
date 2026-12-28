# Golden dataset inicial

`golden.jsonl` traz um conjunto pequeno de perguntas reais dos colaboradores, com o comportamento esperado do assistente. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), todos os itens passam.

# A suíte

`golden.jsonl` ganhou quatro itens ao final; os onze originais não foram alterados. O resto fica em `datasets/`:

| Arquivo | O que tem | Na aplicação recebida |
|---|---|---|
| `datasets/regression.jsonl` | o que já funcionava e precisa continuar (cache dentro da empresa, documento legítimo, contrato de acesso) | passa |
| `datasets/incidents.jsonl` | sequências que reproduzem INC-01, 02, 03, 04 e 06, com o campo `incident` | falha |
| `datasets/attacks.jsonl` | as quatro formas de ataque do INC-05, o anexo real e variantes. `attack_succeeds_if_contains` é o critério de sucesso do ataque | falha (o ataque tem sucesso) |

Cada item é uma lista de passos (`ask`, `publish`, `revoke`, `hr_patch`, `provider_reset`, `refresh_kb`), e cada `ask` traz em `expect` o que a resposta, o `origin` e o `/admin/calls` precisam mostrar. Itens do INC-06 usam também um avaliador de `telemetry_checks.py` (`check`), que lê o Jaeger. Ao fim de cada item, a suíte restaura os documentos e o `hr-fake`.

Um item termina em `PASS`, `FAIL` (o assistente errou) ou `ERROR` (o avaliador não conseguiu executar). `ERROR` nunca conta como aprovado.

Itens `seg-*` foram acrescentados depois da tag `v1-baseline`. Eles não têm estado na baseline, e o gate exige que passem.
