import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import magalu_scrapper  # noqa: E402


class TestFacebookCadenciaTop3(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.ofertas = [
            {
                "sku_selecionado": "ML_SSD1TB",
                "nome_produto": "SSD Kingston NV2 1TB NVMe M.2",
                "loja": "Mercado Livre",
                "preco_atual": 389.90,
                "preco_antigo": 499.90,
                "menor_preco_historico": True,
                "preco_medio_historico": 460.0,
                "url_afiliado": "https://www.mercadolivre.com.br/ssd?matt_tool=61727000&matt_word=rafaelmelo825",
            },
            {
                "sku_selecionado": "MAGALU_CTRL",
                "nome_produto": "Controle DualSense PS5 Branco",
                "loja": "Magalu",
                "preco_atual": 349.00,
                "preco_antigo": 449.00,
                "menor_preco_historico": False,
                "preco_medio_historico": 399.0,
                "url_afiliado": "https://www.magazinevoce.com.br/magazinedealz/p/ctrl/",
            },
            {
                "sku_selecionado": "AMZ_B09XYZ",
                "nome_produto": "Mouse Logitech G Pro X Superlight",
                "loja": "Amazon Brasil",
                "preco_atual": 599.00,
                "preco_antigo": 749.00,
                "menor_preco_historico": False,
                "preco_medio_historico": 690.0,
                "url_afiliado": "https://www.amazon.com.br/dp/B09XYZ?tag=rdsmelobsb-20",
            },
        ]

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _criar_slide_jpg(self, nome):
        p = os.path.join(self.tmp_dir.name, nome)
        Image.new("RGB", (1080, 1350), (240, 244, 248)).save(p, format="JPEG")
        return p

    def test_formatar_legenda_e_comentario_top3_facebook(self):
        legenda = magalu_scrapper.formatar_legenda_top3_facebook(self.ofertas)
        self.assertIn("TOP 3 ACHADOS DA NOITE", legenda)
        self.assertNotIn("http://", legenda.lower())
        self.assertNotIn("https://", legenda.lower())
        self.assertIn("1º comentário", legenda)
        self.assertIn("Mínima observada", legenda)

        comentario = magalu_scrapper.formatar_comentario_links_top3_facebook(self.ofertas)
        self.assertIn("1️⃣", comentario)
        self.assertIn("2️⃣", comentario)
        self.assertIn("3️⃣", comentario)
        self.assertIn("matt_tool=61727000", comentario)
        self.assertIn("magazinedealz", comentario)
        self.assertIn("tag=rdsmelobsb-20", comentario)

    def test_publicar_top3_noite_facebook_multifoto_e_comentario(self):
        slides = [self._criar_slide_jpg(f"slide_{i}.jpg") for i in range(1, 6)]
        chamadas = []

        def fake_post(url, data=None, files=None, timeout=20):
            chamadas.append((url, data))
            resp = MagicMock(status_code=200)
            if url.endswith("/photos"):
                idx = sum(1 for u, _ in chamadas if u.endswith("/photos"))
                resp.json.return_value = {"id": f"ph_{idx}"}
            elif url.endswith("/feed"):
                resp.json.return_value = {"id": "post_top3_99"}
            elif url.endswith("/comments"):
                resp.json.return_value = {"id": "comm_top3_1"}
            return resp

        post_id = magalu_scrapper.publicar_top3_noite_facebook(
            page_id="123456",
            page_token="tok_page",
            slides_paths=slides,
            ofertas_escolhidas=self.ofertas,
            http_post=fake_post,
            sleep_segundos=0,
        )

        self.assertEqual(post_id, "post_top3_99")
        uploads = [c for c in chamadas if c[0].endswith("/photos")]
        feeds = [c for c in chamadas if c[0].endswith("/feed")]
        comments = [c for c in chamadas if c[0].endswith("/comments")]

        self.assertEqual(len(uploads), 5)
        self.assertTrue(all(c[1]["published"] == "false" for c in uploads))
        self.assertEqual(len(feeds), 1)
        for idx in range(5):
            self.assertEqual(feeds[0][1][f"attached_media[{idx}]"], json.dumps({"media_fbid": f"ph_{idx + 1}"}))
        self.assertNotIn("http", feeds[0][1]["message"].lower())

        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0][0], "https://graph.facebook.com/v21.0/post_top3_99/comments")
        self.assertIn("matt_tool=61727000", comments[0][1]["message"])
        self.assertIn("tag=rdsmelobsb-20", comments[0][1]["message"])


if __name__ == "__main__":
    unittest.main()
