---
name: reel-viral-gamestore
description: Decompor um vídeo viral do Instagram (link, @perfil ou tema) usando as 12 lentes do diretor de arte e entregar um roteiro adaptado completo + brief de produção na identidade da Gamestore (@gamestore.afiliado), sem nunca postar sem confirmação explícita.
---

# Reel Viral Gamestore — decompor um vídeo viral e criar um na nossa realidade

Skill para o Muse e para o Antigravity. Uso: o Rafael passa um link de reel, um @perfil ou um tema, e quem acionar esta skill decompõe o original e entrega um reel novo, pronto para produzir, na identidade da Gamestore (@gamestore.afiliado).

Missão que esta skill serve: viralizar a página e ganhar alcance em 90 dias, sem quebrar a promessa central da marca — "Radar 180D de Games, Hardware & Tech. Sem metade do dobro: só queda real".

## 0. Como acionar

- Entrada mínima: link do reel, ou @perfil + "os reels mais fortes dos últimos 30 dias", ou tema (ex.: GTA 6, PS5, setup).
- Saída obrigatória: um arquivo .MD de decomposição + um roteiro adaptado completo (visual, texto na tela, narração, legenda, primeiro comentário fixado) + brief de produção para o Antigravity.
- Nunca poste no Instagram ao executar esta skill. Produção é preparação. Publicação só com confirmação explícita do Rafael, no chat, para aquele post específico.
- Nunca invente números. Se uma métrica não estiver disponível, escreva "não verificado" e diga por quê.

## 1. A identidade Gamestore (regras que nunca se quebram)

Leia antes de qualquer análise: `.agents/product-marketing.md` (v1, 02/12/2026).

- Tom: gamer-para-gamer, direto ao ponto. Factual e obcecado por preço real. Transparente sobre links de afiliado (Mercado Livre `rafaelmelo825`, Magalu `magazinedealz`, Amazon Brasil `rdsmelobsb-20`).
- Palavras que usamos: achados, setup, menor preço registrado (só com mínima real), mediana de 180 dias, economia real em R$, vitrine oficial, radar, sem enrolação, rodar liso, custo-benefício.
- Palavras proibidas: "Pensando em...", "Você sabia...", "No mundo atual...", "Não é apenas X, é Y", "Sem X, sem Y, sem Z", "eleve seu nível", "revolucione", "experiência incomparável", "imperdível", "incrível", "definitivo", "ecossistema", "impulsionar", "Deixe sua opinião nos comentários!".
- Selos: "Menor Preço Registrado" SOMENTE quando `menor_preco_historico=true` no CSV do e-mail Alpha-Profit (mínima real de 180 dias, com warm-up de 5 dias ou mais). Todo o resto usa "Oferta Verificada".
- Legenda do Instagram: sem URL crua. CTA sempre para Link na Bio e @promosgeektech. Primeiro comentário fixado com a mecânica "Comenta QUERO" (o link vai na DM).
- Faixa de preço principal: R$ 35 a R$ 800. Sweet spot de compra por impulso: R$ 180 a R$ 500.
- Cadência: 3 rodadas por dia (10h, 15h, 20h BRT) + Giro Gamestore às 15h. Anti-repetição de 72h.
- Preço muda ao longo do dia: rechecar o preço no dia da publicação, sempre. Preço citado em roteiro é sempre "verificado em [data], rechecar antes de publicar".

## 2. Pesquisa — como encontrar o que realmente viralizou

- Para um @perfil: leia o perfil e liste os reels dos últimos 30 dias (e, se precisar de contexto, 90 dias). Ordene por likes e por comentários. Calcule engajamento como (likes + comentários) ÷ seguidores. Anote a mediana do canal: um reel só é "viral para aquele canal" se performar várias vezes acima da mediana dele.
- Para um link único: leia o post, a legenda, o áudio, os comentários (amostra) e, quando possível, a descrição visual do vídeo.
- Ferramentas no Muse: `instagram-cli profile`, `posts --post-types reel`, `post --id`, `media-understanding`, `fetch-post-comments`, `analytics-top-post`. Para checar um fato (lançamento, recurso de jogo, preço oficial), use `browser.search` e `social.search`.
- Limites honestos: Views, Accounts reached, salvamentos e compartilhamentos de posts de terceiros geralmente NÃO estão disponíveis. Não invente esses números. Diga que as taxas são de likes e comentários apenas. Durações e tempos cena a cena reconstruídos a partir de descrição visual devem ser marcados como aproximados e confirmados assistindo ao vídeo original.
- Cite links, datas, likes e comentários de cada reel analisado. Parafraseie legendas longas; cite apenas frases curtas de texto na tela (é o necessário para decompor o gancho).

## 3. A decomposição — as 12 lentes do diretor de arte

Aplique as 12 lentes a cada reel, nessa ordem. É o coração da skill. Se uma lente não se aplicar, diga isso explicitamente em vez de forçar.

1. **Veredito em uma frase.** O que este vídeo vende: produto, identidade, nostalgia, desejo, humor, pertencimento? Escreva antes de qualquer detalhe.
2. **Ficha técnica.** Data, duração, formato (9:16), áudio (original ou licenciado, nome da faixa), protagonista (criador, setup, objeto, mãos), legenda (curta ou longa, o que diz), CTA (existe ou não).
3. **Gancho 0–2s.** Transcreva o texto exato na tela e descreva a imagem. Depois responda: é desejo, pergunta, contraste, posse, escassez ou identificação? O gancho promete algo a quem está fora da tribo, ou só funciona para quem já é da tribo?
4. **Estrutura cena a cena.** Tabela com tempo, o que se vê, função da cena (estabelecer mundo, prova, respiro, reveal, payoff). Marque tempos aproximados como aproximados.
5. **Ritmo e cortes.** Cortes a cada quantos segundos? Plano fixo ou montagem? O ritmo é para ficar (contemplativo) ou para prender (viral)? Onde está o respiro?
6. **Som como estrutura.** Trilha, narração, silêncio, contraste som × imagem. O som é decoração ou é o segundo gancho? Existe assinatura sonora repetível?
7. **Texto na tela.** Quantas palavras por card? Caixa alta? O preço ou a informação está na tela desde o segundo 1? Quem assiste sem som entende o vídeo?
8. **Emoção central e gatilhos.** Uma emoção só. Depois os gatilhos: identificação, desejo realizado, nostalgia, escassez temporal, prova social, pertencimento, humor por contraste, inveja benigna, autobiografia.
9. **Mecânica de comentário e compartilhamento.** Há pergunta? O público completa a piada, conta a própria história ou marca um amigo? Qual é a taxa de comentários por like? O criador responde os comentários? Enviar o vídeo a um amigo é enviar o quê (uma piada, uma lembrança, um desejo)?
10. **Timing.** Quando foi postado em relação a um lançamento, anúncio ou pico do calendário gamer? O mesmo vídeo, 3 semanas depois, faria metade? Viral é o quê E o quando.
11. **Por que funcionou, com números.** Engajamento vs. mediana do canal, timing, gancho, som, mecânica. Sem achismo: cada afirmação com um número ou um fato observável.
12. **O que NÃO copiar.** Rumor apresentado como fato, imagem de IA apresentada como gameplay real, logo ou gameplay de terceiros, merchandise não oficial apresentado como oficial, erro proposital, persona de outro criador. Esta lente é obrigatória e vem antes da adaptação.

## 4. A fórmula extraída — da decomposição para o princípio

Depois de decompor, resuma a fórmula do canal em 3 a 7 princípios, cada um com: nome, de onde vem, aplicação na Gamestore. Exemplos reais já validados em 04/12/2026:

- **Darkgamer (@darkgameroficial, 22.416 seguidores):** identidade antes de produto; gancho de 1 frase na tela + 1 imagem de reconhecimento; montagem de memória compartilhada. Reels: GTA 6 + Spotify (05/11, 3.683 likes, 16,9% de engajamento) e POV nostalgia PS2 (19/11, 3.652 likes, 16,5%).
- **Diias Gamer (@diias_gamer, 7.908 seguidores):** ritual fixo com horário e abertura reconhecível; o cenário é personagem; gancho escrito no segundo 1; um objeto por cena; pergunta de baixo custo; responder todo comentário; assinatura sonora. Reels: PS5 + GTA 6 + lanche (22/11, 178 likes) e unboxing da mídia física de GTA 6 (14/11, 158 likes) — e a lição central é que o ritual dela (foto "bom dia", 5.674 likes) performa 30x mais que os reels dela, então importamos o ritual e damos a ele a mecânica viral que falta.

A regra de ouro da adaptação: **o vídeo viraliza pela identidade ou pelo desejo; a venda acontece pelo preço verificado.** Gancho de identidade ou desejo, payoff de preço real. Se inverter (preço primeiro, identidade depois), vira anúncio, e anúncio não viraliza.

## 5. A adaptação Gamestore — o roteiro pronto

Todo roteiro adaptado segue este formato, sem exceção:

- **Conceito em uma frase.** A emoção do original + a verdade no lugar do rumor + o payoff de oferta real.
- **Produto e preço.** Item real da curadoria Alpha-Profit, com loja, preço, desconto, economia em R$ e selo correto. Se não houver oferta real para o conceito, diga isso e troque o produto, nunca invente preço.
- **Roteiro 15–30s, 9:16.** Tabela cena a cena: tempo, visual (arte original, nunca frames do jogo, nunca logo de GTA/Rockstar ou de terceiros), texto na tela (caixa alta, máximo 6 palavras por card), narração (voz natural, estilo Thalita).
- **Regras de produção para o Antigravity.** Safe zones de Reels (224 px topo, 540 px base). Preço e economia na tela até o segundo 5. Um produto por cena. Trilha com contraste ou pulso, nunca música neutra de fundo. Objetos reais em close para nostalgia (um objeto na mão vale mais que 10 segundos de gameplay). Pessoa de costas, na própria sala, quando for o caso — sem copiar a persona de outro criador.
- **Legenda pronta.** Sem URL crua, sem palavra proibida, com pergunta final de baixo custo (escolha entre duas coisas, ex.: "praia, churrasco ou setup?", "headset, teclado ou mouse?"), CTA Link na Bio + @promosgeektech, hashtags de nicho.
- **Primeiro comentário fixado.** "Comenta QUERO aqui que eu te mando o link na DM." + uma pergunta de identidade, quando couber (ex.: "qual foi seu primeiro console?").
- **Checklist de credibilidade.** Selo correto por item. Nenhuma alegação de recurso, preço ou mínima sem fonte verificada no dia. Nenhum merchandise não oficial apresentado como oficial. Nenhum prazo inventado ("faltam X dias" só com prazo real). Preço rechecado no dia da publicação.

## 6. Formatos que já funcionam (biblioteca inicial)

Use como ponto de partida, não como limite. Cada formato tem um exemplo decomposto em `~/workspace/proactivity/`:

- **Evolução / comparação lado a lado.** Ex.: GTA IV → V → VI dirigindo (@pichauoficial, 30/11, 45 mil likes). Gancho: "E tem quem fale que não mudou nada…". Adaptação Gamestore: evolução de setup ou de gerações, fechando no preço do console ou do jogo.
- **Desejo realizado (com a verdade).** Ex.: Spotify no GTA 6 (@darkgameroficial). Gancho: 1 desejo específico em 1 frase. Adaptação: tutorial honesto do desejo + oferta que completa o desejo (JBL Clip 5, R$ 374,56, Menor Preço Registrado em 04/12/2026).
- **Pergunta-espelho / POV nostalgia.** Ex.: "POV: você joga vídeo game desde quando?" (@darkgameroficial, 19/11). Gancho: pergunta que só aceita resposta autobiográfica. Adaptação: "POV: você monta setup desde quando?", objeto-totem (memory card de 8 MB), fechando no Kit Redragon (R$ 405,87) e monitor LG UltraGear 144Hz (R$ 699), ambos Oferta Verificada.
- **Ritual + hobby + achado.** Ex.: mesa + GTA 6 + lanche (@diias_gamer, 22/11). Gancho visual de contraste resolvido. Adaptação: a mesa real + o produto que melhora o hobby + preço verificado, com pergunta final.
- **Unboxing com prova de compra.** Ex.: mídia física de GTA 6 (@diias_gamer, 14/11). Um objeto por cena, um reveal por cena, loja nomeada. Adaptação: produto oficial comprado na vitrine oficial, caixa real, preço real, selo correto.
- **Contagem regressiva.** Ex.: "1 mês pro lançamento do GTA 6" (@diias_gamer, 19/10, 227 likes, melhor reel do canal). Gancho escrito desde o segundo 1. Adaptação: "Faltam X dias para esse preço ir embora", só com prazo real.
- **Preço em linguagem de bolso.** Ex.: custo do GTA 6 em horas de trabalho, Brasil x EUA (@eduarda_campopiano, 20/11, 210 mil likes). Copie o ângulo de preço, nunca o tom político.
- **Comenta QUERO.** Ex.: carrossel @achadosgame (16/11, 2.869 likes, 1.459 comentários). A mecânica de comentário é o motor de alcance: comente, receba o link na DM.

## 7. Plano de execução em 90 dias

- **Semanas 1–2 — Fundação.** Produzir 2 roteiros adaptados (1 por fórmula), criar a moldura fixa do card/reel (cores neon tropical, selo, tipografia), definir a assinatura sonora (1 trilha ou 1 voz), testar a mecânica "Comenta QUERO" e medir comentários por like (meta: acima de 15%).
- **Semanas 3–6 — Ritmo.** 3 reels por semana (1 por fórmula). Responder os 20 primeiros comentários de cada reel em até 2h. Acompanhar semanalmente: taxa de likes, comentários por like, salvamentos e seguidores novos por reel.
- **Semanas 7–12 — Escala.** Dobrar o formato vencedor e aposentar o pior. Testar 1 variação de gancho por semana (preço primeiro vs. produto primeiro). Meta 90 dias (OKR Mês 3 do projeto): IG ≥ 1.500 seguidores, ≥ 1.000 cliques/semana, ≥ 50 vendas/mês.

## 8. Checklist final (todo reel, sem exceção)

- Gancho legível em 2s, sem som.
- Preço e economia na tela até o segundo 5.
- Selo correto (Menor Preço Registrado só com mínima real no CSV; senão, Oferta Verificada).
- Pergunta final de baixo custo na narração e na legenda.
- CTA "Comenta QUERO" + Link na Bio + @promosgeektech.
- Nenhuma palavra proibida.
- Sem URL crua na legenda.
- Sem apresentar merchandise não oficial como oficial, rumor como fato, ou imagem de IA como gameplay real.
- Sem logo ou gameplay de terceiros em destaque.
- Preço rechecado no dia da publicação.
- Nada postado sem confirmação explícita do Rafael.

## 9. Arquivos de referência

- Decomposição @darkgameroficial: `~/workspace/proactivity/decomposicao-darkgameroficial.md`
- Decomposição @diias_gamer: `~/workspace/proactivity/decomposicao-diias-gamer.md`
- Curadoria Alpha-Profit 04/12/2026 (preços verificados, selos): `~/workspace/proactivity/curadoria-04-12-alpha-profit.md`
- Resumo do projeto Alpha-Profit: `~/workspace/proactivity/resumo-bot-afiliados-magalu.md`
- Identidade do projeto: `.agents/product-marketing.md`

## Available connectors

- Instagram (`/opt/hatch/connectors/instagram/CONNECTOR.md`): ler perfis, posts, reels, comentários e métricas de terceiros para a pesquisa; publicar somente com confirmação explícita do Rafael.
- Gmail (`/opt/hatch/connectors/gmail/CONNECTOR.md`): ler o e-mail Alpha-Profit e o CSV anexo para preços e selos verificados.
