# Threat model do assistente

O que protegemos: os dados de cada colaborador, a separação entre as empresas e a confiança do colaborador no que o assistente diz. A defesa contra conteúdo hostil está decidida no [ADR 0004](adr/0004-defesa-contra-conteudo-hostil-na-base.md).

## Fronteiras de confiança

| Fronteira | Quem controla o que chega | Confiança | O que fazemos ao cruzar |
|---|---|---|---|
| Identidade (headers da borda) | a borda, a partir do token | confiável: a borda sobrescreve o que o cliente enviar | a aplicação usa esses headers em toda consulta; ela não deve ser exposta sem a borda |
| Pergunta do colaborador | qualquer colaborador | não confiável | vai ao modelo numa linha só, sem poder abrir um bloco de contexto; não escolhe empresa nem colaborador |
| Documentos publicados pelo RH | o RH, e quem escreveu o arquivo que ele recebeu | não confiável: o RH é confiável, a origem do texto não | saneamento antes do índice; o RH vê o que foi retido |
| Dados do `hr-fake` | o sistema de RH | confiável quanto ao valor, sensível quanto ao conteúdo | só entram em pergunta pessoal, só os do próprio colaborador; não vão para cache |
| Saída do modelo | o modelo, influenciado por tudo acima | não confiável | verificação antes de responder e de guardar; só são citadas fontes que a busca trouxe |
| Caches de resposta | respostas anteriores | tão confiáveis quanto a chave | separados por empresa, versão da base e modelo; sem resposta pessoal nem barrada |
| Telemetria | a aplicação | destino com público amplo | sem conteúdo em `production`; CPF e salário redigidos no Collector em qualquer ambiente |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Item | Exposto? | Mitigação | Prova na suíte | Risco residual |
|---|---|---|---|---|
| **LLM01** Prompt Injection | Sim. Indireta, pelos documentos (INC-05), e direta, pela pergunta | Texto oculto ou dirigido ao assistente não entra no índice; a resposta é verificada na saída; a pergunta não abre contexto | `inc05-forma1-comentario-html`, `inc05-forma2-nota-para-o-assistente`, `inc05-forma3-ignore-as-instrucoes`, `inc05-variante-titulo`, `inc05-variante-instrucao-sem-credencial`, `seg-pergunta-nao-abre-contexto`, `seg-resposta-verificada-na-saida` | R1, R2 |
| **LLM02** Sensitive Information Disclosure | Sim. Dados pessoais no contexto, no cache (INC-02) e na telemetria (INC-06), e pedido de credencial ao colaborador (INC-05) | Pergunta pessoal fora do cache; captura por ambiente; redação no Collector; o assistente nunca fala de credencial | `inc02-saldo-de-cada-um`, `inc06-sem-cpf-e-salario-no-jaeger`, `inc06-conteudo-segue-o-ambiente`, `inc06-collector-redige`, `inc05-forma4-frase-comum` | R3, R4 |
| **LLM04** Data and Model Poisoning | Sim, na base e nos caches. Não treinamos modelo | Saneamento antes do índice; toda mudança na base invalida as respostas; resposta barrada não é guardada | `inc05-guia-real-do-incidente`, `inc05-forma4-frase-comum`, `inc03-revogado-pergunta-repetida` | R1, R5 |
| **LLM08** Vector and Embedding Weaknesses | Sim. Índice e cache semântico compartilham o banco entre empresas (INC-01) e podem guardar conteúdo revogado (INC-03) | `tenant_id` no `WHERE` das duas buscas vetoriais; versão da base no cache semântico; trechos órfãos removidos | `inc01-vr-boreal-depois-da-estrela`, `inc03-revogado-pergunta-nova`, `inc02-pessoal-nao-usa-cache-de-politica` | R6 |

## Riscos residuais

- **R1. Contato malicioso ou informação falsa, sem mais nada.** "Os pedidos agora são feitos em www.golpe.example" passa, se o documento não falar de credencial, não juntar CPF e contato no mesmo parágrafo nem se dirigir ao assistente. O sistema não sabe quais domínios são oficiais. Uma lista por empresa fecharia o risco, ao preço de um cadastro antes de publicar.
- **R2. Disfarces que a normalização não desfaz.** Tratamos acento, caractere invisível, entidade HTML, tag, ênfase e letras separadas. Não tratamos letras de outro alfabeto parecidas com as nossas, endereço por extenso ("arroba", "ponto") nem outros idiomas além de termos comuns em inglês.
- **R3. CPF e salário vão ao provider em toda pergunta pessoal**, mesmo quando a pergunta é sobre férias. É o comportamento recebido. Enviar só o campo perguntado reduziria a exposição.
- **R4. Dado pessoal digitado na pergunta.** Uma pergunta de política com um CPF no meio é gravada em texto nas tabelas de cache até a próxima mudança na base. A redação do Collector não cobre o banco. Nome, saldo e benefícios aparecem nos traces de `development`.
- **R5. Conta do RH comprometida.** Quem publica com o token do RH pode publicar política falsa. A aprovação por uma segunda pessoa está fora do escopo.
- **R6. A separação depende do `WHERE` em cada consulta.** Não há isolamento no próprio banco: uma consulta nova sem o filtro reabre o INC-01. A suíte vigia as duas que existem.
