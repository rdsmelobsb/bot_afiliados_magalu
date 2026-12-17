import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vitrine_generator  # noqa: E402


class TestVitrineGenerator(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.out_path = os.path.join(self.tmp_dir.name, "ofertas.json")
        self.tz_brt = timezone(timedelta(hours=-3))

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_gera_json_ordenado_deduplicado_e_com_tags_afiliadas(self):
        oportunidades = [
            {
                "sku_selecionado": "AMZ_B000R6PS5",
                "nome_produto": "Rainbow Six Siege X PS5 Mídia Física",
                "loja": "Amazon Brasil",
                "categoria": "Games",
                "preco_atual": 120.00,
                "preco_antigo": 250.00,
                "percentual_desconto": 52.0,
                "queda_real_percent": 50.0,
                "menor_preco_historico": True,
                "imagem_url": "https://images-na.ssl-images-amazon.com/images/I/r6.jpg",
                "url_afiliado": "https://www.amazon.com.br/dp/B000R6PS5",  # sem ?tag= -> deve normalizar
                "copy_venda": {"titulo": "Rainbow Six Siege X PS5 52% OFF"},
            },
            {
                "sku_selecionado": "ML_MLB101",
                "nome_produto": "Headset Gamer HyperX Cloud Stinger 2",
                "loja": "Mercado Livre",
                "categoria": "Áudio & Geek",
                "preco_atual": 199.90,
                "preco_medio_historico": 279.90,
                "percentual_desconto": 28.6,
                "queda_real_percent": 28.6,
                "menor_preco_historico": False,
                "imagem_url": "https://http2.mlstatic.com/D_NQ_NP_123.webp",
                "url_afiliado": "https://www.mercadolivre.com.br/p/MLB101",  # sem matt_tool/matt_word -> deve injetar
                "copy_venda": {"titulo": "Headset HyperX Cloud Stinger 2"},
            },
            # Duplicata de modelo do mesmo Headset -> deve ser ignorada
            {
                "sku_selecionado": "ML_MLB102",
                "nome_produto": "Headset Gamer HyperX Cloud Stinger 2 Preto",
                "loja": "Mercado Livre",
                "categoria": "Áudio & Geek",
                "preco_atual": 205.00,
                "preco_antigo": 280.00,
                "percentual_desconto": 26.8,
                "url_afiliado": "https://www.mercadolivre.com.br/p/MLB102",
            },
            # Item com economia irrisória (0,73% em R$ 6.221) -> economia_relevante deve ser False
            {
                "sku_selecionado": "AMZ_B000IP1700",
                "nome_produto": "iPhone 17 256GB",
                "loja": "Amazon Brasil",
                "categoria": "Celulares",
                "preco_atual": 6221.00,
                "preco_medio_historico": 6266.90,
                "percentual_desconto": 0.0,
                "queda_real_percent": 0.7,
                "menor_preco_historico": False,
                "imagem_url": "https://images-na.ssl-images-amazon.com/images/I/ip17.jpg",
                "url_afiliado": "https://www.amazon.com.br/dp/B000IP1700?tag=rdsmelobsb-20",
            },
            # Item malicioso com URL javascript: -> deve ser descartado
            {
                "sku_selecionado": "BAD_XSS",
                "nome_produto": "Produto Malicioso",
                "loja": "Magalu",
                "preco_atual": 99.0,
                "url_afiliado": "javascript:alert(1)",
            },
        ]

        agora = datetime(2026, 12, 5, 10, 5, 0, tzinfo=self.tz_brt)
        payload = vitrine_generator.gerar_vitrine_ofertas_json(
            {"oportunidades": oportunidades},
            output_path=self.out_path,
            max_itens=15,
            agora_brt=agora,
        )

        self.assertTrue(os.path.isfile(self.out_path))
        lido = json.loads(Path(self.out_path).read_text(encoding="utf-8"))
        self.assertEqual(lido["total_ofertas"], 3)
        self.assertEqual(lido["rodada"], "10h BRT")
        self.assertEqual(lido["atualizado_label"], "05/12 às 10h05 BRT")
        self.assertEqual(payload["total_ofertas"], 3)

        ofertas = lido["ofertas"]
        ids = [o["id"] for o in ofertas]
        self.assertNotIn("BAD_XSS", ids)
        self.assertNotIn("ML_MLB102", ids)

        # Posição 1: Rainbow Six com tag Amazon garantida e economia relevante True
        o1 = ofertas[0]
        self.assertEqual(o1["posicao"], 1)
        self.assertIn("tag=rdsmelobsb-20", o1["url_afiliado"])
        self.assertTrue(o1["economia_relevante"])
        self.assertTrue(o1["menor_preco_historico"])
        self.assertEqual(o1["loja_slug"], "amazon")
        self.assertEqual(o1["economia_reais"], 130.0)

        # Posição 2: Headset ML com matt_tool e matt_word garantidos
        o2 = ofertas[1]
        self.assertIn("matt_tool=61727000", o2["url_afiliado"])
        self.assertIn("matt_word=rafaelmelo825", o2["url_afiliado"])
        self.assertEqual(o2["loja_slug"], "mercadolivre")
        self.assertFalse(o2["economia_relevante"])  # há mediana, sem preço antigo da loja

        # Posição 3: iPhone 0,73% -> economia_relevante MUST be False e preco_referencia zerado
        o3 = ofertas[2]
        self.assertEqual(o3["id"], "AMZ_B000IP1700")
        self.assertFalse(o3["economia_relevante"])
        self.assertEqual(o3["economia_reais"], 0.0)
        self.assertEqual(o3["preco_referencia"], 0.0)

    def test_rehidrata_url_e_imagem_do_catalogo_e_respeita_scorer(self):
        oportunidades = [
            {
                "sku_selecionado": "SKU_B",
                "nome_produto": "Produto B",
                "loja": "Magalu",
                "preco_atual": 150.0,
                "percentual_desconto": 10.0,
            },
            {
                "sku_selecionado": "SKU_A",
                "nome_produto": "Produto A",
                "loja": "Magalu",
                "preco_atual": 200.0,
                "percentual_desconto": 40.0,
            },
        ]
        catalogo = [
            {
                **oportunidades[1],
                "sku": "SKU_A",
                "url_afiliado": "https://www.magazinevoce.com.br/magazinedealz/p/a/",
                "imagem_url": "https://a-static.mlcdn.com.br/a.jpg",
                "preco_antigo": 333.33,
            },
            {
                **oportunidades[0],
                "sku": "SKU_B",
                "url_afiliado": "https://www.magazinevoce.com.br/magazinedealz/p/b/",
                "imagem_url": "https://a-static.mlcdn.com.br/b.jpg",
                "preco_antigo": 166.67,
            },
        ]

        payload = vitrine_generator.gerar_vitrine_ofertas_json(
            {"oportunidades": oportunidades},
            df_todos_produtos=catalogo,
            output_path=self.out_path,
            scorer_fn=lambda op: float(op.get("percentual_desconto", 0.0)),
        )
        self.assertEqual(payload["total_ofertas"], 2)
        self.assertEqual(payload["ofertas"][0]["id"], "SKU_A")
        self.assertEqual(payload["ofertas"][0]["posicao"], 1)
        self.assertEqual(payload["ofertas"][0]["imagem_url"], "https://a-static.mlcdn.com.br/a.jpg")
        self.assertEqual(payload["ofertas"][0]["loja_slug"], "magalu")

    def test_lista_vazia_gera_json_valido_sem_erro(self):
        payload = vitrine_generator.gerar_vitrine_ofertas_json(
            {"oportunidades": []},
            output_path=self.out_path,
        )
        self.assertEqual(payload["total_ofertas"], 0)
        self.assertEqual(payload["ofertas"], [])
        self.assertTrue(os.path.isfile(self.out_path))

    def test_workflow_publica_docs_ofertas_json_com_skip_ci_e_permissao(self):
        root_dir = Path(__file__).resolve().parent.parent
        wf_txt = (root_dir / ".github" / "workflows" / "alpha-profit-bot.yml").read_text(encoding="utf-8")
        self.assertIn("contents: write", wf_txt)
        self.assertIn("pages: write", wf_txt)
        self.assertIn("docs/ofertas.json", wf_txt)
        self.assertIn("[skip ci]", wf_txt)
        self.assertIn("pages/builds", wf_txt)
        self.assertIn("git rebase --abort", wf_txt)
        self.assertNotIn("git pull --rebase --autostash origin main || true", wf_txt)

    def test_hardening_nan_string_invalida_tags_ml_alheias_e_inferencia_loja_por_url(self):
        oportunidades = [
            {
                "sku_selecionado": "GENERIC_1",
                "nome_produto": "Mouse Gamer Sem Fio Pro",
                "loja": float("nan"),  # NaN vindo de pandas.concat -> deve inferir Mercado Livre pela URL
                "categoria": float("nan"),  # NaN -> deve cair no fallback sem virar "nan"
                "preco_atual": 199.90,
                "preco_antigo": "invalido",  # string malformada -> não pode quebrar
                "preco_medio_historico": float("nan"),
                "percentual_desconto": "25.0",
                "queda_real_percent": "nao_num",
                "imagem_url": float("nan"),  # NaN -> deve buscar em extra
                "url_afiliado": "https://www.mercadolivre.com.br/p/MLB999?matt_tool=999999&matt_word=outro_afiliado",
            },
            {
                "sku_selecionado": "GENERIC_2",
                "nome_produto": "SSD NVMe 1TB Veloz",
                "loja": "",
                "categoria": "Informática",
                "preco_atual": 350.00,
                "preco_antigo": 450.00,
                "percentual_desconto": 22.2,
                "url_afiliado": "https://www.amazon.com.br/dp/B000SSD1TB?tag=outro-20",
            },
        ]
        catalogo = [
            {
                **oportunidades[0],
                "sku": "GENERIC_1",
                "imagem_url": "https://http2.mlstatic.com/D_NQ_NP_VALIDO.webp",
                "preco_antigo": 269.90,
                "categoria": "Periféricos",
            },
            {**oportunidades[1], "sku": "GENERIC_2"},
        ]

        payload = vitrine_generator.gerar_vitrine_ofertas_json(
            {"oportunidades": oportunidades},
            df_todos_produtos=catalogo,
            output_path=self.out_path,
        )
        self.assertEqual(payload["total_ofertas"], 2)
        raw_txt = Path(self.out_path).read_text(encoding="utf-8")
        self.assertNotIn("NaN", raw_txt)
        self.assertNotIn("Infinity", raw_txt)

        o1 = payload["ofertas"][0]
        self.assertEqual(o1["loja"], "Mercado Livre")
        self.assertEqual(o1["loja_slug"], "mercadolivre")
        self.assertEqual(o1["categoria"], "Periféricos")
        self.assertEqual(o1["imagem_url"], "https://http2.mlstatic.com/D_NQ_NP_VALIDO.webp")
        self.assertIn("matt_tool=61727000", o1["url_afiliado"])
        self.assertIn("matt_word=rafaelmelo825", o1["url_afiliado"])
        self.assertNotIn("outro_afiliado", o1["url_afiliado"])

        o2 = payload["ofertas"][1]
        self.assertEqual(o2["loja"], "Amazon Brasil")
        self.assertEqual(o2["loja_slug"], "amazon")
        self.assertIn("tag=rdsmelobsb-20", o2["url_afiliado"])
        self.assertNotIn("outro-20", o2["url_afiliado"])


if __name__ == "__main__":
    unittest.main()
