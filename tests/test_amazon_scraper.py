import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import amazon_scraper
import dashboard_generator
import magalu_scrapper
import media_generator


class TestAmazonScraper(unittest.TestCase):
    def test_extracao_asin_e_link_afiliado_sobrescreve_tag_alheia(self):
        url_usuario = (
            "https://www.amazon.com.br/CHAMTON-habilidade-Brinquedo-coordena%C3%A7%C3%A3o-"
            "adolescentes/dp/B0HC8SHWS3?tag=rdsmelobsb-20&linkCode=as4&ref_=onb_gen_lnk"
        )
        self.assertEqual(amazon_scraper.extrair_asin_amazon(url_usuario), "B0HC8SHWS3")
        self.assertEqual(
            amazon_scraper.converter_link_afiliado_amazon(url_usuario, tag="rdsmelobsb-20"),
            "https://www.amazon.com.br/dp/B0HC8SHWS3?tag=rdsmelobsb-20",
        )

        url_terceiro = "https://www.amazon.com.br/gp/product/B09V3KXJPB?tag=terceiro-20&ref=abc"
        self.assertEqual(
            amazon_scraper.converter_link_afiliado_amazon(url_terceiro, tag="rdsmelobsb-20"),
            "https://www.amazon.com.br/dp/B09V3KXJPB?tag=rdsmelobsb-20",
        )

        self.assertEqual(
            amazon_scraper.converter_link_afiliado_amazon("B08N5WRWNW", tag="rdsmelobsb-20"),
            "https://www.amazon.com.br/dp/B08N5WRWNW?tag=rdsmelobsb-20",
        )
        self.assertEqual(
            amazon_scraper.converter_link_afiliado_amazon("https://www.amazon.com.br/gp/bestsellers/videogames"),
            "",
        )

    def test_parser_html_amazon_extrai_gamer_normaliza_imagem_e_filtra_banidos(self):
        html_fixture = """
        <html><body>
          <div id="gridItemRoot">
            <div data-asin="B09V3KXJPB" class="zg-grid-general-faceout">
              <a class="a-link-normal" href="/Headset-Gamer-HyperX/dp/B09V3KXJPB/ref=zg_bs_1">
                <img alt="Headset Gamer HyperX Cloud Alpha Sem Fio"
                     src="https://m.media-amazon.com/images/I/61abc123._AC_UL320_.jpg" />
                <div class="_cDEzb_p13n-sc-css-line-clamp-3_g3dy1">Headset Gamer HyperX Cloud Alpha Sem Fio</div>
              </a>
              <span class="_cDEzb_p13n-sc-price_3mJ9Z">R$ 1.299,90</span>
            </div>
          </div>
          <div id="gridItemRoot">
            <div data-asin="B07FRALDA1" class="zg-grid-general-faceout">
              <a class="a-link-normal" href="/Fralda-Pampers/dp/B07FRALDA1/ref=zg_bs_2">
                <img alt="Fralda Pampers Confort Sec G 60 unidades"
                     src="https://m.media-amazon.com/images/I/51fralda._AC_UL320_.jpg" />
                <div>Fralda Pampers Confort Sec G 60 unidades</div>
              </a>
              <span class="p13n-sc-price">R$ 89,90</span>
            </div>
          </div>
        </body></html>
        """
        itens = amazon_scraper.parsear_html_amazon_catalogo(
            html_fixture, categoria_padrao="Games", tag="rdsmelobsb-20"
        )
        self.assertEqual(len(itens), 1)
        item = itens[0]
        self.assertEqual(item["sku"], "AMZ_B09V3KXJPB")
        self.assertEqual(item["loja"], "Amazon Brasil")
        self.assertEqual(item["preco_atual"], 1299.9)
        self.assertEqual(
            item["url_afiliado"],
            "https://www.amazon.com.br/dp/B09V3KXJPB?tag=rdsmelobsb-20",
        )
        self.assertIn("_AC_SL1000_.jpg", item["imagem_url"])
        self.assertGreater(item["comissao_percent"], 0)
        self.assertGreater(item["lucro_estimado_reais"], 0)

    def test_parser_html_amazon_extrai_imagem_hd_images_na_e_data_a_dynamic_image(self):
        html_real = """
        <html><body>
          <div data-asin="B0FPGF9J2J" class="_cDEzb_iveVideoWrapper_JJ34T">
            <a class="a-link-normal" href="/PlayStation-5-Slim-Digital/dp/B0FPGF9J2J/ref=zg_bs_1">
              <img
                alt="PlayStation 5 Slim Digital 825GB"
                src="https://images-na.ssl-images-amazon.com/images/I/71WCygaQDAL._AC_UL900_SR900,600_.jpg"
                data-a-dynamic-image='{"https://images-na.ssl-images-amazon.com/images/I/71WCygaQDAL._AC_UL300_SR300,200_.jpg":[300,200],"https://images-na.ssl-images-amazon.com/images/I/71WCygaQDAL._AC_UL600_SR600,400_.jpg":[600,400],"https://images-na.ssl-images-amazon.com/images/I/71WCygaQDAL._AC_UL900_SR900,600_.jpg":[900,600]}'
              />
            </a>
            <span class="p13n-sc-price">R$ 3.499,90</span>
          </div>
          <div data-asin="B0FY6X2XXY" class="_cDEzb_iveVideoWrapper_JJ34T">
            <a class="a-link-normal" href="/Controle-DualSense/dp/B0FY6X2XXY/ref=zg_bs_2">
              <img
                alt="Controle sem fio PlayStation DualSense Branco"
                src="https://images-na.ssl-images-amazon.com/images/I/51zRVFcqMLL._AC_UL900_SR900,600_.jpg"
                data-a-dynamic-image="{json_quebrado"
              />
            </a>
            <span class="p13n-sc-price">R$ 399,90</span>
          </div>
        </body></html>
        """
        itens = amazon_scraper.parsear_html_amazon_catalogo(
            html_real, categoria_padrao="Games", tag="rdsmelobsb-20"
        )
        self.assertEqual(len(itens), 2)
        self.assertEqual(
            itens[0]["imagem_url"],
            "https://images-na.ssl-images-amazon.com/images/I/71WCygaQDAL._AC_UL900_SR900,600_.jpg",
        )
        self.assertEqual(
            itens[1]["imagem_url"],
            "https://images-na.ssl-images-amazon.com/images/I/51zRVFcqMLL._AC_UL900_SR900,600_.jpg",
        )

    def test_circuit_breaker_em_captcha_503_sem_bypass(self):
        resp_bloqueio = MagicMock()
        resp_bloqueio.status_code = 503
        resp_bloqueio.text = (
            "<html><title>Amazon.com.br</title>"
            "<body>Enter the characters you see below /errors/validateCaptcha</body></html>"
        )
        http_get = MagicMock(return_value=resp_bloqueio)

        rotas = [
            ("https://www.amazon.com.br/gp/bestsellers/videogames", "Games"),
            ("https://www.amazon.com.br/gp/bestsellers/computers", "Informática"),
            ("https://www.amazon.com.br/gp/bestsellers/electronics", "Áudio & Geek"),
        ]
        itens, stats = amazon_scraper.coletar_catalogo_amazon(
            rotas=rotas,
            tag="rdsmelobsb-20",
            http_get=http_get,
            max_rotas=3,
            max_bloqueios=2,
            pausa_segundos=0,
        )
        self.assertEqual(itens, [])
        self.assertTrue(stats["circuit_breaker_ativado"])
        self.assertEqual(http_get.call_count, 2)

    def test_cotas_multiloja_3_lojas_e_fallback_15_5(self):
        c_3 = magalu_scrapper.calcular_cotas_multiloja(
            {"Mercado Livre": 30, "Magalu": 15, "Amazon Brasil": 15}, total=20
        )
        self.assertEqual(c_3, {"Mercado Livre": 10, "Magalu": 5, "Amazon Brasil": 5})

        c_2 = magalu_scrapper.calcular_cotas_multiloja(
            {"Mercado Livre": 30, "Magalu": 15, "Amazon Brasil": 0}, total=20
        )
        self.assertEqual(c_2, {"Mercado Livre": 15, "Magalu": 5, "Amazon Brasil": 0})

        c_escassa = magalu_scrapper.calcular_cotas_multiloja(
            {"Mercado Livre": 30, "Magalu": 15, "Amazon Brasil": 2}, total=20
        )
        self.assertEqual(c_escassa["Amazon Brasil"], 2)
        self.assertEqual(sum(c_escassa.values()), 20)

    def test_fallback_e_prompt_gemini_incluem_amazon(self):
        candidatas = [
            {
                "sku": f"ML_{i}",
                "nome_produto": f"Mouse Gamer ML Modelo {i}",
                "loja": "Mercado Livre",
                "categoria": "Informática",
                "preco_atual": 150.0 + i,
                "preco_antigo": 220.0 + i,
                "percentual_desconto": 25.0,
                "lucro_estimado_reais": 15.0,
                "url_afiliado": f"https://www.mercadolivre.com.br/p/MLB{i}?matt_tool=61727000&matt_word=rafaelmelo825",
            }
            for i in range(6)
        ] + [
            {
                "sku": f"MAGALU_{i}",
                "nome_produto": f"Teclado Mecanico Magalu Modelo {i}",
                "loja": "Magalu",
                "categoria": "Informática",
                "preco_atual": 200.0 + i,
                "preco_antigo": 290.0 + i,
                "percentual_desconto": 22.0,
                "lucro_estimado_reais": 14.0,
                "url_afiliado": f"https://www.magazinevoce.com.br/magazinedealz/p/{i}/",
            }
            for i in range(4)
        ] + [
            {
                "sku": f"AMZ_B00000000{i}",
                "nome_produto": f"Headset Gamer Amazon Modelo {i}",
                "loja": "Amazon Brasil",
                "categoria": "Games",
                "preco_atual": 250.0 + i,
                "preco_antigo": 350.0 + i,
                "percentual_desconto": 28.0,
                "lucro_estimado_reais": 22.0,
                "url_afiliado": f"https://www.amazon.com.br/dp/B00000000{i}?tag=rdsmelobsb-20",
            }
            for i in range(4)
        ]

        cotas = {"Mercado Livre": 4, "Magalu": 2, "Amazon Brasil": 3}
        prompt = magalu_scrapper.montar_prompt_usuario_gemini(candidatas, cotas_alvo=cotas)
        self.assertIn("Amazon Brasil", prompt)

        ops = magalu_scrapper.gerar_oportunidades_fallback(candidatas, cotas_alvo=cotas)
        self.assertEqual(len(ops), 9)
        lojas = {op["loja"] for op in ops}
        self.assertEqual(lojas, {"Mercado Livre", "Magalu", "Amazon Brasil"})
        self.assertEqual(sum(1 for op in ops if op["loja"] == "Amazon Brasil"), 3)

    def test_badges_telegram_e_facebook_amazon(self):
        op_amz = {
            "sku_selecionado": "AMZ_B0HC8SHWS3",
            "nome_produto": "Controle DualSense PS5",
            "loja": "Amazon Brasil",
            "preco_atual": 349.9,
            "percentual_desconto": 20.0,
            "url_afiliado": "https://www.amazon.com.br/dp/B0HC8SHWS3?tag=rdsmelobsb-20",
            "copy_venda": {
                "titulo": "Controle DualSense PS5",
                "corpo": "Oferta verificada no radar.",
                "cta": "Garanta agora!",
            },
        }
        ident = magalu_scrapper._resolver_identidade_loja(op_amz)
        self.assertEqual(ident["loja"], "Amazon Brasil")
        self.assertIn("AMAZON BR", ident["badge_tg"])
        self.assertIn("AMAZON", ident["btn_tg"])
        self.assertEqual(ident["badge_fb"], "🟠 [AMAZON BR]")

        texto_fb = magalu_scrapper.formatar_texto_facebook(op_amz, preco_antigo=439.9)
        self.assertIn("🟠 [AMAZON BR]", texto_fb)
        self.assertNotIn("https://", texto_fb)

    def test_media_tema_amazon_e_geracao_card_pillow_9x16(self):
        op_amz = {
            "sku_selecionado": "AMZ_B0HC8SHWS3",
            "nome_produto": "Controle DualSense PS5",
            "loja": "Amazon Brasil",
            "preco_atual": 349.9,
            "percentual_desconto": 20.0,
            "url_afiliado": "https://www.amazon.com.br/dp/B0HC8SHWS3?tag=rdsmelobsb-20",
        }
        tema = media_generator._resolver_tema_loja(op_amz)
        self.assertEqual(tema["label"], "AMAZON BRASIL")
        self.assertEqual(tema["store_bg_hex"], "#FF9900")
        self.assertEqual(tema["accent_hex"], "#FF9900")

        with tempfile.TemporaryDirectory() as tmp:
            card_path = os.path.join(tmp, "story_amazon.jpg")
            gerado = media_generator.gerar_card_vertical_9x16(
                op_amz, img_bytes=None, preco_antigo=439.9, modo="story", arquivo_saida=card_path
            )
            self.assertTrue(os.path.exists(gerado))
            from PIL import Image
            with Image.open(gerado) as im:
                self.assertEqual(im.size, (1080, 1920))

    def test_dashboard_retrocompativel_com_amazon(self):
        with tempfile.TemporaryDirectory() as tmp:
            hist_path = os.path.join(tmp, "historico_metricas.json")
            html_path = os.path.join(tmp, "dashboard_acompanhamento.html")
            # Registro legado sem raspados_amazon
            with open(hist_path, "w", encoding="utf-8") as f:
                f.write('[{"timestamp":"2026-05-01 10:00","raspados_ml":20,"raspados_magalu":10,"postados_telegram":10,"status":"OK"}]')

            hist = dashboard_generator.registrar_metricas_execucao(
                raspados_ml=15,
                raspados_magalu=8,
                raspados_amazon=14,
                postados_telegram=10,
                caminho=hist_path,
            )
            self.assertEqual(hist[-1]["raspados_amazon"], 14)
            dashboard_generator.gerar_dashboard_html(hist, html_path)
            conteudo = Path(html_path).read_text(encoding="utf-8")
            self.assertIn("Amazon Brasil", conteudo)
            self.assertIn("badge-amazon", conteudo)

    def test_workflow_expoe_amazon_e_mantem_x_threads_desligados(self):
        wf_path = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "alpha-profit-bot.yml"
        conteudo = wf_path.read_text(encoding="utf-8")
        self.assertIn("AMAZON_ENABLED:", conteudo)
        self.assertIn("AMAZON_ASSOCIATE_TAG:", conteudo)
        self.assertIn("X_ENABLED: 'false'", conteudo)
        self.assertIn("THREADS_ENABLED: 'false'", conteudo)

    def test_hardening_precos_fragmentados_ignora_parcela_e_diagnostico_vazio(self):
        html_spans = """
        <html><body>
          <div data-asin="B0SPANS123" class="zg-grid-general-faceout">
            <a class="a-link-normal" href="/SSD-NVMe-1TB/dp/B0SPANS123">
              <img alt="SSD NVMe 1TB Kingston NV3" src="https://m.media-amazon.com/images/I/51ssd._AC_UL320_.jpg" />
            </a>
            <span>R$</span><span>429</span><span>,</span><span>90</span>
            <span>em até 10x de R$ 42,99 sem juros</span>
          </div>
        </body></html>
        """
        itens = amazon_scraper.parsear_html_amazon_catalogo(
            html_spans, categoria_padrao="Informática", tag="rdsmelobsb-20"
        )
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0]["preco_atual"], 429.9)

        self.assertTrue(
            amazon_scraper._resposta_eh_bloqueio_amazon(200, "<html><body>Digite os caracteres abaixo</body></html>")
        )

        resp_vazio = MagicMock()
        resp_vazio.status_code = 200
        resp_vazio.text = "<html><title>Amazon.com.br: Games</title><body>Sem cards</body></html>"
        _, stats = amazon_scraper.coletar_catalogo_amazon(
            rotas=[("https://www.amazon.com.br/gp/bestsellers/videogames", "Games")],
            http_get=MagicMock(return_value=resp_vazio),
            pausa_segundos=0,
        )
        self.assertEqual(stats.get("rotas_sem_itens"), 1)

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

    def test_rotas_padrao_cobrem_os_tres_mais_vendidos_em_ordem_variada(self):
        resp = MagicMock(status_code=200, text="<html></html>")
        ordens = set()
        for _ in range(60):
            http_get = MagicMock(return_value=resp)
            amazon_scraper.coletar_catalogo_amazon(http_get=http_get, pausa_segundos=0)
            urls = tuple(c.args[0] for c in http_get.call_args_list)
            self.assertEqual(
                {u.split("/gp/")[1] for u in urls},
                {"bestsellers/videogames", "bestsellers/computers", "bestsellers/electronics"},
            )
            self.assertEqual(len(urls), 3)
            ordens.add(urls)
        self.assertGreater(len(ordens), 1)


if __name__ == "__main__":
    unittest.main()
