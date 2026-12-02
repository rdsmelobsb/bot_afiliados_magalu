# Fix Amazon Brasil CAPTCHA False Positive Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eliminar o falso positivo de CAPTCHA em páginas reais (~450 KB) da Amazon Brasil mantendo a proteção do Circuit Breaker contra bloqueios e interstitials reais.

**Architecture:** Separar os indicadores textuais em `amazon_scraper.py` entre bloqueios explícitos de CAPTCHA (`_INDICADORES_CAPTCHA_AMAZON`) e frases genéricas de interstitial (`_INDICADORES_INTERSTITIAL_AMAZON`), só tratando frases genéricas como bloqueio quando a resposta `200 OK` não possuir cards `data-asin` válidos (10 caracteres alfanuméricos) e tiver tamanho compatível com página de interstitial (`<= 80_000` bytes). Cobrir os cenários reais e de borda com testes unitários e de integração em `tests/test_amazon_scraper.py`.

**Tech Stack:** Python 3 (stdlib: `re`, `unittest`, `unittest.mock`).

**Spec:** Diagnóstico do log de produção de 02/12/2026 15h BRT + solicitação direta do usuário (sem documento de design separado por se tratar de correção cirúrgica em função única).

## Global Constraints

- Preservar a assinatura e o retorno booleano de `_resposta_eh_bloqueio_amazon(status_code, html_content) -> bool` e a interface pública de `coletar_catalogo_amazon(...)` em `amazon_scraper.py`.
- Zero bypass de CAPTCHA: bloqueios HTTP (`403`, `406`, `429`, `503`), telas reais de CAPTCHA e interstitials reais da Amazon BR devem continuar retornando `True` e acionando o Circuit Breaker (`max_bloqueios=2`).
- Manter `amazon_scraper.py` 100% compatível com a stdlib Python no Windows para que `python -m unittest discover -s tests -v` rode localmente sem dependências extras.
- Nunca executar `git push`; finalizar apenas com commit local e informar `git push origin main` para execução manual pelo usuário.

## Review Focus

1. **Página real ~450 KB com cards `data-asin` válidos e `"Continuar comprando"` (+ `"akamai"` em script):** `_resposta_eh_bloqueio_amazon` retorna `False`, `coletar_catalogo_amazon` extrai os produtos, mantém `bloqueios_waf == 0`, `circuit_breaker_ativado == False` e não chama `diagnosticar_fn`.
2. **Página real ~450 KB sem `data-asin` válido (mudança de DOM / lazy-load) contendo `"Continuar comprando"`:** `_resposta_eh_bloqueio_amazon` retorna `False` e `coletar_catalogo_amazon` incrementa `rotas_sem_itens` com `bloqueios_waf == 0` em vez de acionar o Circuit Breaker.
3. **Interstitial real pequeno (`<= 80_000` bytes, `status_code=200`) com `data-asin=""` vazio e `"Continuar comprando"` ou `"Clique no botão abaixo para continuar"`:** `data-asin=""` não conta como card válido; retorna `True` e ativa o Circuit Breaker em `max_bloqueios=2`.
4. **CAPTCHA explícito (`validateCaptcha`, `Digite os caracteres`, `Robot Check`) sem `data-asin` válido mesmo acima de `80_000` bytes:** continua retornando `True`.
5. **Status HTTP de bloqueio (`403`, `406`, `429`, `503`) mesmo contendo `data-asin`, e `status_code=200` com `html_content=None` ou `""`:** status de bloqueio sempre retorna `True`; `200` com HTML vazio/`None` retorna `False` sem exceção.

---

### Task 1: Ajustar `_resposta_eh_bloqueio_amazon` e adicionar regressão ~450 KB

**Files:**
- Modify: `amazon_scraper.py:78-106`, `amazon_scraper.py:390-395`
- Test: `tests/test_amazon_scraper.py:291-325`

**Interfaces:**
- Consumes: `amazon_scraper.coletar_catalogo_amazon(rotas=..., tag=..., http_get=..., max_rotas=..., max_bloqueios=..., pausa_segundos=..., diagnosticar_fn=...)`
- Produces:
  - `amazon_scraper._INDICADORES_CAPTCHA_AMAZON: tuple[str, ...]` (indicadores explícitos de CAPTCHA/bot check)
  - `amazon_scraper._INDICADORES_INTERSTITIAL_AMAZON: tuple[str, ...]` (frases genéricas de interstitial/erro)
  - `amazon_scraper._MAX_BYTES_INTERSTITIAL_AMAZON: int` (`80_000`)
  - `amazon_scraper._RE_DATA_ASIN_CARD: re.Pattern` (`data-asin` com 10 caracteres alfanuméricos)
  - `amazon_scraper._resposta_eh_bloqueio_amazon(status_code: int, html_content: str | None) -> bool`

- [ ] **Step 1: Escrever os testes de regressão (RED) em `tests/test_amazon_scraper.py`**

Adicionar dois métodos ao final de `TestAmazonScraper` em `tests/test_amazon_scraper.py`:

```python
    def test_detector_bloqueio_amazon_diferencia_catalogo_real_de_interstitial_e_captcha(self):
        padding_450kb = "<!-- ok -->" * 42_000

        # 1) Página real ~450 KB com card data-asin válido + "Continuar comprando" + "akamai"
        html_real_com_cards = (
            "<html><head><title>Amazon.com.br Mais Vendidos: Games e Consoles</title></head><body>"
            '<div data-asin="B0FPGF9J2J"><a href="/dp/B0FPGF9J2J">'
            '<img alt="PlayStation 5 Slim Digital 825GB" src="https://images-na.ssl-images-amazon.com/images/I/ps5.jpg" />'
            "</a><span>R$ 3.499,90</span></div>"
            "<button>Continuar comprando</button><script>/* akamai ref */</script>"
            f"{padding_450kb}</body></html>"
        )
        self.assertGreaterEqual(len(html_real_com_cards.encode("utf-8")), 440_000)
        self.assertFalse(amazon_scraper._resposta_eh_bloqueio_amazon(200, html_real_com_cards))

        # 2) Página real ~450 KB sem data-asin (ex.: mudança de DOM) + "Continuar comprando"
        html_real_sem_cards = (
            "<html><head><title>Amazon.com.br Mais Vendidos: Informática</title></head><body>"
            "<button>Continuar comprando</button>"
            f"{padding_450kb}</body></html>"
        )
        self.assertFalse(amazon_scraper._resposta_eh_bloqueio_amazon(200, html_real_sem_cards))

        # 3) Interstitial pequeno (<= 80 KB) com data-asin="" vazio + frases genéricas
        html_interstitial_continuar = (
            '<html><title>Amazon.com.br</title><body><div data-asin=""></div>'
            "<button>Continuar comprando</button></body></html>"
        )
        html_interstitial_botao = (
            "<html><title>Amazon.com.br</title><body>"
            "<p>Clique no botão abaixo para continuar</p></body></html>"
        )
        self.assertTrue(amazon_scraper._resposta_eh_bloqueio_amazon(200, html_interstitial_continuar))
        self.assertTrue(amazon_scraper._resposta_eh_bloqueio_amazon(200, html_interstitial_botao))

        # 4) CAPTCHA explícito sem data-asin válido mesmo acima de 80 KB
        html_captcha_grande = (
            "<html><title>Amazon.com.br</title><body>"
            '<form action="/errors/validateCaptcha">Digite os caracteres</form>'
            f"{' ' * 90_000}</body></html>"
        )
        self.assertTrue(amazon_scraper._resposta_eh_bloqueio_amazon(200, html_captcha_grande))

        # 5) Status HTTP de bloqueio sempre retorna True; 200 com HTML vazio/None retorna False
        for status in (403, 406, 429, 503):
            self.assertTrue(amazon_scraper._resposta_eh_bloqueio_amazon(status, html_real_com_cards))
        self.assertFalse(amazon_scraper._resposta_eh_bloqueio_amazon(200, ""))
        self.assertFalse(amazon_scraper._resposta_eh_bloqueio_amazon(200, None))

    def test_coleta_amazon_450kb_com_continuar_comprando_nao_dispara_circuit_breaker(self):
        padding_450kb = "<!-- catalogo -->" * 27_000
        html_games = (
            "<html><head><title>Amazon.com.br Mais Vendidos: Games e Consoles</title></head><body>"
            '<div data-asin="B0FPGF9J2J"><a href="/PlayStation-5/dp/B0FPGF9J2J">'
            '<img alt="PlayStation 5 Slim Digital 825GB" '
            'src="https://images-na.ssl-images-amazon.com/images/I/ps5._AC_UL900_SR900,600_.jpg" />'
            "</a><span>R$ 3.499,90</span></div>"
            "<button>Continuar comprando</button>"
            f"{padding_450kb}</body></html>"
        )
        html_sem_cards = (
            "<html><head><title>Amazon.com.br Mais Vendidos: Computadores</title></head><body>"
            "<button>Continuar comprando</button><script>/* akamai */</script>"
            f"{padding_450kb}</body></html>"
        )

        resp_games = MagicMock(status_code=200, text=html_games)
        resp_comp = MagicMock(status_code=200, text=html_sem_cards)
        http_get = MagicMock(side_effect=[resp_games, resp_comp])
        diag_fn = MagicMock()

        itens, stats = amazon_scraper.coletar_catalogo_amazon(
            rotas=[
                ("https://www.amazon.com.br/gp/bestsellers/videogames", "Games"),
                ("https://www.amazon.com.br/gp/bestsellers/computers", "Informática"),
            ],
            tag="rdsmelobsb-20",
            http_get=http_get,
            max_rotas=2,
            max_bloqueios=2,
            pausa_segundos=0,
            diagnosticar_fn=diag_fn,
        )
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0]["sku"], "AMZ_B0FPGF9J2J")
        self.assertEqual(stats["bloqueios_waf"], 0)
        self.assertEqual(stats["rotas_sem_itens"], 1)
        self.assertFalse(stats["circuit_breaker_ativado"])
        diag_fn.assert_not_called()

        # Interstitial real curto (2x seguidas) deve seguir acionando o Circuit Breaker
        resp_interstitial = MagicMock(
            status_code=200,
            text='<html><title>Amazon.com.br</title><body><div data-asin=""></div>Continuar comprando</body></html>',
        )
        itens_bloq, stats_bloq = amazon_scraper.coletar_catalogo_amazon(
            rotas=[
                ("https://www.amazon.com.br/gp/bestsellers/videogames", "Games"),
                ("https://www.amazon.com.br/gp/bestsellers/computers", "Informática"),
                ("https://www.amazon.com.br/gp/bestsellers/electronics", "Áudio & Geek"),
            ],
            http_get=MagicMock(return_value=resp_interstitial),
            max_rotas=3,
            max_bloqueios=2,
            pausa_segundos=0,
        )
        self.assertEqual(itens_bloq, [])
        self.assertEqual(stats_bloq["bloqueios_waf"], 2)
        self.assertTrue(stats_bloq["circuit_breaker_ativado"])
```

- [ ] **Step 2: Rodar o teste e confirmar a falha esperada (RED)**

Run: `python -m unittest tests.test_amazon_scraper -v`
Expected: `FAIL` nos dois novos testes porque `_resposta_eh_bloqueio_amazon` retorna `True` para páginas de ~450 KB contendo `"Continuar comprando"`, disparando o Circuit Breaker com `bloqueios_waf == 2` e `itens == []`.

- [ ] **Step 3: Atualizar constantes e `_resposta_eh_bloqueio_amazon` em `amazon_scraper.py`**

Em `amazon_scraper.py`:
- Manter em `_INDICADORES_CAPTCHA_AMAZON` apenas os indicadores explícitos de CAPTCHA/bot check:
  `("validatecaptcha", "type the characters you see in this image", "enter the characters you see below", "api-services-support@amazon.com", "robot check", "digite os caracteres")`.
- Criar `_INDICADORES_INTERSTITIAL_AMAZON`:
  `("sorry! something went wrong", "clique no botão abaixo para continuar", "clique no botao abaixo para continuar", "continuar comprando")`.
- Definir `_MAX_BYTES_INTERSTITIAL_AMAZON = 80_000` e `_RE_DATA_ASIN_CARD = re.compile(r'data-asin\s*=\s*["\'][A-Z0-9]{10}["\']', re.IGNORECASE)`.
- Atualizar `_resposta_eh_bloqueio_amazon(status_code, html_content) -> bool`:
  1. Se `status_code in (403, 406, 429, 503)` → retorna `True`.
  2. Converter `html_content` com `html_s = str(html_content or "")`; se vazio → retorna `False`.
  3. Se `_RE_DATA_ASIN_CARD.search(html_s)` encontrar um card ASIN válido → retorna `False`.
  4. Se algum termo de `_INDICADORES_CAPTCHA_AMAZON` estiver em `html_s.lower()` → retorna `True`.
  5. Se `len(html_s.encode("utf-8", errors="ignore")) <= _MAX_BYTES_INTERSTITIAL_AMAZON` e algum termo de `_INDICADORES_INTERSTITIAL_AMAZON` estiver em `html_s.lower()` → retorna `True`.
  6. Caso contrário → retorna `False`.

- [ ] **Step 4: Rodar os testes da Amazon e confirmar aprovação (GREEN)**

Run: `python -m unittest tests.test_amazon_scraper -v`
Expected: `OK` em todos os testes de `TestAmazonScraper` (incluindo os 2 novos testes de regressão).

- [ ] **Step 5: Rodar a suíte completa de testes do projeto**

Run: `python -m unittest discover -s tests -v`
Expected: 100% dos testes aprovados (`OK`) sem regressões.

- [ ] **Step 6: Commit local (sem push remoto)**

```bash
git add amazon_scraper.py tests/test_amazon_scraper.py docs/superpowers/plans/2026-12-02-fix-amazon-captcha-false-positive.md
git commit -m "fix(amazon): evita falso positivo de captcha em paginas reais de catalogo"
```

Informar ao usuário para executar `git push origin main` manualmente no terminal.
