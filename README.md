# 🚀 Alpha-Profit: Bot Multi-Canal de Afiliados & Conteúdo Tech/Gamer com IA

> **Sistema autônomo de inteligência de e-commerce, radar histórico de preços (180 dias) e motor editorial RSS.**  
> Coleta ofertas do Mercado Livre, da Magalu e da Amazon Brasil. Compara os preços com até 180 dias de observações em SQLite, estima comissões e usa o Gemini para selecionar produtos e sugerir textos. Distribui as ofertas no Facebook, Instagram e Telegram, com resumo por e-mail, vitrine e painel de acompanhamento.

---

## 📌 Visão Geral e Arquitetura

O **Alpha-Profit** roda no GitHub Actions por meio do `workflow_dispatch` acionado pelo cron-job.org às **10h, 15h e 20h BRT**. Cada rodada seleciona até 20 ofertas elegíveis. A configuração atual limita o feed do Facebook a uma oferta e o Telegram a dez. O Top 3 noturno e o editorial têm controles próprios.

> **Plano 90 Dias & Escopo:** Veja o roadmap completo em [ESTRATEGIA_90_DIAS.md](ESTRATEGIA_90_DIAS.md) — foco exclusivo em **Facebook (`Gamestore`) + Instagram (`Gamestore`) + Telegram (`@promosgeektech`)**, com expansão para **Amazon Brasil** no Mês 2. **WhatsApp** está fora de escopo nos Meses 1–6 (Mês 7+), e **X / Threads** permanecem desligados (`X_ENABLED=false`, `THREADS_ENABLED=false`).

```mermaid
flowchart TD
    subgraph Coleta ["1. Mineração Multi-Plataforma + RSS"]
        M1["Magazine Luiza<br/>(5 vitrines, até 17 páginas cada por rodada)"]
        M2["Mercado Livre<br/>(Vitrine Social + 17 subnichos, 7 sorteados)"]
        RSS["Feeds RSS PT-BR (15h BRT)<br/>(Adrenaline, Tecnoblog, Canaltech, Voxel)"]
    end

    subgraph Persistencia ["2. SQLite 180d + GitHub Releases (storage_db.py)"]
        DB1["alpha_profit.db (journal_mode=DELETE)<br/>historico_precos • historico_postados • pautas_rss"]
        REL["Repo Privado Releases (db-latest)<br/>+ Snapshot Semanal Domingo + Artifact 30d"]
        RADAR["Mediana 180d + Warm-up >= 5 dias<br/>Trava de 72h salvo queda de pelo menos 5%"]
    end

    subgraph IA ["3. Curadoria & Copy Humanizada (Google Gemini)"]
        IA_OF["Até 20 ofertas multiloja<br/>Re-hidratação por SKU + Fallback Determinístico"]
        IA_ED["Pauta Editorial por noticia_id + Retry<br/>Copy anti-IA + Ponte condicional de oferta"]
    end

    subgraph Midia ["4. Fábrica Visual & Vídeo (media_generator.py — Custo R$ 0)"]
        CARD45["Card Editorial 4:5 (1080x1350)<br/>Feed Gamestore + Telegram (sem narração)"]
        STORY916["Story Editorial 9:16 (1080x1920)<br/>story_editorial.jpg (sem narração)"]
        REEL["Reels 9:16 HyperFrames + Thalita (edge-tts)<br/>Safe Zone Reels + Fallback Pillow/ffmpeg"]
    end

    subgraph Distribuicao ["5. Distribuição Exclusiva (Facebook Gamestore + Telegram)"]
        FB["📘 Facebook Gamestore (Grátis)<br/>Ofertas: 1 no Feed + 1 Reel + 2 Stories<br/>Editorial 15h: Card 4:5 + Story 9:16 + Reel 9:16<br/>(Link de afiliado apenas no 1º comentário)"]
        TG["📢 Telegram (@promosgeektech) (Grátis)<br/>Até 5 ofertas + Giro Gamestore 4:5 (Botão Inline)"]
        EMAIL["📧 E-mail Diário<br/>Resumo HTML + Planilha CSV"]
    end

    subgraph Tracking ["6. Observabilidade"]
        DASH["📊 Dashboard HTML Offline (dashboard_generator.py)<br/>Membros TG + Execuções + Lançamentos (localStorage)"]
    end

    M1 --> DB1
    M2 --> DB1
    RSS --> DB1
    DB1 <--> REL
    DB1 --> RADAR
    RADAR --> IA_OF
    DB1 --> IA_ED
    IA_OF --> Midia
    IA_ED --> CARD45
    IA_ED --> STORY916
    IA_ED --> REEL
    CARD45 --> FB
    CARD45 --> TG
    STORY916 --> FB
    REEL --> FB
    IA_OF --> TG
    IA_OF --> FB
    IA_OF --> EMAIL
    Distribuicao --> Tracking
```

---

## 🎯 Principais Funcionalidades

### 1. Mineração Multi-Plataforma + Radar de Preços 180d (`magalu_scrapper.py` & `storage_db.py`)
- **Mercado Livre:** Vitrine Social Oficial (`rafaelmelo825`) + pool rotativo de **17 subnichos** (Games, SSD NVMe, Mouse/Teclado/Monitor Gamer, Smartphones, Smartwatch, TWS, Alexa, Casa Inteligente), alternando página 1 e página 2 (`_Desde_49`).
- **Magazine Luiza (Parceiro Magalu):** Pool rotativo de 5 categorias (Informática, Games, Casa Inteligente, Celulares, Áudio) com diagnóstico explícito de bloqueios HTTP/WAF.
- **Rastreamento Automático:** Toda URL do Mercado Livre recebe `matt_tool=61727000` e `matt_word=rafaelmelo825`.
- **SQLite 180 dias (`alpha_profit.db`):**
  - Persiste `historico_precos`, `historico_postados`, `pautas_rss` e `metadados_sync` com `PRAGMA journal_mode=DELETE;` (zero arquivos `-wal`/`-shm`), restaurado e publicado via **GitHub Releases** em repositório privado (`db-latest`), com **snapshot semanal idempotente aos domingos** (`backup-YYYY-Www`) e **Artifact de 30 dias**.
  - Validação pré-upload (`PRAGMA integrity_check == 'ok'`) e guarda contra queda abrupta após expurgo de `> 730` dias.
  - Preços ficam guardados por **2 anos** (`--dias 730`); mediana e mínima continuam calculadas sobre os últimos **180 dias**.
- **Mínima observada** exige cinco dias anteriores de coleta e preço estritamente inferior a todas as mínimas da janela, inclusive a de hoje. Se o preço cai de R$ 100 para R$ 80 e depois sobe para R$ 90, só R$ 80 recebe o selo.
- **Desconto da loja** usa o preço anterior informado pela loja. A queda histórica usa a mediana das mínimas diárias dos dias anteriores. De R$ 382,67 para R$ 357,74, o desconto é de 6,51% e a economia é de R$ 24,93, independentemente da mediana.
- **Repetição** fica bloqueada por 72 horas entre rodadas, inclusive em catálogos pequenos. Uma nova queda de pelo menos 5% sobre o último preço publicado libera o item. Na ausência do preço anterior, a trava continua. Cada postagem registra produto, horário, canal, formato e preço. O histórico inclui links associados a pautas editoriais.
- **Seleção pelo Gemini** usa apenas SKUs elegíveis. Título, preço, desconto, link, imagem e comissão vêm do catálogo. O bot filtra o texto sugerido e completa vagas pelo ranking local. Sem produtos elegíveis, preserva a vitrine anterior.

### 2. Motor Editorial RSS Tech/Gamer (`rss_editorial.py`)
- **Execução diária desacoplada:** roda **1x/dia na janela das 15h BRT** (`14:00–16:59` em `America/Sao_Paulo`), ou sob demanda via `--run-editorial` / `--editorial-only`, de forma independente mesmo se houver bloqueio nos scrapers de loja.
- **Coleta & Deduplicação (7 dias):** lê feeds PT-BR (**Adrenaline, Tecnoblog, Canaltech, Voxel**), filtra notícias das últimas 24h, balanceia 30 candidatos por *round-robin*, extrai foto do RSS (com fallback `og:image`) e deduplica URL + similaridade temática no SQLite (`pautas_rss`).
- **Curadoria Humanizada + Parser Blindado:** usa `noticia_id` numérico curto (`1..30`), regras anti-IA (proibindo clichês e jargões vazios), ponte condicional para oferta do dia, log diagnóstico (`finish_reason` + snippet em rejeições), 1 retry automático e fallbacks por campo.
- **Três formatos automáticos por pauta (`EDITORIAL_ENABLED=true`):**
  1. **Card Feed 4:5 (`1080×1350`, sem narração):** publicado no **Feed `Gamestore`** (`/{page_id}/photos`, com link no 1º comentário só se houver match real) e no **Telegram (`@promosgeektech`)** (`EDITORIAL_TELEGRAM_ENABLED=true`).
  2. **Story 9:16 (`1080×1920`, sem narração):** salvo em `media_output/story_editorial.jpg` com safe zones de Stories e publicado via `photo_stories` (`EDITORIAL_STORY_ENABLED=true`).
  3. **Reel 9:16 animado (`1080×1920`):** narrado pela **Thalita (`edge-tts`)** via **HyperFrames** (com fallback Pillow + `ffmpeg`) respeitando Safe Zone do Facebook Reels (`224px` topo, `164px` direita, `540px` base) (`EDITORIAL_REEL_ENABLED=true`).

### 3. Fábrica de Mídia 9:16 & 4:5 (`media_generator.py` + Google Flow — Custo R\$ 0)
- **Fluxo Híbrido (Google Flow + HyperFrames/FFmpeg):**
  - **Ativos base opcionais (`assets/`):** B-Rolls verticais `9:16` gerados no **Google Flow** em `assets/backgrounds/*.mp4` (recebem loop contínuo, crop `1080×1920 @ 30fps` e scrim escuro 60% atrás do card da oferta — `REEL_BROLL_ENABLED=true`) e vinheta Outro de 2s em `assets/outros/outro_gamestore.mp4` (`REEL_OUTRO_ENABLED=true`, normalizada para `1080×1920`, AAC `44100Hz` estéreo com injeção automática de `anullsrc` quando muda e CTA `SIGA @PROMOSGEEKTECH • LINK NA BIO` na Safe Zone). Veja os prompts prontos em [assets/PROMPTS_GOOGLE_FLOW.md](assets/PROMPTS_GOOGLE_FLOW.md).
  - **Degradação segura:** se as pastas `assets/backgrounds/` e `assets/outros/` estiverem vazias, o pipeline segue 100% funcional usando apenas o fundo *Obsidian Tech* padrão.
- **Motion Graphics com HeyGen HyperFrames:** vídeos determinísticos **1080×1920 @ 30fps** em HTML/GSAP para ofertas e pautas editoriais, com fallback automático em **Pillow + `ffmpeg`**.
- **Locução Neural PT-BR (`edge-tts`):** voz **`pt-BR-ThalitaMultilingualNeural`** com duração ajustada dinamicamente via `ffprobe` (`duração + 0,8s`).
- **Filtro de Nicho `Gamestore` (`_bonus_nicho_gamestore`):** prioriza Games, Hardware Gamer e Áudio nos Reels, Stories, Feed da `Gamestore` e Telegram.

### 4. Distribuição Atual por Canal

| Canal | Ofertas (3x/dia) | Editorial RSS (1x/dia — 15h BRT) | Estratégia & Custo |
| :--- | :---: | :---: | :--- |
| **Facebook `Gamestore` (Feed)** | **1 oferta** + Top 3 noturno | **1 Card 4:5** (sem narração) | Foto limpa **sem URL** + link automático no **1º comentário** — **100% Grátis** |
| **Facebook `Gamestore` (Stories)** | **2 Cards 9:16** (Nicho Gamer) | **1 Story 9:16** (sem narração) | Cards HD `1080×1920` via `photo_stories` — **100% Grátis** |
| **Facebook `Gamestore` (Reels)** | **1 MP4 9:16** (Nicho Gamer) | **1 Reel MP4 9:16** (Safe Zone) | **HyperFrames + Thalita** + link no **1º comentário** — **100% Grátis** |
| **Telegram** (`@promosgeektech`) | **Top 5** (queda real >= 5% vs. mediana) | **1 Card 4:5** (`GIRO GAMESTORE`) | Foto JPEG + Copy + Botão Inline — **100% Grátis** |
| **E-mail (Gmail)** | **20 + CSV** | — | Resumo HTML + planilha CSV — **100% Grátis** |
| **Instagram `@gamestore.afiliado`** | **1 Reel + 2 Stories 9:16** (`IG_ENABLED=true`) | **Card 4:5 + Story 9:16 + Reel** | Resumable Upload binário (Reels) + Reuso CDN Meta (Stories/Feed) + polling `FINISHED` — **100% Grátis** |
| **X (Twitter) / Threads** | **Desativado** | **Desativado** | `X_ENABLED=false` e `THREADS_ENABLED=false` (contas pessoais) |

### 5. Dashboard HTML Offline (`dashboard_generator.py`)
- Gerado em stdlib pura (`urllib.request`) e anexado nos **Artifacts** por 14 dias junto com `media_output/`, acompanhando evolução de membros no Telegram, execuções por canal e lançamentos manuais de vendas/comissões no `localStorage`.

---

## 📁 Estrutura de Arquivos

```text
├── .github/
│   └── workflows/
│       └── alpha-profit-bot.yml       # Pipeline Actions (Releases SQLite + Execução + Artifacts)
├── tests/
│   ├── test_storage_db.py             # Testes da camada SQLite 180d, migração, AMZ_ e integridade
│   ├── test_radar_e_parser.py         # Testes do Radar 180d (mediana/warm-up) e parser Gemini
│   ├── test_rss_editorial.py          # Testes do motor RSS (noticia_id, retry, Card 4:5, Story 9:16, Reel)
│   ├── test_amazon_scraper.py         # Testes do coletor Amazon BR (tag, imagem HD, circuit breaker, cotas)
│   ├── test_instagram_publisher.py    # Testes da Graph API IG (Resumable Upload, CDN Meta, polling FINISHED)
│   ├── test_ml_resiliencia.py         # Testes de paginação social e Circuit Breaker do Mercado Livre
│   ├── test_media_flow_assets.py      # Testes de B-Rolls, Outro 2s e flags de mídia
│   └── test_link_bio_page.py          # Testes da página Link na Bio (docs/index.html)
├── .gitignore                         # Ignora *.db, *.db.gz, caches e media_output/
├── assets/
│   ├── backgrounds/                   # B-Rolls 9:16 (Google Flow) opcionais para fundo de Reels
│   ├── outros/                        # Vinheta outro_gamestore.mp4 (2s) opcional para fechamento
│   └── PROMPTS_GOOGLE_FLOW.md         # Guia e prompts prontos para gerar ativos no Google Flow
├── docs/
│   ├── assets/                        # Logos otimizadas para a página Link na Bio
│   ├── .nojekyll                      # Entrega estática direta no GitHub Pages
│   └── index.html                     # Página Link na Bio (GitHub Pages: Settings > Pages > /docs)
├── GEMINI.md                          # Regras técnicas e workflow do projeto
├── ESTRATEGIA_90_DIAS.md              # Plano estratégico 90d (FB + IG + TG e Amazon Brasil)
├── magalu_scrapper.py                 # Orquestrador principal (Scrapers, Radar 180d, Gemini e Canais)
├── amazon_scraper.py                  # Coletor Amazon Brasil (tag rdsmelobsb-20, AMZ_, Circuit Breaker)
├── instagram_publisher.py             # Cliente Instagram Graph API (Resumable Upload + Reuso CDN Meta)
├── storage_db.py                      # Camada SQLite 180d + CLI (--init/--migrate/--cleanup/--validate)
├── rss_editorial.py                   # Motor Editorial RSS Tech/Gamer (Card 4:5 + Story 9:16 + Reel 9:16)
├── media_generator.py                 # Fábrica 4:5 e 9:16 (HyperFrames GSAP + Thalita edge-tts + Pillow)
├── dashboard_generator.py             # Gerador do Dashboard HTML offline (100% stdlib)
├── dashboard_acompanhamento.html      # Painel interativo de acompanhamento
└── README.md                          # Documentação do projeto
```

---

## ⚙️ Secrets & Variables (GitHub Actions)

Configure em `Settings` → `Secrets and variables` → `Actions`:

| Nome | Tipo | Descrição | Obrigatório |
| :--- | :---: | :--- | :---: |
| `GEMINI_API_KEY` | Secret | Chave da API do Google AI Studio (Gemini) | Sim |
| `TELEGRAM_BOT_TOKEN` | Secret | Token do bot gerado no `@BotFather` | Sim |
| `TELEGRAM_CHAT_ID` | Secret | Identificador do canal (ex: `@promosgeektech`) | Sim |
| `FACEBOOK_PAGE_TOKEN` | Secret | Token da página ou do usuário que a administra | Sim |
| `EMAIL_USER` | Secret | E-mail remetente (Gmail) | Sim |
| `EMAIL_PASSWORD` | Secret | Senha de aplicativo do Gmail (16 dígitos) | Sim |
| `DATA_REPO_TOKEN` | Secret | Token (PAT) com permissão `Contents: Read & Write` no repo privado de dados | Sim, no Actions |
| `DATA_REPO_OWNER_NAME` | Variable | Repo privado das Releases do SQLite (ex: `usuario/alpha-profit-data`) | Sim, no Actions |
| `IG_USER_ID` | Secret | ID da conta profissional `@gamestore.afiliado` na Meta Graph API | Recomendado |
| `AMAZON_ASSOCIATE_TAG` | Secret | Tag de Associado Amazon Brasil (padrão `rdsmelobsb-20`) | Recomendado |
| `FACEBOOK_MAX_POSTS` / `TELEGRAM_MAX_POSTS` | Env (Workflow) | Limites anti-fadiga por rodada (`1` no Feed FB, `5` no Telegram) | Configurado |
| `IG_ENABLED` / `AMAZON_ENABLED` | Env (Workflow) | Flags de ativação do Instagram (`true`) e Amazon Brasil (`true`) | Configurado |
| `EXIGIR_QUEDA_REAL` | Env (Workflow) | Só publica item com `>= 5` dias de histórico e preço `>= 5%` abaixo da mediana; o desconto anunciado pela loja não conta (até 1 pauta quente sem queda por rodada) | Configurado (`true`) |
| `RAIO_X_ENABLED` | Env (Workflow) | Raio-X do Preço (`raio_x_preco.py`): 1 post por dia no Telegram, no Facebook e no feed do Instagram (card com gráfico, `raio_x_card.py`) com queda comprovada, preço que oscila ou desconto anunciado sem queda no período; texto fixo, sem IA | Configurado (`true`) |
| `IG_REELS_ENABLED` / `IG_STORIES_ENABLED` / `IG_FEED_OFERTAS_ENABLED` | Env (Workflow) | Controle granular de formatos no Instagram (`true` / `true` / `false`) | Configurado |
| `REEL_BROLL_ENABLED` / `REEL_OUTRO_ENABLED` | Env (Workflow) | Ativa B-Rolls (`assets/backgrounds/`) e Outro 2s (`assets/outros/`) nos Reels (`true` por padrão) | Configurado |
| `X_*` / `THREADS_ACCESS_TOKEN` | Secret | Mantidos opcionais/inativos (`X_ENABLED=false`, `THREADS_ENABLED=false`) | Não |

---

## Operação e recuperação

1. **Banco em produção** — O fluxo externo continua usando o mesmo `workflow_dispatch`. Antes de divulgar ofertas, o Python verifica se `alpha_profit.db` foi restaurado com preços, tabelas e colunas válidas. Se a execução parar nessa etapa, confira o token, o repositório de dados e o arquivo `alpha_profit.db.gz` na release `db-latest`. Para uma instalação nova, crie e valide o banco localmente com dados de preços antes de enviar o arquivo inicial.
2. **Recuperação** — Se faltar o arquivo, restaure uma cópia válida de um snapshot semanal ou artefato do Actions. Depois de descompactar, execute `python storage_db.py --db alpha_profit.db --validate --baseline-count 1` e confira os últimos envios antes de repor o arquivo compactado. Evite disparos simultâneos, pois o fluxo externo não serializa as rodadas.
3. **Página de destino** — Use um token de página ou uma conta com apenas uma página elegível. O fluxo atual não repassa `FACEBOOK_PAGE_ID`. Localmente é possível configurar essa variável para escolher a página.
4. **Link pendente no Facebook** — O feed e os Reels de ofertas contam como entregues após confirmação do comentário. Em falhas transitórias explícitas há até três tentativas de comentar o mesmo post. Se aparecer `comentário com link pendente`, confira o ID no log e complete o comentário ausente diretamente na página. O SKU do post criado continua na trava de 72 horas.

## 🛠️ Instalação, Execução & Testes Locais

```bash
git clone https://github.com/rdsmelobsb/bot_afiliados_magalu.git
cd bot_afiliados_magalu

python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

python -m pip install -r requirements.txt
npm install -g hyperframes   # Opcional (requer Node.js 22+ e FFmpeg; sem ele usa fallback Pillow+ffmpeg)

# Execução completa (ofertas + editorial na janela das 15h BRT)
python magalu_scrapper.py

# Forçar apenas o bloco editorial RSS (sem raspar lojas)
python magalu_scrapper.py --editorial-only

# Suíte de testes com dados temporários e publicadores simulados
python -m pytest -q
```

Para regenerar apenas o dashboard localmente:
```bash
python dashboard_generator.py
```

---

## 📈 Roadmap

- [x] Motor de raspagem multi-plataforma (Mercado Livre + Magalu) com rotação de vitrines e diagnóstico HTTP/WAF.
- [x] Persistência **SQLite 180 dias** (`storage_db.py`) com backup via GitHub Releases privadas + snapshot semanal + Artifact 30d.
- [x] Radar de Preços 180d com proteção por mediana + warm-up `>= 5` dias e trava anti-repetição de 72h.
- [x] Foco exclusivo em **Facebook `Gamestore` (Feed + Stories + Reels)**, **Telegram (`@promosgeektech`)** e **E-mail** (X e Threads desativados).
- [x] Fábrica **HyperFrames + Thalita (`edge-tts`)** com Safe Zone de Reels + Cards 4:5 e Stories 9:16 sem narração.
- [x] **Motor Editorial RSS** diário com copy humanizada anti-IA, `noticia_id`, retry automático e Card 4:5 + Story 9:16 + Reel 9:16.
- [x] Suíte de testes automatizados (em `tests/`).
- [x] Calibração anti-fadiga Semana 1 (FB Top 3 + TG Top 10) e plano de 90 dias (`ESTRATEGIA_90_DIAS.md`) com agendamento via `cron-job.org`.
- [x] Publicação automática no **Instagram Profissional (`@gamestore.afiliado`)** (`IG_ENABLED=true`) com Resumable Upload (Reels) + Reuso CDN Meta (Stories/Feed) e polling `FINISHED`.
- [x] Base de integração **Amazon Brasil** (`amazon_scraper.py`, `AMZ_`, `rdsmelobsb-20`, cotas `10/5/5`, mídia `#FF9900`, Circuit Breaker anti-CAPTCHA) — *ajuste fino da variante HTML no runner em andamento*.
- [ ] Mês 2–3: Dashboard v2 consolidado (KPIs Instagram + atribuição por canal/formato) + CRO orientado a dados.
- [ ] Mês 7+: Canal/Comunidade no WhatsApp (fora de escopo nos Meses 1–6).

---

## 👨‍💻 Autor

Desenvolvido por **Rafael Melo**  
Canal Oficial de Ofertas: [t.me/promosgeektech](https://t.me/promosgeektech)  
Loja Parceiro Magalu: [Magazine Você Dealz](https://www.magazinevoce.com.br/magazinedealz/)  
Perfil Social Mercado Livre: [RAFAELMELO825](https://www.mercadolivre.com.br/social/rafaelmelo825)
