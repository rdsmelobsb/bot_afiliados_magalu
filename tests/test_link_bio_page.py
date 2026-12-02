import re
import unittest
from pathlib import Path


class TestLinkBioPage(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parent.parent
        self.docs_dir = self.root / "docs"
        self.index_path = self.docs_dir / "index.html"
        self.html = self.index_path.read_text(encoding="utf-8")

    def test_arquivos_e_ativos_existem(self):
        self.assertTrue(self.index_path.is_file())
        self.assertTrue((self.docs_dir / ".nojekyll").is_file())
        self.assertTrue((self.docs_dir / "assets" / "logo-gamestore.png").is_file())
        self.assertTrue((self.docs_dir / "assets" / "logo-telegram.png").is_file())

    def test_links_oficiais_e_rastreamento_ml(self):
        self.assertIn("https://t.me/promosgeektech", self.html)
        self.assertIn("https://www.magazinevoce.com.br/magazinedealz/", self.html)
        self.assertIn("https://www.facebook.com/people/Gamestore/100094708423836/", self.html)
        self.assertIn("https://www.mercadolivre.com.br/social/rafaelmelo825", self.html)
        self.assertIn("https://www.amazon.com.br/gp/goldbox?tag=rdsmelobsb-20", self.html)
        self.assertIn('data-destino="amazon"', self.html)
        self.assertIn("matt_tool=61727000", self.html)
        self.assertIn("matt_word=rafaelmelo825", self.html)
        self.assertIn('rel="noopener noreferrer"', self.html)
        self.assertIn("G-BW7D7MRDVE", self.html)
        self.assertIn("click_destino", self.html)
        self.assertIn("Mercado Livre, Magalu e Amazon Brasil", self.html)

    def test_acessibilidade_seguranca_e_sem_placeholders(self):
        self.assertIn(":focus-visible", self.html)
        self.assertIn("prefers-reduced-motion", self.html)
        self.assertIn('aria-live="polite"', self.html)
        self.assertIn("Links oficiais de afiliado", self.html)

        self.assertNotIn('href="#"', self.html)
        self.assertNotIn("TODO", self.html)
        self.assertNotIn("em breve", self.html.lower())

        texto_visivel = re.sub(r"<style[\s\S]*?</style>", " ", self.html)
        texto_visivel = re.sub(r"<script[\s\S]*?</script>", " ", texto_visivel)
        texto_visivel = re.sub(r"<[^>]+>", " ", texto_visivel)
        self.assertNotIn("—", texto_visivel)
        self.assertNotIn("–", texto_visivel)


if __name__ == "__main__":
    unittest.main()
