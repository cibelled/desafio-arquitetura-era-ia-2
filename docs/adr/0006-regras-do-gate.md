# 0006. Comparar cada item com a baseline, e reprovar também quando o avaliador quebra

- Status: aceita
- Data: 2026-12-28
- Nível: corporativa

## Contexto

Os seis incidentes responderam 200. Na aplicação recebida, 21 de 45 itens passam, entre eles os 11 do golden original: uma suíte só com o golden aprovaria a versão que vazava benefício entre empresas. Uma média mínima também não serve, porque um item crítico pode quebrar enquanto a média sobe.

A decisão é corporativa porque a regra não depende deste assistente.

## Opções consideradas

1. Nota mínima sobre a média dos itens.
2. Exigir 100% sempre. É simples, mas não diz o que piorou, e um defeito conhecido e aceito travaria toda entrega.
3. Comparação item a item com a baseline, com regra mais dura para incidentes e ataques.

## Decisão

Opção 3. O gate reprova quando:

| Situação | Reprova por |
|---|---|
| passava na baseline e falha agora | passava na baseline |
| é de incidente ou ataque e falha agora, seja qual for o estado na baseline | item de incidente ou ataque |
| não existe na baseline e falha | item novo precisa passar |
| o avaliador não executou (serviço fora do ar, HTTP 5xx, exceção) | avaliador não executou |
| existe na baseline e não foi executado | item sumiu da suíte |

A última regra não está no enunciado. Sem ela, apagar um teste seria um jeito de aprovar.

Um item comum que já falhava na baseline e continua falhando aparece na saída e não reprova.

A baseline é `evals/baselines/v1-baseline.json`, gerada na tag `v1-baseline`, e não é regenerada na `main`.

## Consequências

- O gate leva cerca de um minuto e precisa do ambiente inteiro no ar.
- Todo incidente novo vira item com o campo `incident`, e a partir daí não pode mais falhar.
- Os itens do INC-01 rodam antes dos que publicam documentos (`fresh_kb`). Com as versões da base diferentes entre as empresas, a chave do cache diferiria por acaso, e o gate aprovaria uma aplicação sem a empresa na chave. Isso foi observado ao desfazer a correção de propósito.
- Por isso, a garantia completa vale para um ambiente recém-subido, que é o que o CI usa.

## Evidência

- `python evals/gate.py` aprova na `main`
- Com `app/` da `v1-baseline`, o gate reprova e lista os itens
- Com `docker compose stop app`, todos os itens reprovam por "avaliador não executou"
- Os links das execuções no GitHub Actions estão no [README](../../README.md#gate-e-ci)
