import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import dashboard_generator  # noqa: E402
import magalu_scrapper  # noqa: E402
import storage_db  # noqa: E402


class TestCestaMidiaFisica(unittest.TestCase):
    def test_eh_jogo_midia_fisica_positivos_e_exclusoes(self):
        positivos = [
            {"nome_produto": "The Last of Us Part II Remastered para PS5 - Naughty Dog", "categoria": "Games"},
            {"nome_produto": "Jogo Red Dead Redemption 2 Ps4 Fisico", "categoria": "Games & Tech"},
            {"nome_produto": "Jogo EA Sports FC 27 PS5", "categoria": "Games & Tech"},
            {"nome_produto": "Disney Infinity: Super-heróis Da Marvel (2.0) Ps3", "categoria": "Games & Tech"},
            {"nome_produto": "Octopath Traveler I E Ii Bundle Físico Para Switch 2", "categoria": "Games & Tech"},
            {"nome_produto": "Grand Theft Auto Vi - Playstation 5 (físico) Code In Box", "categoria": "Games & Tech"},
            {"nome_produto": "GTA 6 Standard Xbox Series S/X", "categoria": "Games & Tech"},
            {"nome_produto": "Madden NFL 20 para PS4", "categoria": "Games"},
            {"nome_produto": "Zelda Ocarina of Time", "categoria": "Games & Tech"},
            {"nome_produto": "Tony Hawk's Pro Skater 1+2 PS5", "categoria": "Games"},
        ]
        for item in positivos:
            self.assertTrue(
                magalu_scrapper.eh_jogo_midia_fisica(item),
                f"Deveria identificar como jogo mídia física: {item['nome_produto']}",
            )

        negativos = [
            {"nome_produto": "Controle DualSense PS5 Midnight", "categoria": "Games"},
            {"nome_produto": "DualShock 4 Preto", "categoria": "Games"},
            {"nome_produto": "Headset Gamer HyperX Xbox", "categoria": "Áudio"},
            {"nome_produto": "Console PlayStation 5 Slim 1TB", "categoria": "Games"},
            {"nome_produto": "PlayStation 5 Pro 2TB", "categoria": "Games"},
            {"nome_produto": "Nintendo Switch OLED", "categoria": "Games"},
            {"nome_produto": "Action Figure Mulher-Maravilha McFarlane", "categoria": "Games"},
            {"nome_produto": "SSD NVMe 1TB PS5", "categoria": "Informática"},
            {"nome_produto": "Gift Card PlayStation Store R$ 300", "categoria": "Games"},
            {"nome_produto": "Mouse Gamer Logitech G305", "categoria": "Informática"},
        ]
        for item in negativos:
            self.assertFalse(
                magalu_scrapper.eh_jogo_midia_fisica(item),
                f"Não deveria identificar como jogo mídia física: {item['nome_produto']}",
            )

    def test_eh_pauta_quente_game(self):
        self.assertTrue(
            magalu_scrapper.eh_pauta_quente_game("Grand Theft Auto Vi - Playstation 5 (físico) Code In Box")
        )
        self.assertTrue(magalu_scrapper.eh_pauta_quente_game("GTA 6 Standard Xbox Series"))
        self.assertFalse(magalu_scrapper.eh_pauta_quente_game("GTA V Premium Edition PS4"))
        self.assertFalse(magalu_scrapper.eh_pauta_quente_game("Jogo EA Sports FC 27 PS5"))
        self.assertFalse(magalu_scrapper.eh_pauta_quente_game("Caneca GTA 6 Personalizada"))

        with patch.dict(os.environ, {"PAUTAS_QUENTES_GAMES": "The Witcher 4, Elder Scrolls VI"}):
            self.assertTrue(magalu_scrapper.eh_pauta_quente_game("Jogo The Witcher 4 PS5"))
            self.assertTrue(magalu_scrapper.eh_pauta_quente_game("Elder Scrolls VI Xbox Series"))

    def test_aplicar_filtro_cesta_ofertas_lista_e_dataframe(self):
        itens = [
            {"sku": "J1", "nome_produto": "Jogo EA Sports FC 27 PS5", "categoria": "Games", "preco_atual": 307.70, "percentual_desconto": 20.0},
            {"sku": "J2", "nome_produto": "Disney Infinity: Super-heróis Da Marvel (2.0) Ps3", "categoria": "Games", "preco_atual": 954.99, "percentual_desconto": 13.34},
            {"sku": "J3", "nome_produto": "Octopath Traveler I E Ii Bundle Físico Para Switch 2", "categoria": "Games", "preco_atual": 499.99, "percentual_desconto": 25.0},
            {"sku": "J4", "nome_produto": "The Last of Us Part II Remastered para PS5 - Naughty Dog", "categoria": "Games", "preco_atual": 165.56, "percentual_desconto": 33.75},
            {"sku": "J5", "nome_produto": "Jogo EA Sports FC 27 PS5", "categoria": "Games", "preco_atual": 249.90, "percentual_desconto": 14.0},
            {"sku": "J6", "nome_produto": "Madden NFL 20 para PS4", "categoria": "Games", "preco_atual": 78.28, "percentual_desconto": 68.68},
            {"sku": "GTA1", "nome_produto": "GTA 6 Standard Xbox Series", "categoria": "Games & Tech", "preco_atual": 360.00, "percentual_desconto": 0.0, "queda_real_percent": 0.0},
            {"sku": "GTA2", "nome_produto": "Grand Theft Auto Vi - Playstation 5 (físico) Code In Box", "categoria": "Games & Tech", "preco_atual": 489.99, "menor_preco_historico": True, "percentual_desconto": 0.0},
            {"sku": "P1", "nome_produto": "Controle DualSense PS5", "categoria": "Games", "preco_atual": 349.90, "percentual_desconto": 15.0},
            {"sku": "P2", "nome_produto": "JBL Quantum 100M2 Headset Gamer", "categoria": "Informática", "preco_atual": 152.61, "percentual_desconto": 0.0, "queda_real_percent": 3.1},
            {"sku": "P3", "nome_produto": "Monitor Gamer 27", "categoria": "Informática", "preco_atual": 1200.00, "percentual_desconto": 6.0, "queda_real_percent": 6.0},
        ]

        filtrados_lista = magalu_scrapper.aplicar_filtro_cesta_ofertas(itens)
        skus_lista = {x["sku"] for x in filtrados_lista}
        self.assertEqual(skus_lista, {"J4", "J5", "J6", "GTA1", "GTA2", "P1"})

        df_filtrados = magalu_scrapper.aplicar_filtro_cesta_ofertas(pd.DataFrame(itens))
        self.assertEqual(set(df_filtrados["sku"].tolist()), {"J4", "J5", "J6", "GTA1", "GTA2", "P1"})

    def test_ranking_faixa_nobre_midia_fisica_e_fallback(self):
        jogo_nobre = {
            "sku": "J_NOBRE",
            "nome_produto": "Jogo Red Dead Redemption 2 Ps4 Fisico",
            "categoria": "Games",
            "loja": "Mercado Livre",
            "preco_atual": 169.90,
            "percentual_desconto": 25.0,
            "queda_real_percent": 0.0,
            "lucro_estimado_reais": 11.0,
            "url_afiliado": "https://www.mercadolivre.com.br/p/MLB1",
        }
        jogo_barato = dict(
            jogo_nobre,
            sku="J_BARATO",
            nome_produto="Jogo Lego Ps4 Fisico",
            preco_atual=65.00,
            lucro_estimado_reais=4.2,
        )
        item_caro = {
            "sku": "CARO_1",
            "nome_produto": "Monitor Gamer Ultrawide 34",
            "categoria": "Informática",
            "loja": "Mercado Livre",
            "preco_atual": 1800.00,
            "percentual_desconto": 20.0,
            "queda_real_percent": 0.0,
            "lucro_estimado_reais": 90.0,
            "url_afiliado": "https://www.mercadolivre.com.br/p/MLB2",
        }
        jogo_nobre_20 = dict(jogo_nobre, preco_atual=179.90, percentual_desconto=20.0, lucro_estimado_reais=11.7)
        gta_vi = {
            "sku": "GTA_6",
            "nome_produto": "Grand Theft Auto Vi - Playstation 5 (físico) Code In Box",
            "categoria": "Games & Tech",
            "loja": "Mercado Livre",
            "preco_atual": 489.99,
            "percentual_desconto": 0.0,
            "queda_real_percent": 0.0,
            "lucro_estimado_reais": 25.0,
            "url_afiliado": "https://www.mercadolivre.com.br/p/MLB3",
        }
        jogo_caro_comum = {
            "sku": "J_CARO",
            "nome_produto": "Jogo Onimusha Way of the Sword PS5",
            "categoria": "Games",
            "loja": "Mercado Livre",
            "preco_atual": 316.11,
            "percentual_desconto": 20.0,
            "queda_real_percent": 0.0,
            "lucro_estimado_reais": 20.0,
            "url_afiliado": "https://www.mercadolivre.com.br/p/MLB4",
        }

        s_nobre = magalu_scrapper.calcular_score_qualidade_item(
            False, 0.0, 25.0, 11.0, 169.90, nome_produto=jogo_nobre["nome_produto"], categoria="Games"
        )
        s_barato = magalu_scrapper.calcular_score_qualidade_item(
            False, 0.0, 25.0, 4.2, 65.00, nome_produto=jogo_barato["nome_produto"], categoria="Games"
        )
        self.assertGreater(s_nobre, s_barato)

        s_nobre_20 = magalu_scrapper.calcular_score_qualidade_item(
            False, 0.0, 20.0, 11.7, 179.90, nome_produto=jogo_nobre_20["nome_produto"], categoria="Games"
        )
        s_caro_20 = magalu_scrapper.calcular_score_qualidade_item(
            False, 0.0, 20.0, 90.0, 1800.00, nome_produto=item_caro["nome_produto"], categoria="Informática"
        )
        self.assertGreater(s_nobre_20, s_caro_20)

        s_gta = magalu_scrapper.calcular_score_distribuicao(gta_vi, perfil="telegram")
        s_jogo_caro = magalu_scrapper.calcular_score_distribuicao(jogo_caro_comum, perfil="telegram")
        self.assertGreater(s_gta, s_jogo_caro)
        self.assertGreater(s_gta, 200.0)

        fb = magalu_scrapper.gerar_oportunidades_fallback([jogo_caro_comum, gta_vi, jogo_nobre], qtd_ml=5, qtd_magalu=0)
        skus_fb = {op["sku_selecionado"] for op in fb}
        self.assertNotIn("J_CARO", skus_fb)
        self.assertIn("GTA_6", skus_fb)
        self.assertIn("J_NOBRE", skus_fb)

    def test_main_grava_historico_completo_mas_filtra_cesta_antes_da_ia(self):
        produtos_ml = [
            {
                "sku": "ML_ONIMUSHA",
                "nome_produto": "Jogo Onimusha Way of the Sword PS5",
                "loja": "Mercado Livre",
                "categoria": "Games",
                "preco_atual": 316.11,
                "preco_antigo": 399.90,
                "percentual_desconto": 20.95,
                "comissao_percent": 6.5,
                "lucro_estimado_reais": 20.55,
                "imagem_url": "",
                "url_afiliado": "https://www.mercadolivre.com.br/p/MLB10?matt_tool=61727000&matt_word=rafaelmelo825",
            },
            {
                "sku": "ML_TLOU2",
                "nome_produto": "The Last of Us Part II Remastered para PS5 - Naughty Dog",
                "loja": "Mercado Livre",
                "categoria": "Games",
                "preco_atual": 165.56,
                "preco_antigo": 236.50,
                "percentual_desconto": 30.0,
                "comissao_percent": 6.5,
                "lucro_estimado_reais": 10.76,
                "imagem_url": "",
                "url_afiliado": "https://www.mercadolivre.com.br/p/MLB11?matt_tool=61727000&matt_word=rafaelmelo825",
            },
            {
                "sku": "ML_GTA6",
                "nome_produto": "Grand Theft Auto Vi - Playstation 5 (físico) Code In Box",
                "loja": "Mercado Livre",
                "categoria": "Games & Tech",
                "preco_atual": 489.99,
                "preco_antigo": 489.99,
                "percentual_desconto": 0.0,
                "comissao_percent": 6.5,
                "lucro_estimado_reais": 31.85,
                "imagem_url": "",
                "url_afiliado": "https://www.mercadolivre.com.br/p/MLB12?matt_tool=61727000&matt_word=rafaelmelo825",
            },
            {
                "sku": "ML_JBL",
                "nome_produto": "JBL Quantum 100M2 Fone de Ouvido Gamer",
                "loja": "Mercado Livre",
                "categoria": "Informática",
                "preco_atual": 152.61,
                "preco_antigo": 152.61,
                "percentual_desconto": 0.0,
                "comissao_percent": 7.0,
                "lucro_estimado_reais": 10.68,
                "imagem_url": "",
                "url_afiliado": "https://www.mercadolivre.com.br/p/MLB13?matt_tool=61727000&matt_word=rafaelmelo825",
            },
        ]
        skus_enviados_ia = []

        def fake_gemini(dados_json, **kwargs):
            itens = json.loads(dados_json)
            skus_enviados_ia.extend(it["sku"] for it in itens)
            return json.dumps([{"sku_selecionado": it["sku"], "copy_venda": {"corpo": "Confira no setup."}} for it in itens])

        with tempfile.TemporaryDirectory() as tmp:
            cwd_ant = os.getcwd()
            os.chdir(tmp)
            try:
                Path("docs").mkdir(exist_ok=True)
                with patch.dict(os.environ, {}, clear=True), \
                     patch.object(magalu_scrapper, "configurar_gemini", return_value=True), \
                     patch.object(magalu_scrapper.time, "sleep", return_value=None), \
                     patch.object(magalu_scrapper, "extrair_dados_magalu_live", return_value=(pd.DataFrame(), None)), \
                     patch.object(
                         magalu_scrapper,
                         "coletar_catalogo_mercadolivre",
                         return_value=(produtos_ml, {"social": 4, "www_catalogo": 0, "lista": 0, "circuit_breaker_ativado": False}),
                     ), \
                     patch.object(magalu_scrapper, "gemini_fx", side_effect=fake_gemini), \
                     patch.object(magalu_scrapper, "enviar_email_oportunidades", Mock()), \
                     patch.object(magalu_scrapper, "_executar_editorial_isolado", Mock()), \
                     patch.object(dashboard_generator, "obter_membros_telegram", Mock(return_value=0)), \
                     patch.object(dashboard_generator, "obter_metricas_facebook_page", Mock(return_value={})), \
                     patch.object(dashboard_generator, "registrar_metricas_execucao", Mock(return_value=[])), \
                     patch.object(dashboard_generator, "gerar_dashboard_html", Mock()):
                    magalu_scrapper.main([])

                self.assertEqual(set(skus_enviados_ia), {"ML_TLOU2", "ML_GTA6"})
                vitrine = json.loads(Path("docs/ofertas.json").read_text(encoding="utf-8"))
                skus_vitrine = {o["id"] for o in vitrine["ofertas"]}
                self.assertEqual(skus_vitrine, {"ML_TLOU2", "ML_GTA6"})

                conn = storage_db.conectar_db()
                try:
                    rows = conn.execute("SELECT DISTINCT sku FROM historico_precos").fetchall()
                    skus_db = {r[0] for r in rows}
                finally:
                    conn.close()
                self.assertEqual(skus_db, {"ML_ONIMUSHA", "ML_TLOU2", "ML_GTA6", "ML_JBL"})
            finally:
                os.chdir(cwd_ant)


if __name__ == "__main__":
    unittest.main()
