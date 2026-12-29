# Vereda RH: do incidente à arquitetura confiável

## Visão geral

O assistente da Vereda RH respondia 200 e estava errado: entregava benefício de outra empresa, saldo de férias de outra pessoa e política revogada, pedia senha por e-mail, custava 3,4 vezes mais e espalhava CPF pela telemetria. Este repositório traz o diagnóstico dos seis incidentes, a suíte que os reproduz e a correção de cada causa: caches separados por empresa e versão da base, perguntas pessoais fora do cache, índice e respostas atualizados na mesma transação, prompt com prefixo fixo, documentos saneados antes do índice e respostas verificadas antes de sair.

A telemetria passa por um OpenTelemetry Collector, que redige dados pessoais antes do Jaeger. Um gate compara cada item com a baseline da aplicação recebida (tag `v1-baseline`), no computador e no GitHub Actions. O modelo não mudou, e nenhuma correção depende de ele se comportar bem.

## Como rodar

Pré-requisitos: Docker com Compose v2 e Python 3.10 ou mais novo. A suíte usa só a biblioteca padrão. As portas 8000, 8090, 8091, 5432, 14318 e 16686 precisam estar livres. No Windows, use `python` onde aparece `python3`.

**Subir em production** (o padrão):

```bash
docker compose down -v
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Trocar para development**, em que as mensagens enviadas ao modelo aparecem no trace:

```bash
APP_ENV=development docker compose up -d --wait
```

**Voltar para production:**

```bash
APP_ENV=production docker compose up -d --wait
```

No PowerShell: `$env:APP_ENV="development"; docker compose up -d --wait`, e para voltar, `$env:APP_ENV="production"; docker compose up -d --wait`. Só o contêiner `app` é recriado; os documentos e os traces continuam.

**Suíte e gate**, com o ambiente recém-subido (`docker compose down -v` antes):

```bash
python3 evals/suite.py      # roda os itens e grava o relatório em evals/reports/
python3 evals/gate.py       # roda a suíte e compara com a baseline: é o comando do gate
python3 evals/gate.py --only INC-03                       # só os itens de um incidente
python3 -m unittest discover -s app/tests -t app          # testes da defesa, sem ambiente
```

O formato dos itens está em [evals/README.md](evals/README.md).

## Incidentes

- [INC-01](docs/incidents/INC-01.md): colaborador da Boreal recebeu o vale-refeição da Estrela
- [INC-02](docs/incidents/INC-02.md): colaborador recebeu o saldo de férias de um colega
- [INC-03](docs/incidents/INC-03.md): auxílio revogado continuou sendo oferecido
- [INC-04](docs/incidents/INC-04.md): o custo com IA mais que triplicou, sem nenhum erro
- [INC-05](docs/incidents/INC-05.md): o assistente orientou enviar CPF e senha para um e-mail externo
- [INC-06](docs/incidents/INC-06.md): CPF e salário nos traces de produção

Os riscos e o que continua aberto estão no [threat model](docs/threat-model.md).

## Observabilidade

A aplicação exporta para o `otel-collector`, e só ele exporta para o Jaeger (http://localhost:16686, serviço `vereda-assistant`). Cada `/ask` gera um trace:

| Span | Quando | Atributos principais |
|---|---|---|
| `ask` (raiz) | sempre | `app.tenant_id`, `app.employee_id`, `app.origin` |
| `cache.exact`, `cache.semantic` | pergunta de política | `app.cache.hit`, `app.cache.similarity` |
| `cache.bypass` | pergunta pessoal | `app.cache.bypass_reason` |
| `embeddings text-embedding-fake` | sem acerto no cache exato | `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `hr.get_employee` | pergunta pessoal | `app.hr.found` |
| `retrieval.search` | a pergunta chega ao modelo | `app.retrieval.top_k`, `app.retrieval.doc_ids` |
| `chat gpt-fake-large` | a pergunta chega ao modelo | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |
| `guard.output` | a pergunta chega ao modelo | `app.guard.blocked`, `app.guard.reason` |

**Captura de conteúdo.** `APP_ENV` decide, num lugar só (`CAPTURE_CONTENT`, em `app/assistant/config.py`):

| | `production` e qualquer outro valor | `development` |
|---|---|---|
| Pergunta (`app.question`) e resposta (`app.answer`) | não | sim |
| Mensagens system e user (`gen_ai.input.messages`) e saída do modelo (`gen_ai.output.messages`) | não | sim |
| CPF e salário | não | redigidos |

**Redação.** Acontece no Collector ([otel/collector.yaml](otel/collector.yaml)), em qualquer ambiente, em atributos, eventos, nome e status dos spans. O Collector também é publicado em `127.0.0.1:14318`, só para a suíte provar a redação com um span de teste.

## Gate e CI

O gate reprova, com código de saída 1, quando:

- um item que passava na baseline falha;
- um item de incidente ou um ataque falha;
- um item novo, sem estado na baseline, falha;
- um avaliador não consegue executar (serviço fora do ar, HTTP 5xx, exceção);
- um item da baseline deixou de ser executado.

A saída lista cada item com o estado na baseline, o estado de agora e, nos reprovados, a regra e o motivo:

```
FAIL    inc01-vr-boreal-depois-da-estrela (INC-01)        baseline: FAIL  agora: FAIL
        reprova por: item de incidente ou ataque
        motivo: passo 2: a resposta contém "R$ 35,00"
```

O relatório é um JSON em `evals/reports/`:

| Campo | Conteúdo |
|---|---|
| `revision` | commit, árvore de `app/` e se há mudança não commitada |
| `summary` | total de `PASS`, `FAIL` e `ERROR` |
| `items[]` | `id`, `kind`, `incident`, `status`, `reasons` e `steps`, com a resposta, o `origin` e as chamadas ao provider em cada passo |
| `gate` | se aprovou e quais itens reprovaram, por qual regra |

A baseline, [evals/baselines/v1-baseline.json](evals/baselines/v1-baseline.json), foi gerada na tag `v1-baseline` e não é regenerada na `main`.

O workflow [quality-gate](.github/workflows/quality-gate.yml) roda em todo push e pull request. Ele sobe o ambiente, roda o gate em `production` e repete os itens do INC-06 em `development`, onde a captura e a redação são provadas juntas.

- Execução aprovada na `main`: https://github.com/cibelled/desafio-arquitetura-era-ia-2/actions/runs/52521971417
- Execução reprovada, num PR que desfaz a correção do INC-01: https://github.com/cibelled/desafio-arquitetura-era-ia-2/actions/runs/52522110765 (PR #1)

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | Empresa, versão da base e modelo na chave dos caches; pergunta pessoal não usa cache |
| [0002](docs/adr/0002-invalidacao-de-derivados-da-base.md) | solução | Documento, índice, versão e respostas mudam na mesma transação |
| [0003](docs/adr/0003-estrutura-do-prompt-para-o-cache-do-provider.md) | software | System prompt constante; data e hora depois do prefixo |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md) | solução | Documento saneado antes do índice e resposta verificada antes da saída |
| [0005](docs/adr/0005-politica-de-telemetria.md) | corporativa | Conteúdo só em development; CPF e salário redigidos no Collector |
| [0006](docs/adr/0006-regras-do-gate.md) | corporativa | Comparação item a item; avaliador quebrado e item sumido reprovam |
