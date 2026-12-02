# Design Spec: Bloco 1 — Conversão, Nicho e Posicionamento 10x (Abordagem A)

**Data:** 2026-12-02
**Contexto de marca:** `.agents/product-marketing.md` (v1)
**Escopo:** 4 melhorias coordenadas em código existente para maximizar retenção em Reels, conversão no Instagram/Link na Bio e aderência de nicho nas 7 rodadas até sexta-feira às 18h (custo R$ 0/mês).

## 1. Componentes
1. **Reels 2.0 (`media_generator.py`):**
   - `montar_roteiro_locucao_oferta(oportunidade, preco_antigo=None) -> str`: nome limitado a 42 chars, gancho de 2s (`"Menor preço em 180 dias!"` apenas se `menor_preco_historico=True`, senão `"Economize X reais agora!"` / `"Queda de X por cento!"` / `"Achado verificado no radar!"`), corpo conciso e fechamento `"Link na bio ou no primeiro comentário. Alertas no Telegram promosgeektech."`.
   - Barra visual branca: `LINK NA BIO OU 1º COMENTÁRIO` no HyperFrames (`36px`) e Pillow fallback `modo="reel"` (`33px`).
2. **Legenda IG + Prompt & Filtro de Nicho (`instagram_publisher.py`, `magalu_scrapper.py`):**
   - `formatar_legenda_ig`: Linha 1 com gancho de mínima/economia antes do `...mais`, Linha 2 com badge + mediana 180d, hashtags `#SetupGamer #PromocaoGamer #HardwareBR #OfertasTech #Gamestore`.
   - `ALPHA_PROFIT_SYSTEM_PROMPT`: foco em Games, Hardware, Periféricos, Consoles, Smartphones e Áudio Gamer/Tech (removendo "smart house e música"), proibindo som automotivo/caixas PA.
   - `_bonus_nicho_gamestore`: penalizar (`-150.0`) `taramps`, `mesa de som`, `modulo amplificador`, `módulo amplificador`, `caixa amplificada`, `torre de som`, `vivensis`, `som automotivo`, `subwoofer automotivo`, `corneta`, `driver corneta`, `microfone karaokê`, `microfone karaoke`.
3. **Link na Bio v2 (`docs/index.html`):**
   - Novo 3º card **Ofertas na Amazon Brasil** (`https://www.amazon.com.br/gp/goldbox?tag=rdsmelobsb-20`, `data-destino="amazon"`, `#FF9900`).
   - Hero/meta reforçando *"sem metade do dobro, conferidos contra 180 dias de preço"* e rodapé citando Mercado Livre, Magalu e Amazon Brasil. Zero `—`/`–`.
4. **Hardening Sancionado (`amazon_scraper.py`):**
   - Indicadores PT-BR de CAPTCHA/soft-block sem qualquer bypass.
   - `_extrair_precos_textos_card(texts)` suportando spans divididos (`R$`, `349`, `,`, `90`) e ignorando parcelamentos (`12x de R$ ...`).
   - `diagnosticar_html_amazon_vazio(url, status_code, html_content)` em `200 OK` sem CAPTCHA com `0` itens.
