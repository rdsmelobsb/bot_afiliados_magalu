# Bloco 1 — Conversão, Nicho e Posicionamento 10x Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eliminar os 4 vazamentos de conversão e nicho do bot (Reels 2.0, 1ª linha IG + filtro gamer, Link na Bio com Amazon Brasil e hardening do parser Amazon) via TDD.

**Architecture:** Alterações cirúrgicas nos 4 módulos existentes (`media_generator.py`, `instagram_publisher.py`, `magalu_scrapper.py`, `docs/index.html`, `amazon_scraper.py`) mantendo assinaturas públicas e compatibilidade 100% com a suíte `unittest` no Windows.

**Tech Stack:** Python 3, `unittest`, HTML/CSS, Pillow/HyperFrames.

**Spec:** `docs/superpowers/specs/2026-12-02-bloco1-conversao-10x-design.md`

---

### Task 1: Reels 2.0 (`media_generator.py`)
**Files:**
- Modify: `media_generator.py`
- Test: `tests/test_media_flow_assets.py`

- [ ] **Step 1:** Escrever testes em `tests/test_media_flow_assets.py` validando `montar_roteiro_locucao_oferta` (veracidade estrita de mínima, economia em R$, limite de 42 chars no nome, CTA universal) e `LINK NA BIO OU 1º COMENTÁRIO` no HTML HyperFrames e no Pillow.
- [ ] **Step 2:** Rodar `python -m unittest tests.test_media_flow_assets -v` e confirmar falha (RED).
- [ ] **Step 3:** Implementar `montar_roteiro_locucao_oferta`, atualizar `gerar_locucao_ptbr`, HyperFrames `#cta-text` e Pillow `cta_txt`.
- [ ] **Step 4:** Rodar `python -m unittest tests.test_media_flow_assets -v` e confirmar PASS (GREEN).

### Task 2: Legenda IG + Prompt & Filtro de Nicho (`instagram_publisher.py`, `magalu_scrapper.py`)
**Files:**
- Modify: `instagram_publisher.py`, `magalu_scrapper.py`
- Test: `tests/test_instagram_publisher.py`, `tests/test_radar_e_parser.py`

- [ ] **Step 1:** Escrever testes validando linha 1 da legenda IG (mínima vs economia vs padrão + zero `MENOR PREÇO` quando falso), hashtags gamer e penalização de som automotivo/PA em `_bonus_nicho_gamestore` sem afetar `Headset HyperX` ou `Caixa Bluetooth JBL`.
- [ ] **Step 2:** Rodar os testes e confirmar falha (RED).
- [ ] **Step 3:** Atualizar `formatar_legenda_ig`, `ALPHA_PROFIT_SYSTEM_PROMPT` e `_bonus_nicho_gamestore`.
- [ ] **Step 4:** Rodar os testes e confirmar PASS (GREEN).

### Task 3: Link na Bio v2 com Amazon Brasil (`docs/index.html`)
**Files:**
- Modify: `docs/index.html`
- Test: `tests/test_link_bio_page.py`

- [ ] **Step 1:** Atualizar `tests/test_link_bio_page.py` exigindo `https://www.amazon.com.br/gp/goldbox?tag=rdsmelobsb-20`, `data-destino="amazon"`, rodapé com as 3 lojas e ausência de `—`/`–`.
- [ ] **Step 2:** Rodar `python -m unittest tests.test_link_bio_page -v` e confirmar falha (RED).
- [ ] **Step 3:** Atualizar `docs/index.html` com o 3º card Amazon Brasil (`#FF9900`), hero/meta anti-"metade do dobro" e rodapé.
- [ ] **Step 4:** Rodar `python -m unittest tests.test_link_bio_page -v` e confirmar PASS (GREEN).

### Task 4: Hardening Parser & Diagnóstico Amazon BR (`amazon_scraper.py`)
**Files:**
- Modify: `amazon_scraper.py`
- Test: `tests/test_amazon_scraper.py`

- [ ] **Step 1:** Escrever testes em `tests/test_amazon_scraper.py` para `_extrair_precos_textos_card` (spans divididos + ignorar `12x de R$`), indicadores PT-BR de CAPTCHA e `diagnosticar_html_amazon_vazio`.
- [ ] **Step 2:** Rodar `python -m unittest tests.test_amazon_scraper -v` e confirmar falha (RED).
- [ ] **Step 3:** Implementar `_extrair_precos_textos_card`, `diagnosticar_html_amazon_vazio` e indicadores PT-BR em `amazon_scraper.py`.
- [ ] **Step 4:** Rodar `python -m unittest tests.test_amazon_scraper -v` e confirmar PASS (GREEN).

### Final Verification
- [ ] Rodar `python -m unittest discover -s tests -v` e confirmar 100% dos testes passando.
- [ ] Commitar localmente (`git add` + `git commit`).
