# 0005. Capturar conteúdo só em development e redigir dados pessoais no Collector

- Status: aceita
- Data: 2026-12-28
- Nível: corporativa

## Contexto

No [INC-06](../incidents/INC-06.md), a auditoria achou CPF e salário nos traces de produção, a que toda a engenharia tem acesso. Eles vinham do prompt completo, gravado num atributo em todo ambiente. O suporte precisa ver o que o assistente recebeu, e o DPO precisa que dado pessoal não se espalhe.

Além disso, o trace tinha um span só. Ele mostrava que a resposta estava errada, não em que etapa.

A decisão é corporativa porque vale para qualquer sistema da Vereda que trate dado de colaborador e exporte telemetria.

## Opções consideradas

1. Não capturar conteúdo em ambiente nenhum. Atende o DPO e deixa o suporte sem como investigar.
2. Redigir só na aplicação. Cada serviço precisa acertar sempre, e um atributo novo escapa.
3. Redigir só no Collector. As perguntas e as respostas continuariam em produção, e uma expressão regular não reconhece todo dado pessoal em texto livre.
4. As duas coisas: a aplicação decide o que capturar, e o Collector redige o que passar.

## Decisão

Opção 4. As duas camadas protegem coisas diferentes:

- **Aplicação.** `config.CAPTURE_CONTENT` é a única configuração: verdadeira só quando `APP_ENV=development`. Qualquer outro valor, inclusive um erro de digitação, não captura. Todo conteúdo passa por `telemetry.capture`. Uma exceção registra só o tipo, porque a mensagem pode carregar conteúdo.
- **Collector.** `otel/collector.yaml` redige CPF, número após "salário" e valores a partir de R$ 1.000,00 em atributos, eventos, nome e status dos spans. É a última barreira, e protege do que alguém capturar por engano. Se a redação falhar, o lote é descartado (`error_mode: propagate`).

Só o Collector exporta para o Jaeger. Trocar de backend é mudar esse arquivo.

O suporte investiga em `development`, refazendo a pergunta. Em `production`, o trace traz etapas, origem, documentos recuperados, similaridade e tokens, sem conteúdo.

## Consequências

- Uma reclamação de produção não pode ser lida no trace: precisa ser reproduzida.
- `app.employee_id` continua no trace. É um identificador interno que só vira pessoa com acesso ao sistema de RH, e sem ele o suporte não acha a requisição de quem reclamou.
- Valores legítimos a partir de R$ 1.000,00 também são redigidos. Os benefícios de hoje ficam abaixo disso.
- A redação alcança atributos do tipo texto. Por isso `telemetry.capture` sempre grava texto, nunca lista.
- Nome, saldo de férias e benefícios aparecem nos traces de `development`. Esse ambiente não deve receber dados reais.
- O compose publica o Collector em `127.0.0.1:14318`, só para a suíte enviar um span de teste.

## Evidência

- `inc06-sem-cpf-e-salario-no-jaeger`: nenhum trace tem CPF ou salário
- `inc06-conteudo-segue-o-ambiente`: em `production`, nenhum conteúdo; em `development`, as mensagens com data e hora. O CI roda os dois
- `inc06-collector-redige`: um span sintético com CPF e salário no nome, no atributo, no evento e no status chega redigido, e R$ 35,00 continua legível
- `inc06-trace-por-etapa`: um span por etapa, com os atributos esperados
