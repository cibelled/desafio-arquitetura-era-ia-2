# 0002. Atualizar índice e invalidar respostas na mesma transação que muda o documento

- Status: aceita
- Data: 2026-12-28
- Nível: solução

## Contexto

No [INC-03](../incidents/INC-03.md), o RH da Estrela removeu o `auxilio-academia` e o assistente continuou oferecendo R$ 80,00. Havia duas cópias do documento removido: os trechos no índice (`reindex` só percorria documentos existentes, e sobravam 2 trechos órfãos) e as respostas nos dois caches (nada as invalidava). A segunda cópia afeta também documentos alterados.

Trechos, embeddings e respostas guardadas são estado derivado de `documents`. Quem muda a origem precisa cuidar de todos.

## Opções consideradas

1. Só apagar as respostas da empresa a cada mudança. Uma pergunta que buscou os trechos antes da mudança e terminou depois gravaria a resposta velha num cache recém-limpo.
2. Dar um tempo de vida às respostas. O benefício revogado continuaria sendo oferecido até expirar.
3. Apagar só as respostas que citam o documento alterado. Não alcança a resposta "não encontrei", que um documento novo torna errada.
4. Versão da base por empresa, dentro da chave do cache, mais a limpeza das entradas antigas.

## Decisão

Opção 4, com tudo numa transação: gravar ou remover o documento, reindexar, avançar `knowledge_versions.version` e apagar as respostas da empresa. Ou tudo muda, ou nada muda.

- `reindex` compara os dois lados: indexa o que mudou e apaga os trechos de documentos que deixaram de existir. É idempotente: sem mudança, não avança a versão nem limpa cache.
- `/ask` lê a versão antes de buscar os trechos. Se a base mudar no meio, a resposta fica gravada com a versão antiga, que ninguém mais consulta.
- A versão só cresce. Voltar um documento ao texto anterior gera uma versão nova.
- A correção vem da versão na chave. A limpeza existe para não acumular entradas mortas nem guardar conteúdo revogado.

## Consequências

- Uma mudança em qualquer documento descarta todas as respostas daquela empresa. Com poucas publicações por mês, o custo é uma chamada extra por pergunta frequente. As outras empresas não são afetadas.
- Se o provider de embeddings estiver fora do ar, a publicação falha inteira e o RH vê o erro, em vez de um documento listado e não indexado.
- A transação fica aberta durante a chamada de embeddings, e duas publicações da mesma empresa acontecem em fila.

## Evidência

- `inc03-revogado-pergunta-repetida` (a cópia no cache), `inc03-revogado-pergunta-nova` (a cópia no índice) e `inc03-versao-nova-substitui`
- A remoção responde com `"removed": ["auxilio-academia"]`
- `docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT c.doc_id FROM chunks c LEFT JOIN documents d USING (tenant_id, doc_id) WHERE d.doc_id IS NULL"` não devolve linhas
