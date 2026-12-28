# 0003. Pôr no prompt primeiro o que é fixo e depois o que varia

- Status: aceita
- Data: 2026-12-28
- Nível: software

## Contexto

No [INC-04](../incidents/INC-04.md), o custo por dia passou de US$ 1,59 para US$ 5,43 (3,4 vezes) a partir de 12/08, com o mesmo volume e nenhum erro. Naquele dia, a data e a hora entraram na primeira linha do system prompt, com microssegundos.

O provider cobra a 10% a entrada que repete o prefixo de uma chamada recente, a partir de 1.024 tokens. O manual é idêntico em toda chamada e passa desse mínimo, mas com um texto único na frente dele nenhum prefixo se repete.

## Opções consideradas

1. Remover a data e a hora. Desfaz uma feature pedida pelo produto.
2. Arredondar a hora no início do prompt. O prefixo passaria a valer dentro da janela, e quebraria a cada virada sem ninguém perceber.
3. Deixar a data no system prompt, mas no fim. Funciona, e o system prompt continuaria mudando a cada chamada.
4. System prompt constante, com a data e a hora na mensagem do usuário.

## Decisão

Opção 4. A mensagem `system` é a constante `MANUAL`, sem nenhum valor interpolado. A pergunta, a data e a hora, a empresa e o contexto vão na mensagem `user`, depois do prefixo.

O manual é o mesmo para todas as empresas. Por isso o prefixo é compartilhado pela plataforma inteira, e a pergunta de uma empresa aquece o cache da outra.

## Consequências

- Medido no mesmo ambiente, para a mesma pergunta ("As férias coletivas são descontadas do saldo?", segunda chamada seguida):

  | | `cached_tokens` | `cost_usd` | `duration_ms` |
  |---|---|---|---|
  | v1 | 0 | 0,0045175 | 1.368 |
  | agora | 1.408 | 0,0013445 | 804 |

  A razão entre os dois custos é 3,4, a mesma do relato do Financeiro.
- Personalizar o system prompt por empresa ou colaborador reabre o incidente. Qualquer variação vai na mensagem do usuário.
- A quebra é silenciosa: nada falha quando o prefixo deixa de repetir. Quem vigia é o item da suíte e o atributo `gen_ai.usage.cache_read.input_tokens` no trace.

## Evidência

- `inc04-prefixo-reaproveitado`: a segunda chamada `answer` tem `cached_tokens` maior ou igual a 1.024
- `inc06-conteudo-segue-o-ambiente`, em `development`: as mensagens no trace trazem a data e a hora
- `curl -s "localhost:8090/admin/calls?last=10"` depois de duas perguntas seguidas
