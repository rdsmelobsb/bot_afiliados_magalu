import re
import unittest
import xml.etree.ElementTree as ET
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
        self.assertTrue((self.docs_dir / "CNAME").is_file())
        self.assertEqual((self.docs_dir / "CNAME").read_text(encoding="utf-8").strip(), "ofertasgamestore.com.br")
        self.assertTrue((self.docs_dir / "robots.txt").is_file())
        robots = (self.docs_dir / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Sitemap: https://ofertasgamestore.com.br/sitemap.xml", robots)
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

        # Nomes de produtos vêm das lojas e não entram nas regras de texto da página
        fixo = re.sub(r"<!-- gerado:([\w-]+) -->[\s\S]*?<!-- /gerado:\1 -->", " ", self.html)
        self.assertNotIn('href="#"', self.html)
        self.assertNotIn("TODO", fixo)
        self.assertNotIn("em breve", fixo.lower())

        texto_visivel = re.sub(r"<style[\s\S]*?</style>", " ", fixo)
        texto_visivel = re.sub(r"<script[\s\S]*?</script>", " ", texto_visivel)
        texto_visivel = re.sub(r"<[^>]+>", " ", texto_visivel)
        self.assertNotIn("—", texto_visivel)
        self.assertNotIn("–", texto_visivel)

    def test_llms_txt_descoberta_no_head(self):
        self.assertIn(
            '<link rel="canonical" href="https://ofertasgamestore.com.br/" />',
            self.html,
        )
        self.assertIn('rel="alternate"', self.html)
        self.assertIn('type="text/markdown"', self.html)
        self.assertIn('href="./llms.txt"', self.html)

    def test_llms_txt_estrutura_e_links_oficiais(self):
        llms_path = self.docs_dir / "llms.txt"
        self.assertTrue(llms_path.is_file())
        conteudo = llms_path.read_text(encoding="utf-8")
        linhas = conteudo.splitlines()

        h1_linhas = [ln for ln in linhas if ln.startswith("# ") and not ln.startswith("## ")]
        self.assertEqual(h1_linhas, ["# Gamestore"])
        self.assertTrue(any(ln.startswith("> ") for ln in linhas))
        self.assertIn("Atualizado em:", conteudo)

        # Na especificacao llmstxt.org, toda secao H2 deve conter apenas listas de links
        em_secao_h2 = False
        for ln in linhas:
            if ln.startswith("## "):
                em_secao_h2 = True
                continue
            if em_secao_h2 and ln.strip():
                self.assertRegex(ln, r"^- \[[^\]]+\]\(https://[^)]+\): .+")

        urls_obrigatorias = [
            "https://ofertasgamestore.com.br/",
            "https://t.me/promosgeektech",
            "https://www.instagram.com/gamestore.afiliado/",
            "https://www.facebook.com/people/Gamestore/100094708423836/",
            "https://www.mercadolivre.com.br/social/rafaelmelo825?matt_word=rafaelmelo825&matt_tool=61727000&forceInApp=true",
            "https://www.amazon.com.br/gp/goldbox?tag=rdsmelobsb-20",
            "https://www.magazinevoce.com.br/magazinedealz/",
        ]
        for url in urls_obrigatorias:
            self.assertIn(url, conteudo)

        for proibido in ("—", "–", "superpowers", "TODO", "em breve", "incrível", "imperdível", "revolucione", "eleve seu nível"):
            self.assertNotIn(proibido.lower(), conteudo.lower())

    def test_sitemap_xml_descoberta_e_estrutura(self):
        self.assertIn('rel="sitemap"', self.html)
        self.assertIn('type="application/xml"', self.html)
        self.assertIn('href="./sitemap.xml"', self.html)

        sitemap_path = self.docs_dir / "sitemap.xml"
        self.assertTrue(sitemap_path.is_file())
        root = ET.fromstring(sitemap_path.read_text(encoding="utf-8"))
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        self.assertEqual(root.tag, "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset")

        urls = root.findall("sm:url", ns)
        self.assertEqual(len(urls), 1)
        loc = urls[0].find("sm:loc", ns)
        lastmod = urls[0].find("sm:lastmod", ns)
        self.assertIsNotNone(loc)
        self.assertIsNotNone(lastmod)
        self.assertEqual(loc.text, "https://ofertasgamestore.com.br/")
        self.assertRegex(lastmod.text, r"^\d{4}-\d{2}-\d{2}$")
        self.assertNotIn("index.html", loc.text)
        self.assertNotIn("superpowers", loc.text)

    def test_meta_description_e_seo_onpage(self):
        title_match = re.search(r"<title>([^<]+)</title>", self.html)
        self.assertIsNotNone(title_match)
        title = title_match.group(1).strip()
        self.assertGreaterEqual(len(title), 35)
        self.assertLessEqual(len(title), 60)

        desc_match = re.search(
            r'<meta\s+name="description"\s+content="([^"]+)"\s*/>',
            self.html,
        )
        self.assertIsNotNone(desc_match)
        desc = desc_match.group(1).strip()
        self.assertGreaterEqual(len(desc), 140)
        self.assertLessEqual(len(desc), 160)

        for termo in ("games", "até 180 dias", "Mercado Livre", "Magalu", "Amazon Brasil", "grátis"):
            self.assertIn(termo, desc)

        og_desc_match = re.search(
            r'<meta\s+property="og:description"\s+content="([^"]+)"\s*/>',
            self.html,
        )
        self.assertIsNotNone(og_desc_match)
        self.assertEqual(og_desc_match.group(1).strip(), desc)

        self.assertIn('<meta property="og:site_name" content="Gamestore" />', self.html)
        self.assertIn('<meta property="og:locale" content="pt_BR" />', self.html)
        self.assertIn('<meta property="og:url" content="https://ofertasgamestore.com.br/" />', self.html)
        self.assertIn(
            '<meta property="og:image" content="https://ofertasgamestore.com.br/assets/compartilhar.png" />',
            self.html,
        )
        self.assertTrue((self.docs_dir / "assets" / "compartilhar.png").is_file())
        self.assertIn('<meta name="twitter:card" content="summary_large_image" />', self.html)

    def test_vitrine_viva_estrutura_filtros_ga4_produto_e_seguranca(self):
        import json

        # 1. Arquivo docs/ofertas.json existe e tem schema válido
        ofertas_path = self.docs_dir / "ofertas.json"
        self.assertTrue(ofertas_path.is_file())
        dados = json.loads(ofertas_path.read_text(encoding="utf-8"))
        for chave in ("atualizado_em", "atualizado_label", "rodada", "total_ofertas", "ofertas"):
            self.assertIn(chave, dados)
        self.assertIsInstance(dados["ofertas"], list)

        # 2. Seção Vitrine Viva, filtros, busca e carregamento de ./ofertas.json
        self.assertIn('id="vitrine-ofertas"', self.html)
        self.assertIn('id="vitrine-grid"', self.html)
        self.assertIn('id="vitrine-busca"', self.html)
        self.assertIn('data-filtro="todas"', self.html)
        self.assertIn('data-filtro="mercadolivre"', self.html)
        self.assertIn('data-filtro="amazon"', self.html)
        self.assertIn('data-filtro="magalu"', self.html)
        self.assertIn('data-filtro="minima"', self.html)
        self.assertIn("./ofertas.json", self.html)

        # 3. Tracking GA4 por produto (click_produto + select_item + transport_type beacon)
        self.assertIn("click_produto", self.html)
        self.assertIn("select_item", self.html)
        self.assertIn("filter_vitrine", self.html)
        self.assertIn("transport_type", self.html)
        self.assertIn("item_id", self.html)
        self.assertIn("item_name", self.html)
        self.assertIn("preco_atual", self.html)
        self.assertIn("posicao", self.html)

        # 4. Segurança DOM: renderização segura sem innerHTML em dados dinâmicos e checagem https://
        self.assertIn("https://", self.html)
        self.assertNotIn(".innerHTML =", self.html)
        self.assertNotIn(".innerHTML=", self.html)


if __name__ == "__main__":
    unittest.main()
