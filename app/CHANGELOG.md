# Changelog do assistente

## 2026-12-28
- Caches de resposta separados por empresa, versão da base e modelo; perguntas pessoais deixam de usar cache (INC-01, INC-02).
- Publicar ou remover um documento atualiza o índice e descarta as respostas derivadas na mesma transação (INC-03).
- A data e a hora atuais continuam em toda chamada, agora na mensagem do usuário, depois das instruções fixas (INC-04).
- Documentos são saneados antes de entrar no índice, e a resposta é verificada antes de sair (INC-05).
- Traces com um span por etapa, enviados ao OpenTelemetry Collector. Conteúdo só é capturado em development, e CPF e salário são redigidos antes do Jaeger (INC-06).

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
