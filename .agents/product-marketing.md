# Product Marketing Context

**Document version:** v1
**Last updated:** 2026-12-02

## Product Overview
**One-liner:** Radar gratuito de ofertas de games, hardware e tech conferidas contra 180 dias de histórico de preço, com giro diário de notícias sem enrolação.
**What it does:** A **Gamestore** (`@gamestore.afiliado` no Instagram, Página `Gamestore` no Facebook e canal `@promosgeektech` no Telegram) monitora ofertas reais no **Mercado Livre**, **Magazine Luiza (Parceiro Magalu)** e **Amazon Brasil** e compara cada preço com a mediana dos últimos 180 dias antes de publicar. Além das 3 rodadas diárias de ofertas filtradas (10h, 15h e 20h BRT), publica às 15h o **Giro Gamestore**, resumindo uma notícia relevante de hardware/games com foco prático no bolso e no setup.
**Product category:** Canal/comunidade de curadoria de ofertas gamer e tech (radar de preços + conteúdo editorial curto).
**Product type:** Mídia digital B2C / Comunidade de afiliados multi-canal (operada pelo motor autônomo *Alpha-Profit*).
**Business model:** 100% gratuito para o público final; monetizado via comissões de afiliados oficiais (**Mercado Livre** `rafaelmelo825`, **Parceiro Magalu** `magazinedealz` e **Amazon Brasil** `rdsmelobsb-20`), mantendo o mesmo preço para o comprador e custo de infraestrutura alvo de R$ 0/mês.

## Target Audience
**Target audience (B2C):** Brasileiros (+18) entusiastas de games, PC gamer, consoles (PS5, Xbox, Switch), periféricos, áudio e tecnologia, que compram online em grandes marketplaces e buscam upgrades de setup na faixa principal de R$ 35 a R$ 800 (sweet spot de compra por impulso em torno de R$ 180–R$ 500) ou eletrônicos de alta demanda.
**Primary use case:** Descobrir quedas reais de preço em games, hardware e periféricos no Mercado Livre, Magalu e Amazon Brasil sem perder tempo garimpando lojas ou cair em "metade do dobro".
**Jobs to be done:**
- Comprar hardware, periféricos e jogos no momento certo pagando abaixo do preço normal de mercado.
- Acompanhar promoções confiáveis sem receber spam de produtos aleatórios (fralda, panela, fechadura) ou dezenas de alertas repetidos no mesmo dia.
- Ficar atualizado em menos de 1 minuto sobre novidades de hardware/games que afetam decisão de compra e setup.
**Use cases:**
- Montar ou atualizar o setup gamer (SSD NVMe, mouse, teclado mecânico, headset, monitor, controle) gastando menos.
- Receber alerta rápido no Telegram (`@promosgeektech`) quando um item entra em mínima histórica verificada de 180 dias.
- Descobrir achados rápidos no feed/Reels do Facebook e Instagram e comprar direto na loja oficial via 1º comentário ou Link na Bio.

## Personas (Segmentos B2C)
| Segmento | O que valoriza | Desafio principal | Valor que prometemos |
|---|---|---|---|
| **Upgrader de Setup PC** | Custo-benefício em SSD, RAM, periféricos, monitores e GPU | Preços voláteis e promoções maquiadas antes de datas comerciais | Comparação objetiva contra a mediana de 180 dias + economia concreta em R$ ou % |
| **Gamer de Console & Casual** | Jogos, controles (DualSense/Xbox), headsets e acessórios em lojas confiáveis | Medo de link duvidoso ou anúncio de vendedor sem reputação | Só vitrines e links oficiais (Mercado Livre, Magalu e Amazon Brasil) direto no app da loja |
| **Caçador de Achados Tech** | Velocidade de alerta e curadoria enxuta | Grupos lotados com 100+ mensagens/dia cheias de itens domésticos irrelevantes | Cadência anti-fadiga (Top 10/rodada no Telegram, Top 3 no Feed) + trava anti-repetição de 72h |

## Problems & Pain Points
**Core problem:** A maioria dos grupos e páginas de promoção no Brasil inunda o usuário com dezenas de links por hora, mistura hardware com produto de limpeza/cozinha e anuncia "40% OFF" em cima de preços artificialmente inflados ("metade do dobro").
**Why alternatives fall short:**
- **Grupos genéricos de promoções:** alto volume de spam, produtos fora de nicho e repetição da mesma oferta várias vezes no dia.
- **Comparadores tradicionais (Buscapé/Zoom):** exigem busca manual item por item; não entregam descoberta passiva no feed nem curadoria focada em setup gamer.
- **Portais de notícias tech:** textos longos e cheios de rodeios sem conectar rapidamente o impacto prático no bolso ou no setup.
**What it costs them:** Tempo perdido garimpando lojas ou grupos silenciados e dinheiro desperdiçado comprando em falsa promoção.
**Emotional tension:** Desconfiança de estar pagando caro achando que fez bom negócio, somada à fadiga de notificações inúteis.

## Competitive Landscape
**Direct:** Canais e grupos de promoções tech/gamer no Telegram, Instagram e Facebook (ex.: Promobit, Pelando, canais independentes de ofertas gamer) — muitos sofrem com excesso de volume, mistura de categorias domésticas ou falta de critério transparente de histórico de 180 dias por item.
**Secondary:** Comparadores de preço sob demanda (Zoom, Buscapé, Keepa) — ótimos quando o usuário já sabe o SKU exato que quer, mas passivos e pouco práticos para descoberta rápida de achados em Reels, Stories e Telegram.
**Indirect:** Garimpo manual direto nos apps do Mercado Livre, Magalu e Amazon — consome tempo e expõe o comprador a preços ancorados artificialmente sem referência histórica.

## Differentiation
**Key differentiators:**
- **Radar de 180 dias anti-"metade do dobro":** o selo `MENOR PREÇO REGISTRADO` só dispara com histórico real (`>= 5` dias observados) e preço abaixo da mínima de 180 dias; fora disso, nunca usamos alegação falsa de mínima.
- **Cobertura multi-loja oficial:** reúne achados do **Mercado Livre**, **Parceiro Magalu** e **Amazon Brasil** (cota `10 ML + 5 Magalu + 5 Amazon BR`, com fallback automático `15 ML + 5 Magalu`).
- **Filtro rigoroso de nicho Gamer & Tech:** penalização automática de itens domésticos/aleatórios para manter o feed focado em games, hardware, periféricos e áudio.
- **Cadência anti-fadiga + anti-repetição 72h:** volume calibrado (Top 10 no Telegram, Top 3 no Feed FB, 3x/dia em horários fixos: 10h, 15h e 20h BRT) sem flood.
- **Combo Oferta + Editorial (`Giro Gamestore`):** às 15h entrega uma notícia curada de hardware/games em Card 4:5, Story e Reel narrado, criando hábito e autoridade além de links de venda.
**How we do it differently:** Automação com verificação histórica em banco próprio (180 dias), curadoria humanizada anti-clichê de IA e distribuição nativa por formato (links no 1º comentário no Facebook, Link na Bio limpo no Instagram e botão direto no Telegram).
**Why that's better:** O seguidor confia quando vê um alerta de mínima, não precisa silenciar o canal e consome conteúdo útil mesmo nos dias em que não vai comprar nada.
**Why customers choose us:** Transparência total (assume abertamente que usa links oficiais de afiliado sem custo extra), foco real em gamer/tech nas 3 maiores lojas do país e zero spam.

## Objections
| Objection | Response |
|---|---|
| *"Esses links de afiliado deixam o produto mais caro ou são golpe?"* | São links oficiais do Mercado Livre, Parceiro Magalu e Amazon Brasil. O preço é exatamente o mesmo para você (compra direto na loja oficial) e a comissão ajuda a manter o radar gratuito no ar. |
| *"Promoção de grupo é sempre metade do dobro."* | Toda oferta passa pelo Radar 180d contra a mediana histórica. Só marcamos "Menor Preço Registrado" quando há histórico mínimo validado e queda real — sem inventar recorde. |
| *"Mais um canal que vai lotar meu celular de notificação e panela/fralda."* | Publicamos em 3 horários fixos (10h, 15h e 20h BRT), filtramos itens fora do nicho gamer/tech e travamos repetições por 72h. |

**Anti-persona:** Quem procura cupons de supermercado, moda, beleza, casa/cozinha ou alertas de bugs/erros de preço minuto a minuto 24h por dia.

## Switching Dynamics
**Push:** Cansaço de grupos cheios de spam doméstico, notificações o dia inteiro e "descontos" falsos que não valem o clique.
**Pull:** Promessa simples e verificável ("conferidos contra 180 dias de preço"), horários previsíveis (10h, 15h e 20h), foco em games/hardware e links diretos do Mercado Livre, Magalu e Amazon Brasil.
**Habit:** Continuar nos grupos gigantes já silenciados ou só pesquisar preço na hora em que o periférico quebra.
**Anxiety:** Receio de entrar em mais um canal barulhento ou clicar em links encurtados desconhecidos.

## Customer Language
*Nota: substituir/enriquecer com frases literais coletadas de comentários e DMs reais conforme a comunidade crescer.*

**How they describe the problem:**
- "Tudo hoje é metade do dobro." *(hipótese inicial — validar com comentários reais)*
- "Grupo de promoção só manda fralda, sabão e coisa que ninguém pediu." *(hipótese inicial — validar com comentários reais)*
- "Quando vejo a promoção já acabou ou subiu o preço." *(hipótese inicial — validar com comentários reais)*
**How they describe us:**
- "Achados de games, hardware e tech conferidos contra 180 dias de preço." *(copy atual em `docs/index.html`)*
- "Só oferta filtrada." *(copy atual em `docs/index.html`)*
**Words to use:** achados, setup, menor preço registrado (somente quando `menor_preco_historico=true`), mediana de 180 dias, economia real em R$, vitrine oficial, radar, sem enrolação, rodar liso, custo-benefício.
**Words to avoid:** "Pensando em...", "Você sabia...", "No mundo atual...", "Não é apenas X, é Y", "Sem X, sem Y, sem Z", "eleve seu nível", "revolucione", "experiência incomparável", "imperdível", "incrível", "definitivo", "ecossistema", "impulsionar", "Deixe sua opinião nos comentários!".
**Glossary:**
| Term | Meaning |
|---|---|
| **Radar 180D** | Monitoramento próprio de histórico de preços dos últimos 180 dias (mediana + mínima real com warm-up `>= 5` dias). |
| **Giro Gamestore** | Quadro editorial diário das 15h BRT com 1 notícia relevante de hardware, games ou tech em Card 4:5, Story e Reel. |
| **Menor Preço Registrado** | Selo factual usado **exclusivamente** quando o item bate a mínima real de 180 dias no banco. |
| **Oferta Verificada** | Selo padrão para ofertas selecionadas com bom preço/desconto que ainda não bateram mínima histórica. |

## Brand Voice
| Attribute | Means | Doesn't mean | Example line |
|---|---|---|---|
| **Gamer-para-gamer, direto ao ponto** | Fala natural de entusiasta brasileiro de hardware/games; parágrafos curtos, gancho imediato e impacto prático no bolso ou no setup | Gíria forçada, meme datado ou texto de enciclopédia | "Achados de games, hardware e tech conferidos contra 180 dias de preço." |
| **Factual e obcecado por preço real** | Ancora economia em R$, % real e mediana de 180d; zero adjetivo vazio ou promessa falsa de mínima | Frio, corporativo ou planilha sem contexto | "Bateu o menor preço em 180 dias (18% abaixo da mediana)." |
| **Transparente sobre o jogo** | Assume claramente links de afiliado das lojas oficiais, fontes das notícias e horários das rodadas | Defensivo ou cheio de letras miúdas | "Links oficiais de afiliado do Mercado Livre, Magalu e Amazon Brasil. O preço é o mesmo para você e ajuda a manter o radar no ar." |
| **Provocativo na medida certa (Editorial)** | Encerra pautas com pergunta prática de escolha real entre marcas/hardware que gera debate genuíno | Clickbait mentiroso ou pergunta genérica ("O que você acha?") | "Você arriscaria uma Intel ARC hoje ou ainda vai sem pensar em NVIDIA/AMD?" |

**Tone by context:**
- **Telegram (`@promosgeektech`):** Rápido, escaneável, foco imediato em preço, economia concreta e botão direto para a loja.
- **Facebook `Gamestore` (Feed/Reels/Stories):** Visual limpo, gancho forte sem URL no texto principal; CTA aponta para o 1º comentário ou Telegram.
- **Instagram (`@gamestore.afiliado`):** Limpo, zero URLs cruas na legenda; CTA direciona para Link na Bio e `@promosgeektech`.
- **Editorial (`Giro Gamestore` 15h):** Opinativo na medida certa, ritmo falado natural (voz Thalita nos Reels), foco em impacto no bolso/setup e crédito explícito da fonte (`📰 Fonte: ...`).
- **Landing / Link na Bio (`docs/index.html`):** Enxuto, técnico-clean (*Obsidian Tech*), fatos objetivos em números (180 dias, 10h/15h/20h, Grátis) e transparência no rodapé.

**Terms we own:** `Gamestore`, `Radar 180D`, `Giro Gamestore`, `@promosgeektech`, `Oferta Verificada`, `Menor Preço Registrado`.
**Never use (and why):**
- **"Mínima histórica" / "Menor preço"** quando `menor_preco_historico=false` — quebra a promessa central de veracidade do Radar 180D.
- **"Incrível", "imperdível", "definitivo", "revolucione", "eleve seu nível"** — soam como copy genérica de IA e diluem credibilidade com público gamer.
- **"Não é apenas X, é Y" e listas de 3 negações ("Sem X, sem Y, sem Z")** — padrão robótico banido explicitamente nas regras anti-IA do projeto.
- **URLs cruas no corpo de posts do Facebook ou legendas do Instagram** — prejudicam alcance orgânico na Meta e não são clicáveis no Instagram.

## Proof Points
**Metrics:**
- **Audiência atual (2026-12-02):** Facebook `Gamestore`: **22 seguidores** | Instagram `@gamestore.afiliado`: **0 seguidores** (recém-lançado) | Telegram `@promosgeektech`: **10 membros**.
- **Operação & cobertura:** Radar histórico de **180 dias** com warm-up mínimo de 5 dias; **3 rodadas diárias** (10h, 15h e 20h BRT) + **1 Giro Editorial** às 15h; 3 lojas oficiais (**Mercado Livre**, **Magalu** e **Amazon Brasil**); custo de infraestrutura **R$ 0/mês**.
**Customers:** Comunidade inicial em formação nos canais `@promosgeektech`, Facebook `Gamestore` e Instagram `@gamestore.afiliado`.
**Testimonials:**
*Ainda sem depoimentos coletados — adicionar prints/quotes reais assim que surgirem comentários ou feedbacks.*
**Value themes:**
| Theme | Proof |
|---|---|
| **Preço real sem maquiagem** | Comparação automática contra mediana de 180 dias + selo bloqueado por código quando `menor_preco_historico=false`. |
| **Foco real em Gamer & Tech** | Filtro `_bonus_nicho_gamestore` que prioriza hardware, games e áudio e penaliza itens domésticos. |
| **Cobertura nas 3 grandes lojas** | Links oficiais rastreados de Mercado Livre (`rafaelmelo825`), Magalu (`magazinedealz`) e Amazon Brasil (`rdsmelobsb-20`). |
| **Constância sem flood** | 3 horários fixos (10h/15h/20h), trava anti-repetição de 72h e limites anti-fadiga (Top 3 FB / Top 10 TG). |

## Goals
**Business goal:** Escalar **Vendas Afiliadas Confirmadas / Semana** (North Star Metric) no trio **Facebook (`Gamestore`) + Instagram (`@gamestore.afiliado`) + Telegram (`@promosgeektech`)** com custo de infraestrutura R$ 0/mês. *(WhatsApp fora de escopo nos Meses 1–6; X e Threads desativados.)*
**Conversion action:**
1. **Primária (Retenção):** Entrar no canal VIP do Telegram (`@promosgeektech`) via Link na Bio e CTAs de Reels/Stories.
2. **Secundária (Monetização):** Clicar nos links afiliados (Telegram, 1º comentário do Facebook ou vitrines no Link na Bio) e concluir compra qualificada no Mercado Livre, Magalu ou Amazon Brasil.
**Current metrics:**
- **Hoje (2026-12-02):** FB `22` seguidores | IG `0` seguidores | TG `10` membros.
- **OKR Mês 1 (30d):** FB `>= 120` | IG `>= 150` | TG `>= 40` | `>= 150` cliques/sem | `>= 5` vendas/mês.
- **OKR Mês 2 (60d):** FB `>= 350` | IG `>= 600` | TG `>= 120` | `>= 450` cliques/sem | `>= 20` vendas/mês (ticket médio > R$ 180).
- **OKR Mês 3 (90d):** FB `>= 800` | IG `>= 1.500` | TG `>= 300` | `>= 1.000` cliques/sem | `>= 50` vendas/mês.

## Paid Ads (opcional)
**Status:** Não ativo — operação 100% orgânica (custo R$ 0/mês). Definir CPA/ROAS alvo, hard floor e convenção de campanhas somente se/quando houver tráfego pago.

## Learnings
*Decisions and tested lessons. Newest first. Keep it to about 20 active entries.*
| Date | Learning | Evidence | Applies to | Status |
|---|---|---|---|---|
| | | | | |

## Changelog
*Newest first. One line per revision: what changed and why.*
- v1 (2026-12-02) — Contexto inicial gerado a partir do repositório Gamestore / @promosgeektech, com métricas atuais (FB 22, IG 0, TG 10) e posicionamento multi-loja (Mercado Livre, Magalu e Amazon Brasil).
