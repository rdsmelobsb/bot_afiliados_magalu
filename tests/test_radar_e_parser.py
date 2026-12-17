import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import magalu_scrapper  # noqa: E402
import storage_db  # noqa: E402


class TestRadar180dEParserGemini(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "radar_test.db")
        self.conn = storage_db.conectar_db(self.db_path)
        storage_db.inicializar_db(self.conn)

    def tearDown(self):
        try:
            self.conn.close()
        except Exception:
            pass
        self.tmp_dir.cleanup()

    def test_radar_bloqueia_selo_com_menos_de_5_dias(self):
        # 4 dias observados a R$ 300,00 -> warm-up insuficiente (< 5 dias)
        for dia in ("2026-11-21", "2026-11-22", "2026-11-23", "2026-11-24"):
            storage_db.registrar_preco_dia(self.conn, "ML_WARMUP", "Mercado Livre", 300.0, data_coleta=dia)
        self.conn.commit()

        produtos = [
            {
                "sku": "ML_WARMUP",
                "loja": "Mercado Livre",
                "nome_produto": "Mouse Teste",
                "categoria": "Games",
                "preco_atual": 199.90,
            }
        ]
        res = magalu_scrapper.enriquecer_e_atualizar_historico_precos(
            produtos, conn=self.conn, dias=180, data_coleta="2026-11-25"
        )
        self.assertFalse(res[0]["menor_preco_historico"])
        self.assertEqual(res[0]["preco_medio_historico"], 300.0)
        self.assertEqual(res[0]["queda_real_percent"], 33.4)

    def test_radar_ativa_selo_e_bonus_com_5_ou_mais_dias(self):
        # 5 dias observados a R$ 300,00
        for dia in ("2026-11-20", "2026-11-21", "2026-11-22", "2026-11-23", "2026-11-24"):
            storage_db.registrar_preco_dia(self.conn, "ML_MINIMA", "Mercado Livre", 300.0, data_coleta=dia)
            storage_db.registrar_preco_dia(self.conn, "ML_IGUAL", "Mercado Livre", 300.0, data_coleta=dia)
        self.conn.commit()

        produtos = [
            {
                "sku": "ML_MINIMA",
                "loja": "Mercado Livre",
                "nome_produto": "Headset Pro",
                "categoria": "Games",
                "preco_atual": 240.00,  # estritamente menor que min_180d (300)
                "preco_antigo": 300.00,
                "percentual_desconto": 20.0,
                "lucro_estimado_reais": 15.0,
            },
            {
                "sku": "ML_IGUAL",
                "loja": "Mercado Livre",
                "nome_produto": "Headset Igual",
                "categoria": "Games",
                "preco_atual": 300.00,  # igual ao min_180d -> nao dispara selo
                "preco_antigo": 375.00,
                "percentual_desconto": 20.0,
                "lucro_estimado_reais": 15.0,
            },
        ]
        res = magalu_scrapper.enriquecer_e_atualizar_historico_precos(
            produtos, conn=self.conn, dias=180, data_coleta="2026-11-25"
        )
        self.assertTrue(res[0]["menor_preco_historico"])
        self.assertEqual(res[0]["queda_real_percent"], 20.0)
        self.assertEqual(res[0]["preco_medio_historico"], 300.0)

        self.assertFalse(res[1]["menor_preco_historico"])

        score_com_selo = magalu_scrapper.calcular_score_qualidade_item(
            res[0]["menor_preco_historico"],
            res[0]["queda_real_percent"],
            res[0]["percentual_desconto"],
            res[0]["lucro_estimado_reais"],
            res[0]["preco_atual"],
        )
        score_sem_selo = magalu_scrapper.calcular_score_qualidade_item(
            res[1]["menor_preco_historico"],
            res[1]["queda_real_percent"],
            res[1]["percentual_desconto"],
            res[1]["lucro_estimado_reais"],
            res[1]["preco_atual"],
        )
        # Bônus de +60 da mínima histórica + bônus de queda real (20 * 2.2 = +44)
        self.assertAlmostEqual(score_com_selo - score_sem_selo, 104.0, places=2)

    def test_radar_mediana_amortece_pico_artificial_metade_do_dobro(self):
        # 4 dias a R$ 200 e 1 dia com pico falso a R$ 900 -> média seria 340, mediana é 200
        amostras = [
            ("2026-11-20", 200.0),
            ("2026-11-21", 200.0),
            ("2026-11-22", 200.0),
            ("2026-11-23", 200.0),
            ("2026-11-24", 900.0),
        ]
        for dia, preco in amostras:
            storage_db.registrar_preco_dia(self.conn, "MAGALU_PICO", "Magalu", preco, data_coleta=dia)
        self.conn.commit()

        produtos = [
            {
                "sku": "MAGALU_PICO",
                "loja": "Magalu",
                "nome_produto": "Monitor Fake",
                "categoria": "Informática",
                "preco_atual": 210.0,
            }
        ]
        res = magalu_scrapper.enriquecer_e_atualizar_historico_precos(
            produtos, conn=self.conn, dias=180, data_coleta="2026-11-25"
        )
        self.assertEqual(res[0]["preco_medio_historico"], 200.0)
        self.assertEqual(res[0]["queda_real_percent"], 0.0)
        self.assertFalse(res[0]["menor_preco_historico"])

    def test_radar_ordem_leitura_antes_de_escrita_e_rerun_mesmo_dia(self):
        for dia in ("2026-11-20", "2026-11-21", "2026-11-22", "2026-11-23", "2026-11-24"):
            storage_db.registrar_preco_dia(self.conn, "ML_ORDEM", "Mercado Livre", 300.0, data_coleta=dia)
        self.conn.commit()

        # 1ª rodada do dia: lê 300.0 antes de gravar 250.0 -> marca mínima real e grava 250.0
        r1 = magalu_scrapper.enriquecer_e_atualizar_historico_precos(
            [{"sku": "ML_ORDEM", "loja": "Mercado Livre", "preco_atual": 250.0, "nome_produto": "SSD"}],
            conn=self.conn,
            dias=180,
            data_coleta="2026-11-25",
        )
        self.assertTrue(r1[0]["menor_preco_historico"])
        row_hoje = self.conn.execute(
            "SELECT preco_min_dia, preco_ultimo FROM historico_precos WHERE sku='ML_ORDEM' AND data_coleta='2026-11-25'"
        ).fetchone()
        self.assertEqual(row_hoje["preco_min_dia"], 250.0)

        # 2ª rodada no mesmo dia (ex: 15h BRT) a R$ 240: abaixo também da mínima de hoje
        r2 = magalu_scrapper.enriquecer_e_atualizar_historico_precos(
            [{"sku": "ML_ORDEM", "loja": "Mercado Livre", "preco_atual": 240.0, "nome_produto": "SSD"}],
            conn=self.conn,
            dias=180,
            data_coleta="2026-11-25",
        )
        self.assertTrue(r2[0]["menor_preco_historico"])
        row_hoje_2 = self.conn.execute(
            "SELECT preco_min_dia, preco_ultimo FROM historico_precos WHERE sku='ML_ORDEM' AND data_coleta='2026-11-25'"
        ).fetchone()
        self.assertEqual(row_hoje_2["preco_min_dia"], 240.0)
        self.assertEqual(row_hoje_2["preco_ultimo"], 240.0)

    def test_anti_repeticao_72h_fallback_e_persistencia_sqlite(self):
        # Grava 10 SKUs postados recentemente no SQLite
        skus_postados = [f"ML_ITEM_{i}" for i in range(10)]
        catalogo_30 = [
            {"sku": f"ML_ITEM_{i}", "loja": "Mercado Livre", "preco_atual": 100.0 + i}
            for i in range(30)
        ]
        magalu_scrapper.salvar_historico_postados(
            skus_postados,
            df_todos_produtos=catalogo_30,
            conn=self.conn,
            canal_resumo="telegram,facebook",
        )

        ativos = magalu_scrapper.carregar_historico_postados(horas_validade=72, conn=self.conn)
        self.assertEqual(len(ativos), 10)

        # Com 30 produtos e 10 bloqueados -> sobram 20 (< 25) -> fallback mantém todos os 30
        filtrado_30 = magalu_scrapper.aplicar_filtro_anti_repeticao_72h(catalogo_30, ativos, minimo_ineditos=25)
        self.assertEqual(len(filtrado_30), 30)

        # Com 40 produtos e 10 bloqueados -> sobram 30 (>= 25) -> filtra para 30 inéditos
        catalogo_40 = [
            {"sku": f"ML_ITEM_{i}", "loja": "Mercado Livre", "preco_atual": 100.0 + i}
            for i in range(40)
        ]
        filtrado_40 = magalu_scrapper.aplicar_filtro_anti_repeticao_72h(catalogo_40, ativos, minimo_ineditos=25)
        self.assertEqual(len(filtrado_40), 30)
        self.assertTrue(all(item["sku"] not in ativos for item in filtrado_40))

    def test_parser_gemini_bem_formado_e_variacoes(self):
        item_ok = {
            "sku_selecionado": "ML_MLB101",
            "nome_produto": "Controle Sem Fio",
            "loja": "Mercado Livre",
            "preco_atual": 199.9,
            "percentual_desconto": 25,
            "url_afiliado": "https://mercadolivre.com.br/p/MLB101",
            "copy_venda": {"titulo": "Controle Pro", "corpo": "Super oferta", "cta": "Compre"},
        }

        # 1. JSON padrão
        res1 = magalu_scrapper.parsear_resposta_gemini(json.dumps({"oportunidades": [item_ok]}))
        self.assertEqual(res1["_origem"], "gemini")
        self.assertEqual(len(res1["oportunidades"]), 1)

        # 2. Markdown code fence
        fenced = f"```json\n{json.dumps({'oportunidades': [item_ok]})}\n```"
        res2 = magalu_scrapper.parsear_resposta_gemini(fenced)
        self.assertEqual(res2["_origem"], "gemini")
        self.assertEqual(res2["oportunidades"][0]["sku_selecionado"], "ML_MLB101")

        # 3. Array direto no topo ou chave alternativa ("ofertas")
        res3 = magalu_scrapper.parsear_resposta_gemini(json.dumps([item_ok]))
        self.assertEqual(res3["_origem"], "gemini")
        self.assertEqual(len(res3["oportunidades"]), 1)

        res4 = magalu_scrapper.parsear_resposta_gemini(json.dumps({"ofertas": [item_ok]}))
        self.assertEqual(res4["_origem"], "gemini")
        self.assertEqual(len(res4["oportunidades"]), 1)

    def test_parser_gemini_truncado_e_mal_formado_com_fallback(self):
        candidatas = [
            {
                "sku": f"ML_{i}",
                "nome_produto": f"Produto ML {i}",
                "loja": "Mercado Livre",
                "categoria": "Games",
                "preco_atual": 120.0 + i,
                "preco_antigo": 200.0,
                "percentual_desconto": 35.0,
                "comissao_percent": 6.5,
                "lucro_estimado_reais": 8.0,
                "url_afiliado": f"https://ml.test/{i}",
                "imagem_url": f"https://img.test/{i}.jpg",
                "menor_preco_historico": (i == 0),
                "queda_real_percent": 15.0,
                "preco_medio_historico": 150.0,
                "score_qualidade": 100.0 - i,
            }
            for i in range(18)
        ] + [
            {
                "sku": f"MAGALU_{j}",
                "nome_produto": f"Produto Magalu {j}",
                "loja": "Magalu",
                "categoria": "Informática",
                "preco_atual": 220.0 + j,
                "preco_antigo": 320.0,
                "percentual_desconto": 30.0,
                "comissao_percent": 4.0,
                "lucro_estimado_reais": 9.0,
                "url_afiliado": f"https://magalu.test/{j}",
                "imagem_url": f"https://img.test/m{j}.jpg",
                "menor_preco_historico": False,
                "queda_real_percent": 5.0,
                "preco_medio_historico": 240.0,
                "score_qualidade": 90.0 - j,
            }
            for j in range(6)
        ]

        # 1. JSON truncado no 3º item -> sem fallback devolve 2 íntegros; com fallback complementa para 20
        truncado = (
            '{"oportunidades": ['
            '{"sku_selecionado": "ML_0", "nome_produto": "Prod 0", "loja": "Mercado Livre", "preco_atual": 120},'
            '{"sku_selecionado": "ML_1", "nome_produto": "Prod 1", "loja": "Mercado Livre", "preco_atual": 121},'
            '{"sku_selecionado": "ML_2", "nome_produto": "Cortado no mei'
        )
        with self.assertLogs(level="WARNING"):
            res_parc = magalu_scrapper.parsear_resposta_gemini(truncado, candidatas_fallback=None)
        self.assertEqual(res_parc["_origem"], "gemini_parcial")
        self.assertEqual(len(res_parc["oportunidades"]), 2)

        with self.assertLogs(level="WARNING"):
            res_parc_comp = magalu_scrapper.parsear_resposta_gemini(truncado, candidatas_fallback=candidatas)
        self.assertEqual(res_parc_comp["_origem"], "gemini_parcial")
        self.assertEqual(len(res_parc_comp["oportunidades"]), 20)
        self.assertEqual(res_parc_comp["oportunidades"][0]["sku_selecionado"], "ML_0")
        self.assertEqual(res_parc_comp["oportunidades"][1]["sku_selecionado"], "ML_1")

        # 2. Resposta totalmente mal-formada / {"erro": ...} / lista vazia -> ativa fallback 15 ML + 5 Magalu
        for resposta_ruim in (
            "Aqui vai sua seleção: erro inesperado sem json",
            '{"erro": "A análise da IA falhou", "motivo": "timeout"}',
            '{"oportunidades": []}',
            "",
        ):
            with self.assertLogs(level="WARNING") as cm:
                res_fb = magalu_scrapper.parsear_resposta_gemini(
                    resposta_ruim, candidatas_fallback=candidatas, qtd_ml=15, qtd_magalu=5
                )
            self.assertEqual(res_fb["_origem"], "fallback_deterministico")
            self.assertEqual(len(res_fb["oportunidades"]), 20)
            qtd_ml = sum(1 for x in res_fb["oportunidades"] if x["loja"] == "Mercado Livre")
            qtd_mg = sum(1 for x in res_fb["oportunidades"] if x["loja"] == "Magalu")
            self.assertEqual(qtd_ml, 15)
            self.assertEqual(qtd_mg, 5)
            self.assertTrue(any("Parser Gemini sem oportunidades válidas" in msg for msg in cm.output))

    def test_prompt_proibe_minima_alucinada_e_complementa_quando_ia_para_em_8(self):
        # 1. Regra de veracidade do Radar presente no system prompt
        self.assertIn("REGRA DE VERACIDADE DO RADAR", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT)
        self.assertIn("menor_preco_historico", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT)

        # 2. IA retorna apenas 8 itens (ex: parou antes dos 20) e omite url_afiliado -> parser complementa para 20 e re-hidrata URLs
        candidatas = [
            {
                "sku": f"ML_{i}",
                "nome_produto": f"Produto ML {i}",
                "loja": "Mercado Livre",
                "categoria": "Games",
                "preco_atual": 100.0 + i,
                "preco_antigo": 180.0,
                "percentual_desconto": 30.0,
                "comissao_percent": 6.5,
                "lucro_estimado_reais": 8.0,
                "url_afiliado": f"https://ml.test/{i}?matt_tool=61727000&matt_word=rafaelmelo825",
                "imagem_url": f"https://img.test/{i}.jpg",
                "menor_preco_historico": False,
                "queda_real_percent": 0.0,
                "preco_medio_historico": 120.0,
                "score_qualidade": 100.0 - i,
            }
            for i in range(18)
        ] + [
            {
                "sku": f"MAGALU_{j}",
                "nome_produto": f"Produto Magalu {j}",
                "loja": "Magalu",
                "categoria": "Informática",
                "preco_atual": 200.0 + j,
                "preco_antigo": 300.0,
                "percentual_desconto": 28.0,
                "comissao_percent": 4.0,
                "lucro_estimado_reais": 9.0,
                "url_afiliado": f"https://magalu.test/{j}",
                "imagem_url": f"https://img.test/m{j}.jpg",
                "menor_preco_historico": False,
                "queda_real_percent": 0.0,
                "preco_medio_historico": 220.0,
                "score_qualidade": 90.0 - j,
            }
            for j in range(6)
        ]

        oito_da_ia = [
            {
                "sku_selecionado": f"ML_{i}",
                "nome_produto": f"Produto ML {i}",
                "loja": "Mercado Livre",
                "preco_atual": 100.0 + i,
                "percentual_desconto": 30.0,
                "copy_venda": {"titulo": f"Oferta {i}", "corpo": "Corpo", "cta": "Confira"},
            }
            for i in range(6)
        ] + [
            {
                "sku_selecionado": f"MAGALU_{j}",
                "nome_produto": f"Produto Magalu {j}",
                "loja": "Magalu",
                "preco_atual": 200.0 + j,
                "percentual_desconto": 28.0,
                "copy_venda": {"titulo": f"Magalu {j}", "corpo": "Corpo", "cta": "Confira"},
            }
            for j in range(2)
        ]

        with self.assertLogs(level="WARNING"):
            res = magalu_scrapper.parsear_resposta_gemini(
                json.dumps({"oportunidades": oito_da_ia}),
                candidatas_fallback=candidatas,
                qtd_ml=15,
                qtd_magalu=5,
            )
        self.assertEqual(res["_origem"], "gemini_complementado")
        self.assertEqual(len(res["oportunidades"]), 20)
        res = magalu_scrapper.enriquecer_oportunidades_com_radar(res, candidatas)
        self.assertIn("matt_tool=61727000", res["oportunidades"][0]["url_afiliado"])
        self.assertEqual(sum(1 for x in res["oportunidades"] if x["loja"] == "Mercado Livre"), 15)
        self.assertEqual(sum(1 for x in res["oportunidades"] if x["loja"] == "Magalu"), 5)

    def test_cadencia_semana_1_limites_facebook_3_e_telegram_10(self):
        from unittest.mock import patch

        oportunidades = [
            {
                "sku_selecionado": f"ML_{i}",
                "nome_produto": f"Mouse Gamer {i}",
                "loja": "Mercado Livre",
                "categoria": "Games",
                "preco_atual": 150.0 + i,
                "percentual_desconto": 25.0,
                "lucro_estimado_reais": 10.0,
                "url_afiliado": f"https://mercadolivre.com.br/p/MLB{i}?matt_tool=61727000&matt_word=rafaelmelo825",
                "imagem_url": "",
                "menor_preco_historico": (i == 18),
                "queda_real_percent": 32.0 if i == 19 else (28.0 if i == 18 else float(i)),
                "copy_venda": {"titulo": f"Mouse Gamer {i}", "corpo": "Corpo", "cta": "Confira"},
            }
            for i in range(20)
        ]
        ops_dict = {"oportunidades": oportunidades}

        # 1. Telegram limitado a 10 ofertas priorizando mínima histórica / maior queda real
        skus_tg = []

        def fake_envio_tg(bot_token, chat_id, op, imagem_url=None, preco_antigo=None):
            skus_tg.append(op["sku_selecionado"])
            return True

        with patch.dict(os.environ, {"TELEGRAM_MAX_POSTS": "10"}, clear=False):
            with patch.object(magalu_scrapper, "enviar_oportunidade_telegram", side_effect=fake_envio_tg):
                with patch.object(magalu_scrapper.time, "sleep", return_value=None):
                    postados_tg = magalu_scrapper.disparar_canal_telegram(
                        "fake_bot", "@promosgeektech", ops_dict, intervalo_segundos=0
                    )

        self.assertEqual(len(postados_tg), 10)
        self.assertEqual(skus_tg[0], "ML_18")  # menor_preco_historico=True tem prioridade máxima
        self.assertEqual(skus_tg[1], "ML_19")  # maior queda_real_percent em seguida

        # 2. Facebook Feed limitado a 3 ofertas (foto/feed + comentário) priorizando mínima / queda real
        feed_chamados = []

        class FakeResp:
            def __init__(self, status_code, payload):
                self.status_code = status_code
                self._payload = payload
                self.text = json.dumps(payload)

            def json(self):
                return self._payload

        def fake_get(url, params=None, timeout=12):
            if url.endswith("/me/accounts"):
                return FakeResp(200, {"data": [{"id": "page_1", "name": "Gamestore", "access_token": "tok_page"}]})
            return FakeResp(200, {"id": "page_1"})

        def fake_post(url, data=None, files=None, timeout=15):
            if url.endswith("/feed"):
                feed_chamados.append(data.get("message", ""))
                return FakeResp(200, {"id": f"post_{len(feed_chamados)}"})
            if url.endswith("/comments"):
                return FakeResp(200, {"id": "comment_1"})
            return FakeResp(400, {})

        with patch.dict(os.environ, {"FACEBOOK_PAGE_TOKEN": "tok_user", "FACEBOOK_MAX_POSTS": "3"}, clear=False):
            with patch.object(magalu_scrapper.requests, "get", side_effect=fake_get):
                with patch.object(magalu_scrapper.requests, "post", side_effect=fake_post):
                    with patch.object(magalu_scrapper.time, "sleep", return_value=None):
                        total_fb = magalu_scrapper.disparar_facebook_page(ops_dict, intervalo_segundos=0)

        self.assertEqual(total_fb, 3)
        self.assertEqual(len(feed_chamados), 3)
        self.assertIn("Mouse Gamer 18", feed_chamados[0])
        self.assertIn("Mouse Gamer 19", feed_chamados[1])

        # 3. Workflow mantém schedule comentado (cron-job.org) e feature flags calibradas
        wf_path = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "alpha-profit-bot.yml"
        wf_txt = wf_path.read_text(encoding="utf-8")
        self.assertIn("# schedule:", wf_txt)
        self.assertIn("cron-job.org", wf_txt)
        for flag in (
            "X_ENABLED: 'false'",
            "THREADS_ENABLED: 'false'",
            "IG_ENABLED: 'true'",
            "AMAZON_ENABLED: 'true'",
            "FACEBOOK_MAX_POSTS: '1'",
            "FB_TOP3_NOITE_ENABLED: 'true'",
            "EDITORIAL_FB_POR_RODADA: '2'",
            "TELEGRAM_MAX_POSTS: '10'",
        ):
            self.assertIn(flag, wf_txt)

    def test_cota_dinamica_gemini_e_filtro_lixeira_no_telegram(self):
        from unittest.mock import patch

        # 1. Cota dinâmica no prompt do Gemini
        so_magalu = json.dumps([{"sku": f"MAG_{i}", "loja": "Magalu"} for i in range(25)])
        so_ml = json.dumps([{"sku": f"ML_{i}", "loja": "Mercado Livre"} for i in range(25)])
        misto = json.dumps(
            [{"sku": f"ML_{i}", "loja": "Mercado Livre"} for i in range(15)]
            + [{"sku": f"MAG_{j}", "loja": "Magalu"} for j in range(10)]
        )

        p_mg = magalu_scrapper.montar_prompt_usuario_gemini(so_magalu, qtd_ml=0, qtd_magalu=20)
        self.assertIn("EXATAMENTE 20 Oportunidades de Ouro da Magalu", p_mg)
        self.assertIn("ignore a cota do ML", p_mg)

        p_ml = magalu_scrapper.montar_prompt_usuario_gemini(so_ml, qtd_ml=20, qtd_magalu=0)
        self.assertIn("EXATAMENTE 20 Oportunidades de Ouro do Mercado Livre", p_ml)

        p_mix = magalu_scrapper.montar_prompt_usuario_gemini(misto, qtd_ml=15, qtd_magalu=5)
        self.assertIn("15 do Mercado Livre e 5 da Magalu", p_mix)

        # 2. Penalidade de nicho para lixeira e fechadura
        self.assertEqual(
            magalu_scrapper._bonus_nicho_gamestore({"nome_produto": "Lixeira Sensor Automática Banheiro 12L"}),
            -150.0,
        )
        self.assertEqual(
            magalu_scrapper._bonus_nicho_gamestore({"nome_produto": "Fechadura Inteligente de Embutir Wi-Fi"}),
            -150.0,
        )
        self.assertEqual(
            magalu_scrapper._bonus_nicho_gamestore({"nome_produto": "Mesa de Som Taramps T0302"}),
            -150.0,
        )
        self.assertEqual(
            magalu_scrapper._bonus_nicho_gamestore({"nome_produto": "Caixa Amplificada Vivensis 1800W"}),
            -150.0,
        )
        self.assertGreater(
            magalu_scrapper._bonus_nicho_gamestore({"nome_produto": "Caixa de Som Bluetooth JBL Go 4"}),
            0.0,
        )
        self.assertNotIn("smart house e música", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT.lower())

        # 3. Telegram Top 10 descarta lixeiras/fechaduras mesmo com desconto alto
        tech_items = [
            {
                "sku_selecionado": f"MAG_TECH_{i}",
                "nome_produto": f"Headset Gamer RGB Modelo {i}",
                "loja": "Magalu",
                "categoria": "Games",
                "preco_atual": 199.0 + i,
                "percentual_desconto": 20.0,
                "lucro_estimado_reais": 8.0,
                "url_afiliado": f"https://magalu.test/tech_{i}",
                "menor_preco_historico": False,
                "queda_real_percent": 10.0,
                "copy_venda": {"titulo": f"Headset Gamer {i}", "corpo": "Ok", "cta": "Vai"},
            }
            for i in range(11)
        ]
        fora_nicho = [
            {
                "sku_selecionado": "MAG_LIXEIRA_1",
                "nome_produto": "Lixeira Sensor Automática Banheiro Preta",
                "loja": "Magalu",
                "categoria": "Casa Inteligente",
                "preco_atual": 99.0,
                "percentual_desconto": 55.0,
                "lucro_estimado_reais": 5.0,
                "url_afiliado": "https://magalu.test/lix1",
                "menor_preco_historico": False,
                "queda_real_percent": 15.0,
                "copy_venda": {"titulo": "Lixeira Sensor", "corpo": "Ok", "cta": "Vai"},
            },
            {
                "sku_selecionado": "MAG_FECH_1",
                "nome_produto": "Fechadura Inteligente de Embutir",
                "loja": "Magalu",
                "categoria": "Casa Inteligente",
                "preco_atual": 299.0,
                "percentual_desconto": 50.0,
                "lucro_estimado_reais": 12.0,
                "url_afiliado": "https://magalu.test/fech1",
                "menor_preco_historico": False,
                "queda_real_percent": 15.0,
                "copy_venda": {"titulo": "Fechadura Wi-Fi", "corpo": "Ok", "cta": "Vai"},
            },
        ]

        postados = []
        with patch.dict(os.environ, {"TELEGRAM_MAX_POSTS": "10"}, clear=False):
            with patch.object(
                magalu_scrapper,
                "enviar_oportunidade_telegram",
                side_effect=lambda bot, chat, op, **kw: postados.append(op["sku_selecionado"]) or True,
            ):
                with patch.object(magalu_scrapper.time, "sleep", return_value=None):
                    magalu_scrapper.disparar_canal_telegram(
                        "bot", "@promosgeektech", {"oportunidades": fora_nicho + tech_items}, intervalo_segundos=0
                    )

        self.assertEqual(len(postados), 10)
        self.assertNotIn("MAG_LIXEIRA_1", postados)
        self.assertNotIn("MAG_FECH_1", postados)
        self.assertTrue(all(sku.startswith("MAG_TECH_") for sku in postados))

    def test_cota_proporcional_real_e_retry_gemini_max_tokens(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        # 1. Cota proporcional exata ao estoque inédito
        self.assertEqual(magalu_scrapper.calcular_cotas_lojas(4, 40), (4, 16))
        self.assertEqual(magalu_scrapper.calcular_cotas_lojas(0, 40), (0, 20))
        self.assertEqual(magalu_scrapper.calcular_cotas_lojas(30, 10), (15, 5))
        self.assertEqual(magalu_scrapper.calcular_cotas_lojas(20, 2), (18, 2))

        catalogo_4_ml = json.dumps(
            [{"sku": f"ML_{i}", "loja": "Mercado Livre"} for i in range(4)]
            + [{"sku": f"MAG_{j}", "loja": "Magalu"} for j in range(40)]
        )
        prompt_4_16 = magalu_scrapper.montar_prompt_usuario_gemini(catalogo_4_ml, qtd_ml=15, qtd_magalu=5)
        self.assertIn("4 do Mercado Livre e 16 da Magalu", prompt_4_16)

        # 2. Prompt com marketingskills anti-IA e regra do radar intacta
        self.assertIn("eleve seu nível", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT)
        self.assertIn("Não é apenas X, é Y", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT)
        self.assertIn("REGRA DE VERACIDADE DO RADAR", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT)

        # 3. Retry automático no gemini_fx quando 1ª resposta volta MAX_TOKENS (finish_reason=2, chars=0)
        chamadas = []

        class FakePart:
            def __init__(self, text):
                self.text = text

        class FakeModel:
            def __init__(self, model_name=None, system_instruction=None, generation_config=None):
                chamadas.append(generation_config)

            def generate_content(self, prompt_usuario, safety_settings=None):
                if len(chamadas) == 1:
                    return SimpleNamespace(candidates=[SimpleNamespace(finish_reason=2, content=SimpleNamespace(parts=[]))], text="")
                return SimpleNamespace(
                    candidates=[SimpleNamespace(finish_reason=1, content=SimpleNamespace(parts=[FakePart('{"oportunidades": []}')]))],
                    text='{"oportunidades": []}',
                )

        fake_genai = SimpleNamespace(GenerativeModel=FakeModel)
        with patch.object(magalu_scrapper, "configurar_gemini", return_value=True):
            with patch.object(magalu_scrapper, "genai", fake_genai):
                res = magalu_scrapper.gemini_fx(catalogo_4_ml, qtd_ml=4, qtd_magalu=16)

        self.assertEqual(len(chamadas), 2)
        self.assertEqual(chamadas[0]["max_output_tokens"], 16384)
        self.assertEqual(res, '{"oportunidades": []}')

    def test_deduplicacao_modelos_iguais_no_telegram_e_fallback(self):
        from unittest.mock import patch

        # 3 variações do mesmo PC Gamer TOB + 10 outros itens tech/gamer distintos
        repetidos = [
            {
                "sku": f"MAG_TOB_{i}",
                "sku_selecionado": f"MAG_TOB_{i}",
                "nome_produto": f"Computador PC Gamer Completo TOB Intel Core i5 {8 * (i + 1)}GB SSD 480GB",
                "loja": "Magalu",
                "categoria": "Informática",
                "preco_atual": 2200.0 + i * 50,
                "preco_antigo": 3500.0,
                "percentual_desconto": 38.0,
                "lucro_estimado_reais": 80.0,
                "url_afiliado": f"https://magalu.test/tob_{i}",
                "menor_preco_historico": False,
                "queda_real_percent": 20.0,
                "score_qualidade": 150.0 - i,
                "copy_venda": {"titulo": f"PC Gamer TOB {i}", "corpo": "Ok", "cta": "Vai"},
            }
            for i in range(3)
        ]
        distintos = [
            {
                "sku": f"MAG_UNIQ_{k}",
                "sku_selecionado": f"MAG_UNIQ_{k}",
                "nome_produto": nome,
                "loja": "Magalu",
                "categoria": "Games",
                "preco_atual": 250.0 + k * 10,
                "preco_antigo": 350.0 + k * 10,
                "percentual_desconto": 25.0,
                "lucro_estimado_reais": 15.0,
                "url_afiliado": f"https://magalu.test/uniq_{k}",
                "menor_preco_historico": False,
                "queda_real_percent": 10.0,
                "score_qualidade": 100.0 - k,
                "copy_venda": {"titulo": nome[:40], "corpo": "Ok", "cta": "Vai"},
            }
            for k, nome in enumerate([
                "Headset HyperX Cloud Stinger 2",
                "SSD Kingston NV2 1TB NVMe",
                "Monitor Gamer LG UltraGear 24",
                "Mouse Logitech G203 Lightsync",
                "Teclado Mecanico Redragon Kumara",
                "Controle DualSense PS5 Midnight",
                "Caixa de Som JBL Flip 6",
                "Notebook Lenovo IdeaPad Slim 3",
                "Celular Samsung Galaxy A55",
                "Roteador TP-Link Archer AX53",
            ])
        ]

        # 1. Telegram Top 10 deve incluir no máximo 1 variação do PC TOB
        postados = []
        with patch.dict(os.environ, {"TELEGRAM_MAX_POSTS": "10"}, clear=False):
            with patch.object(
                magalu_scrapper,
                "enviar_oportunidade_telegram",
                side_effect=lambda bot, chat, op, **kw: postados.append(op["sku_selecionado"]) or True,
            ):
                with patch.object(magalu_scrapper.time, "sleep", return_value=None):
                    magalu_scrapper.disparar_canal_telegram(
                        "bot", "@promosgeektech", {"oportunidades": repetidos + distintos}, intervalo_segundos=0
                    )
        self.assertEqual(len(postados), 10)
        self.assertEqual(sum(1 for s in postados if s.startswith("MAG_TOB_")), 1)

        # 2. Fallback determinístico para 10 itens Magalu também prioriza variedade
        fb_ops = magalu_scrapper.gerar_oportunidades_fallback(repetidos + distintos, qtd_ml=0, qtd_magalu=10)
        self.assertEqual(len(fb_ops), 10)
        self.assertEqual(sum(1 for op in fb_ops if op["sku_selecionado"].startswith("MAG_TOB_")), 1)

    def test_ponderacao_alpha_profit_rejeita_economia_irrisoria_e_valoriza_desconto_real(self):
        from unittest.mock import patch

        op_iphone_irrisorio = {
            "sku": "AMZ_IP17",
            "sku_selecionado": "AMZ_IP17",
            "nome_produto": "iPhone 17 256GB",
            "loja": "Amazon Brasil",
            "categoria": "Celulares",
            "preco_atual": 6221.00,
            "preco_antigo": 6266.90,
            "preco_medio_historico": 6266.90,
            "percentual_desconto": 0.0,
            "queda_real_percent": 0.7,
            "menor_preco_historico": False,
            "comissao_percent": 8.0,
            "lucro_estimado_reais": 497.68,
            "url_afiliado": "https://www.amazon.com.br/dp/B000IP17?tag=rdsmelobsb-20",
            "copy_venda": {"titulo": "iPhone 17 256GB", "corpo": "Ok", "cta": "Confira"},
        }
        op_r6_52off = {
            "sku": "AMZ_R6PS5",
            "sku_selecionado": "AMZ_R6PS5",
            "nome_produto": "Rainbow Six Siege X PS5",
            "loja": "Amazon Brasil",
            "categoria": "Games",
            "preco_atual": 120.00,
            "preco_antigo": 250.00,
            "preco_medio_historico": 240.00,
            "percentual_desconto": 52.0,
            "queda_real_percent": 50.0,
            "menor_preco_historico": False,
            "comissao_percent": 8.0,
            "lucro_estimado_reais": 9.60,
            "url_afiliado": "https://www.amazon.com.br/dp/B000R6PS5?tag=rdsmelobsb-20",
            "copy_venda": {"titulo": "Rainbow Six Siege X PS5 52% off", "corpo": "Ok", "cta": "Confira"},
        }
        op_fone_queda = {
            "sku": "ML_FONE",
            "sku_selecionado": "ML_FONE",
            "nome_produto": "Fone TWS Philips Bluetooth",
            "loja": "Mercado Livre",
            "categoria": "Áudio & Geek",
            "preco_atual": 100.00,
            "preco_antigo": 112.00,
            "preco_medio_historico": 112.20,
            "percentual_desconto": 10.7,
            "queda_real_percent": 10.9,
            "menor_preco_historico": False,
            "comissao_percent": 10.0,
            "lucro_estimado_reais": 10.00,
            "url_afiliado": "https://mercadolivre.com.br/p/ML_FONE",
            "copy_venda": {"titulo": "Fone TWS Philips 10,9% abaixo", "corpo": "Ok", "cta": "Confira"},
        }
        op_iphone_real = dict(
            op_iphone_irrisorio,
            sku="AMZ_IP17_PROMO",
            sku_selecionado="AMZ_IP17_PROMO",
            preco_atual=5199.00,
            percentual_desconto=17.0,
            queda_real_percent=17.0,
            lucro_estimado_reais=415.92,
        )

        # 1. Pré-seleção: ofertas reais vencem iPhone 0,73%, e iPhone 17% OFF vence iPhone 0,73%
        s_pre_ip = magalu_scrapper.calcular_score_qualidade_item(
            False, 0.7, 0.0, 497.68, 6221.0,
        )
        s_pre_r6 = magalu_scrapper.calcular_score_qualidade_item(
            False, 50.0, 52.0, 9.60, 120.0,
        )
        s_pre_fone = magalu_scrapper.calcular_score_qualidade_item(
            False, 10.9, 10.7, 10.00, 100.0,
        )
        s_pre_ip_real = magalu_scrapper.calcular_score_qualidade_item(
            False, 17.0, 17.0, 415.92, 5199.0,
        )
        self.assertGreater(s_pre_r6, s_pre_ip)
        self.assertGreater(s_pre_fone, s_pre_ip)
        self.assertGreater(s_pre_ip_real, s_pre_ip + 60.0)

        # 2. Distribuição (Telegram, Facebook Feed e Reels/Stories/Carrossel)
        for perfil in ("telegram", "facebook", "reels"):
            s_ip = magalu_scrapper.calcular_score_distribuicao(op_iphone_irrisorio, perfil=perfil)
            s_r6 = magalu_scrapper.calcular_score_distribuicao(op_r6_52off, perfil=perfil)
            s_fn = magalu_scrapper.calcular_score_distribuicao(op_fone_queda, perfil=perfil)
            s_ir = magalu_scrapper.calcular_score_distribuicao(op_iphone_real, perfil=perfil)
            self.assertGreater(s_r6, s_ip, f"R6 52% OFF perdeu para iPhone 0,73% em {perfil}")
            self.assertGreater(s_fn, s_ip, f"Fone 10,9% perdeu para iPhone 0,73% em {perfil}")
            self.assertGreater(s_ir, s_ip + 80.0, f"iPhone 17% OFF não superou iPhone 0,73% em {perfil}")

        # 3. Ordem real no disparar_canal_telegram: iPhone 0,73% fica por último, jamais #1
        ordem_tg = []
        with patch.dict(os.environ, {"TELEGRAM_MAX_POSTS": "3"}, clear=False):
            with patch.object(
                magalu_scrapper,
                "enviar_oportunidade_telegram",
                side_effect=lambda bot, chat, op, **kw: ordem_tg.append(op["sku_selecionado"]) or True,
            ):
                with patch.object(magalu_scrapper.time, "sleep", return_value=None):
                    magalu_scrapper.disparar_canal_telegram(
                        "bot",
                        "@promosgeektech",
                        {"oportunidades": [op_iphone_irrisorio, op_fone_queda, op_r6_52off]},
                        intervalo_segundos=0,
                    )
        self.assertEqual(ordem_tg[0], "AMZ_R6PS5")
        self.assertEqual(ordem_tg[-1], "AMZ_IP17")

        # 4. Prompt do Alpha-Profit orienta explicitamente contra economia irrisória
        self.assertIn("5%", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT)
        self.assertIn("8%", magalu_scrapper.ALPHA_PROFIT_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
