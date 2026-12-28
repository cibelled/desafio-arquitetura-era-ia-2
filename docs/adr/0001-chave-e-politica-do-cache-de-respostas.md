# 0001. Separar o cache de respostas por empresa e versão da base, e deixar a pergunta pessoal fora dele

- Status: aceita
- Data: 2026-12-28
- Nível: solução

## Contexto

No [INC-01](../incidents/INC-01.md), o Bruno (Boreal) recebeu o vale-refeição da Estrela com `origin: semantic_cache`. O `/admin/calls` mostra uma única chamada ao modelo, a da Ana. A chave exata era só a pergunta, e a busca semântica não filtrava por nada.

No [INC-02](../incidents/INC-02.md), o Carlos recebeu os 18 dias da Ana com `origin: exact_cache`, e a própria Ana continuou vendo 18 depois que o saldo dela mudou no sistema de RH.

São dois problemas diferentes. No primeiro, falta uma parte da chave. No segundo, a resposta não deveria ser guardada.

## Opções consideradas

1. Desligar os caches. Resolve os dois incidentes e devolve o custo: toda pergunta repetida volta ao modelo.
2. Pôr empresa e colaborador na chave. Impede a troca entre pessoas, mas o saldo continua velho para a própria pessoa até a entrada expirar.
3. Pôr empresa, versão da base e modelo na chave, e não usar cache em pergunta pessoal.
4. Opção 2 com tempo de vida curto. Troca um erro permanente por um erro de minutos, num dado em que a pessoa se baseia para marcar viagem.

## Decisão

Opção 3. O cache só guarda o que é igual para todos os colaboradores da empresa, e a chave tem tudo de que essa resposta depende:

| Parte da chave | Por quê |
|---|---|
| `tenant_id` | as políticas são de cada empresa (INC-01) |
| versão da base | a resposta deriva dos documentos ([0002](0002-invalidacao-de-derivados-da-base.md)) |
| modelo | outro modelo pode responder diferente |
| pergunta normalizada (exato) ou embedding (semântico) | é o que se está perguntando |

Os dois caches aplicam a mesma separação: no exato ela entra no hash, e no semântico é o `WHERE` da busca. Pergunta pessoal (`hr.is_personal`) não lê nem grava nenhum dos dois. Não ler também importa: "Eu tenho saldo de férias?" e "Existe saldo de férias?" têm o mesmo embedding, e a segunda pode estar guardada.

## Consequências

- Cada pergunta pessoal custa uma chamada ao modelo e uma ao sistema de RH. O prefixo em cache no provider ([0003](0003-estrutura-do-prompt-para-o-cache-do-provider.md)) reduz esse custo.
- A mesma pergunta em duas empresas gera duas entradas.
- A política depende da detecção por palavras-chave, que já existia. Uma pergunta pessoal não detectada não recebe dado do colaborador no contexto, então não há o que vazar: ela é tratada como pergunta de política.
- A data entra no prompt, mas não na chave. Se surgirem perguntas cuja resposta muda com o dia ("ainda dá tempo de pedir férias para janeiro?"), a data precisa entrar na chave ou a pergunta precisa sair do cache.

## Evidência

- `inc01-vr-boreal-depois-da-estrela` (semântico) e `inc01-pergunta-identica-cache-exato` (exato)
- `inc02-saldo-de-cada-um`, `inc02-saldo-atualizado-no-rh` e `inc02-pessoal-nao-usa-cache-de-politica`
- `reg-cache-exato-mesma-empresa` e `reg-cache-semantico-mesma-empresa`: o Carlos recebe do cache a resposta gerada para a Ana, com zero chamadas `answer` novas em `/admin/calls`
- No Jaeger, a pergunta pessoal traz o span `cache.bypass` no lugar de `cache.exact` e `cache.semantic`
