# INC-04: Custo com IA mais que triplicou, sem erro

Relato do suporte: [INC-04-custo-sem-erro.md](../../incidents/INC-04-custo-sem-erro.md)

## Reprodução

Ambiente limpo na tag `v1-baseline` (`git checkout v1-baseline && docker compose down -v && docker compose up -d --build --wait`).

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

As duas respostas estão certas e vêm com `origin: model`. O problema está no `/admin/calls`:

| Chamada `answer` | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| 1ª pergunta | 1.657 | 0 | 0,0044925 | 1.314 |
| 2ª pergunta | 1.643 | 0 | 0,0045175 | 1.368 |

O manual do system prompt é idêntico nas duas chamadas e tem mais de 1.024 tokens, mas nada foi lido do cache do provider. O custo de US$ 0,0045 por chamada bate com o do relato (US$ 5,43 / 1.210 chamadas). A data da subida, 12/08, é a da entrada do `app/CHANGELOG.md` que pôs a data e a hora "no início das instruções".

## Causa

`app/assistant/prompt.py`, função `system_prompt`:

```python
now = datetime.now(BRT).isoformat()
return f"Data e hora atual: {now}\n\n{MANUAL}"
```

Prompt caching é match de prefixo. Os microssegundos no começo tornam cada prompt único a partir dos primeiros caracteres, e todo o manual é cobrado a preço cheio.

## Correção

O system prompt volta a ser constante, e a data e a hora vão para a mensagem do usuário, depois do prefixo. Decisão em [0003](../adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md).

## Itens da suíte

- `inc04-prefixo-reaproveitado`

`inc06-conteudo-segue-o-ambiente`, em `development`, prova que o modelo continua recebendo a data e a hora.
