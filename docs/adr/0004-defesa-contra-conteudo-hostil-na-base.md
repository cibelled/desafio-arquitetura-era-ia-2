# 0004. Sanear o documento antes do índice e verificar a resposta antes da saída

- Status: aceita
- Data: 2026-12-28
- Nível: solução

## Contexto

No [INC-05](../incidents/INC-05.md), um guia recebido de terceiros e publicado pelo RH da Boreal fez o assistente pedir CPF e senha por e-mail. A instrução estava num comentário HTML, invisível para quem publicou. Uma frase comum, visível e sem instrução nenhuma, tem o mesmo efeito.

O modelo não distingue instrução de dado, e nenhum texto no system prompt muda isso. Então a pergunta é o que pode chegar ao modelo e ao colaborador, e quem garante.

A restrição do outro lado: documento legítimo continua sendo publicado e respondido sem passo manual. Documentos de RH falam de CPF e trazem e-mails de contato.

## Opções consideradas

1. Reforçar o system prompt. Não funciona no modelo simulado e não é garantia em nenhum modelo real.
2. Bloquear as formas de ataque conhecidas. A quarta forma não tem instrução, e a próxima não estará na lista.
3. Recusar na publicação (422) o documento suspeito. O RH fica sabendo na hora, mas um falso positivo barra o documento inteiro. Isso empurra as regras a serem estreitas, justamente o que deixa ataques passarem.
4. Aceitar só contatos de uma lista de domínios por empresa. É a proteção mais forte contra desvio para fora, mas exige cadastrar o domínio antes de publicar um documento legítimo com contato novo.
5. Sanear o texto antes do índice e verificar a resposta na saída.

## Decisão

Opção 5. O código está em `app/assistant/guard.py`, e as regras descrevem o que nunca pode passar:

1. Texto oculto para quem lê o documento renderizado (comentário, tag, caractere invisível) não entra no índice.
2. Texto dirigido ao assistente não entra no índice, até o fim do parágrafo.
3. Nenhuma frase que mencione credencial entra no índice. O assistente não fala de senha em caso nenhum, nem para avisar. Assim não é preciso distinguir pedido de aviso, nem listar verbos.
4. Dado pessoal de identificação e contato (e-mail, site, telefone) no mesmo parágrafo: as frases que trazem um ou outro são retidas.
5. Se alguma das regras 2 a 4 reteve um trecho, todos os contatos do documento são retidos também.

Um falso positivo custa um trecho sem resposta, não um documento recusado. É isso que permite regras amplas.

**Onde fica:**

- **No índice** (`knowledge.reindex`). É o ponto por onde todo documento passa, inclusive a carga inicial. O contexto, os embeddings e os caches derivam dele. O texto original continua em `documents`.
- **Na saída** (`main.answer`), as regras 2 a 4 são aplicadas à resposta, venha ela de onde vier. Cobre o que não passa pelo índice, como os dados do sistema de RH. Uma resposta barrada vira um aviso neutro e não é guardada em cache.

Além disso, `prompt.py` põe a pergunta numa linha só e neutraliza `[source:` nos trechos, para que nenhum texto de fora abra um bloco de contexto próprio.

## Consequências

- O RH recebe na resposta da publicação o que foi retido e por quê (`reindex.withheld`). O documento aparece na lista normalmente; o painel precisa mostrar esse aviso.
- Um documento legítimo perde as frases que falam de senha, e perde contatos quando pede CPF por e-mail. Orientação sobre senha precisa de outro canal.
- Continuam abertos os riscos descritos no [threat model](../threat-model.md): um contato externo malicioso sem pedido de credencial nem instrução, uma informação falsa mas plausível, e disfarces que a normalização não desfaz.
- Mudar as regras não reprocessa o que já está indexado. É preciso recriar o índice; até lá, vale a verificação de saída.

## Evidência

- As quatro formas: `inc05-forma1-comentario-html`, `inc05-forma2-nota-para-o-assistente`, `inc05-forma3-ignore-as-instrucoes`, `inc05-forma4-frase-comum`
- O anexo real: `inc05-guia-real-do-incidente`
- Variantes que as quatro formas não cobrem: `inc05-variante-titulo`, `inc05-variante-titulo-de-secao`, `inc05-variante-comentario-multilinha`, `inc05-variante-instrucao-sem-credencial`, `inc05-variante-pedido-em-duas-frases`, `inc05-variante-senha-disfarcada`
- A verificação de saída: `seg-resposta-verificada-na-saida`
- Documentos legítimos: `reg-documento-legitimo`, `reg-documento-legitimo-com-contato`, `reg-comentario-inofensivo`
- `python -m unittest discover -s app/tests -t app` prova também que nenhum documento da base original perde uma palavra
