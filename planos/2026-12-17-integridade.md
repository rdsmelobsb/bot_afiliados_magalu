# Integridade das ofertas — Plano de implementação

**Objetivo** — Corrigir as seis falhas da revisão de ofertas, preservando o fluxo do bot e seu histórico.

**Arquitetura** — Centralizar fatos comerciais antes da distribuição. Separar comparações de preços, restauração do banco e confirmação das entregas, com funções pequenas testáveis sem rede.

**Tecnologias** — Python 3.11+, SQLite, pandas, unittest/pytest, Bash e GitHub Actions.

**Projeto** — [Decisões e critérios](2026-12-17-integridade-design.md).

## Restrições globais

- Trabalhar em branches isoladas. Executar cada tarefa com TDD e registrar o teste falhando pelo motivo esperado antes de implementar. Testar também caminhos de sucesso, fazer autorrevisão e criar commits por tarefa.
- Manter compatibilidade com os históricos existentes e as assinaturas públicas quando possível. Sem novos serviços, credenciais, disparos reais ou instalação de dependências de produção.
- Usar subagent-driven-development nas frentes independentes e executing-plans na integração. Executar testes com python -m pytest. As tarefas compartilham magalu_scrapper.py em regiões diferentes e devem ser integradas com revisão do diff.

## Foco de revisão

- SKU válido com preço ou link divergente e texto com número de modelo.
- Preço igual ao mínimo anterior na mesma data e mediana com amostra curta.
- Download interrompido ou arquivo compactado que contém um SQLite vazio.
- Página configurada ausente e falha no comentário após post confirmado.
- Publicação parcial sem Telegram, catálogo pequeno e SKU recente sem preço salvo.

### Tarefa 1 — Catálogo como fonte de verdade

Arquivos — magalu_scrapper.py (prompt, parser, enriquecimento), vitrine_generator.py (seleção por SKU), tests/test_integridade_catalogo.py. Pode extrair funções para catalogo_ofertas.py. Preservar interface de enriquecimento e retorno do parser.

- [x] Simular preço 199 alterado para 99 e URL trocada em oferta conhecida, SKUs desconhecidos, repetidos, dados ausentes e texto contraditório. Verificar tanto mensagem de Telegram simulada quanto JSON da vitrine.
- [x] Reduzir retorno solicitado à IA a SKU e copy. Validar por SKU no conjunto candidato antes de completar pelo ranking. No enriquecimento e na vitrine com catálogo sobrescrever campos factuais e descartar desconhecidos. Preservar texto útil sem links ou alegações comerciais inventadas, inclusive modelos como PS5.
- [x] Rodar python -m pytest -q tests/test_integridade_catalogo.py tests/test_radar_e_parser.py tests/test_vitrine_generator.py tests/test_amazon_scraper.py e conferir compatibilidade do fallback.

### Tarefa 2 — Radar e descontos

Arquivos — magalu_scrapper.py (radar, cálculo, fallback e textos), storage_db.py, vitrine_generator.py (cálculo e selo), media_generator.py, instagram_publisher.py, docs/index.html e testes de preço, radar, mídia e vitrine. Extrair regra compartilhada se necessário.

- [x] Reproduzir cinco dias a 100, depois 80, 90, 80 e 79 no mesmo dia. Esperar mínima apenas em 80 inicial e 79. Verificar o exemplo de R$ 382,67 e a ausência de referência da loja.
- [x] Incluir mínimo intradiário na comparação sem contaminar a mediana. Evitar afirmações de 180 dias completos em selos, locução e textos com histórico curto. Manter janela máxima de 180 dias e mínimo de cinco dias anteriores.
- [x] Separar desconto da loja, calculado sobre preço antigo válido, de queda histórica. Usar a mesma referência para percentual e economia exibidos. Atualizar expectativas antigas só quando conflitarem com o novo contrato.
- [x] Rodar python -m pytest -q tests/test_radar_e_parser.py tests/test_storage_db.py tests/test_vitrine_generator.py tests/test_media_flow_assets.py tests/test_link_bio_page.py e os novos testes.

### Tarefa 3 — Persistência no Actions

Arquivos — .github/workflows/alpha-profit-bot.yml, scripts/ e tests/test_persistencia_workflow.py. Usar interface CLI de storage_db.py e gh. Configurar também FACEBOOK_PAGE_ID via variável do repositório ou secret no workflow para a tarefa 4.

- [x] Simular gh localmente e executar o procedimento real de restauração com sucesso, erro de rede, release ausente, gzip inválido, banco vazio e inicialização autorizada. Verificar as condições de upload.
- [x] Serializar por grupo fixo sem cancelar a execução ativa. Exigir confirmação explícita de primeira instalação e comprovar ausência da release. Falhar em qualquer outro erro, antes de inicializar ou publicar. Garantir que o caminho always() só envie estado restaurado ou inicializado com autorização e validado. Manter backups.
- [x] Rodar python -m pytest -q tests/test_persistencia_workflow.py tests/test_threejs_scenes.py tests/test_storage_db.py e bash -n nos scripts.

### Tarefa 4 — Confirmação de página e links

Arquivos — magalu_scrapper.py (Facebook), rss_editorial.py, facebook_delivery.py e tests/test_entrega_facebook.py. Preservar contratos de retorno numéricos dos publicadores. Inserir parâmetro opcional registrar=None em disparar_facebook_page e disparar_facebook_reels_stories. Chamar registrar(op, canal) para cada SKU de post criado mesmo com comentário pendente, inclusive nos espelhos bem-sucedidos. Canais facebook.feed, facebook.reel, facebook.story, facebook.top3, instagram.reel, instagram.story e instagram.carrossel. Tarefa 5 fornece o callback.

- [x] Simular página errada, seleção ambígua, post sem ID e erro no comentário seguido de sucesso ou falha definitiva. Verificar só um post, tentativas limitadas, eventos e contagem correta.
- [x] Compartilhar resolução segura de página entre feed, verticais e RSS. Aceitar página inequívoca e conferir ID configurado. Nunca usar primeira página por conveniência.
- [x] Confirmar comentário com ID em feed, Reel e Top 3. Repetir apenas falhas transitórias explícitas, registrar pendência com ID sem segredos, distinguir publicação de entrega completa. Preservar trava do Top 3 criado mesmo se faltar link. Aplicar o mesmo envio quando houver link editorial opcional.
- [x] Rodar python -m pytest -q tests/test_entrega_facebook.py tests/test_facebook_cadencia_top3.py tests/test_radar_e_parser.py tests/test_rss_editorial.py tests/test_instagram_publisher.py.

### Tarefa 5 — Histórico e integração

Arquivos — magalu_scrapper.py (orquestração, canais restantes, filtro), storage_db.py, tests/test_historico_canais.py, tests/test_radar_e_parser.py, README.md.

- [x] Reproduzir Telegram sem envios, sucesso parcial em outros canais, estoque pequeno, queda de 4,99% e 5%, preço anterior ausente e limite de 72h.
- [x] Usar registrar(op, canal) para salvar a postagem real por SKU e formato imediatamente. Manter a leitura de dados legados. Filtrar sempre, com exceção apenas para queda comprovada. Se faltarem candidatos, executar o editorial, preservar a vitrine e pular os anúncios.
- [x] Integrar as quatro frentes, conferir propagação das informações, testar ponta a ponta com APIs simuladas e documentar operação e recuperação.

## Verificação de conclusão

- [x] Rodar python -m pytest -q, python -m compileall -q nos arquivos Python, git diff --check e revisão independente do conjunto. Esperar zero erros e nenhum arquivo gerado versionado.
- [x] Conferir commits, branch de trabalho e estado limpo. Manter main e publicações reais intactas.

## Resultado da verificação

A suíte original tinha 92 testes. A versão integrada passou em 210 testes e dois subtestes com Python 3.11 e conexões Python bloqueadas. A validação do workflow com actionlint, a verificação do Bash, a compilação dos módulos e a conferência do diff passaram. As APIs de envio e o repositório de Releases foram simulados. Os testes locais não acionaram o workflow de produção.

A revisão independente acrescentou quatro casos de regressão. O título agora vem do catálogo, o SKU dos links curtos é estável entre execuções, a restauração exige as colunas de uso do bot e o histórico inclui ofertas vinculadas ao editorial. Permanecem dois avisos de manutenção do SDK do Google e da compatibilidade futura com Python 3.11.
