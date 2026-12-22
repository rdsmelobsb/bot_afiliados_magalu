import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import vitrine_html

DOCS = Path(__file__).resolve().parent.parent / "docs"
ARQUIVOS = ("index.html", "ofertas.json", "sitemap.xml", "llms.txt")


def _oferta(**campos):
    base = {
        "id": "SKU1",
        "posicao": 1,
        "titulo": "Headset Gamer",
        "loja": "Magalu",
        "loja_slug": "magalu",
        "categoria": "Áudio",
        "preco_atual": 1234.5,
        "preco_referencia": 2000.0,
        "desconto_percent": 38.27,
        "economia_reais": 765.5,
        "economia_relevante": True,
        "menor_preco_historico": False,
        "imagem_url": "https://img.example/a.jpg",
        "url_afiliado": "https://loja.example/p?a=1&b=2",
    }
    return {**base, **campos}


class TestVitrineHtml(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.docs = Path(tmp.name)
        for nome in ARQUIVOS:
            shutil.copy(DOCS / nome, self.docs / nome)

    def gerar(self, ofertas):
        dados = {
            "atualizado_em": "2027-01-15T20:04:00-03:00",
            "atualizado_label": "15/01 às 20h04 BRT",
            "ofertas": ofertas,
        }
        (self.docs / "ofertas.json").write_text(json.dumps(dados), encoding="utf-8")
        total = vitrine_html.atualizar_pagina(self.docs)
        return total, (self.docs / "index.html").read_text(encoding="utf-8")

    def dados_estruturados(self, html):
        blocos = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertEqual(len(blocos), 1)
        return {no["@type"]: no for no in json.loads(blocos[0])["@graph"]}

    def test_ofertas_precos_e_datas_ficam_no_html(self):
        total, html = self.gerar([_oferta(), _oferta(id="SKU2", posicao=2, titulo="SSD NVMe", desconto_percent=0)])
        self.assertEqual(total, 2)
        self.assertIn('<h2 class="materia-titulo">Headset Gamer</h2>', html)
        self.assertIn('<h3 class="oferta-titulo">SSD NVMe</h3>', html)
        self.assertIn("R$\u00a01.234,50", html)
        self.assertIn("Edição de 15/01 às 20h04<", html)
        self.assertIn("1 oferta e mais a da capa", html)
        self.assertIn("<lastmod>2027-01-15</lastmod>", (self.docs / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn("Atualizado em: 2027-01-15", (self.docs / "llms.txt").read_text(encoding="utf-8"))

    def test_links_de_loja_sao_patrocinados(self):
        _, html = self.gerar([_oferta(), _oferta(id="SKU2", posicao=2)])
        links = re.findall(r"<a [^>]*(?:data-oferta|data-destino=\"(?:mercadolivre|amazon|magalu)\")[^>]*>", html)
        self.assertGreaterEqual(len(links), 5)
        for link in links:
            self.assertIn('rel="sponsored noopener noreferrer"', link)
        self.assertIn('href="https://loja.example/p?a=1&amp;b=2"', html)

    def test_dados_estruturados(self):
        _, html = self.gerar([_oferta(), _oferta(id="SKU2", posicao=2, preco_atual=99)])
        nos = self.dados_estruturados(html)
        self.assertIn("https://www.instagram.com/gamestore.afiliado/", nos["Organization"]["sameAs"])
        itens = nos["CollectionPage"]["mainEntity"]["itemListElement"]
        self.assertEqual([i["item"]["offers"]["price"] for i in itens], ["1234.50", "99.00"])

    def test_titulo_malicioso_e_escapado(self):
        titulo = '</script><img src=x onerror="alert(1)"> \\1 & cia'
        _, html = self.gerar([_oferta(titulo=titulo)])
        self.assertNotIn("<img src=x", html)
        item = self.dados_estruturados(html)["CollectionPage"]["mainEntity"]["itemListElement"][0]
        self.assertEqual(item["item"]["name"], titulo)

    def test_repetir_nao_duplica_e_sem_ofertas_preserva(self):
        _, primeira = self.gerar([_oferta()])
        self.assertEqual(self.gerar([_oferta()])[1], primeira)
        for ofertas in ([], [_oferta(url_afiliado="javascript:alert(1)")]):
            total, html = self.gerar(ofertas)
            self.assertEqual(total, 0)
            self.assertEqual(html, primeira)

    def test_queda_medida_pelo_radar_aparece(self):
        _, html = self.gerar([
            _oferta(queda_real_percent=69.9),
            _oferta(id="SKU2", posicao=2, titulo="Loja", desconto_percent=49.2, queda_real_percent=4.9),
            _oferta(id="SKU3", posicao=3, titulo="Radar", desconto_percent=0, queda_real_percent=36.8),
        ])
        self.assertIn("69% abaixo do habitual</p>", html)
        self.assertNotIn("4% abaixo", html)
        chamadas = re.findall(r"<li><a [^>]*><b>(.*?)</b><span>(.*?)</span>", html)
        self.assertEqual(chamadas, [("36% abaixo do habitual", "Radar"), ("49% off", "Loja")])
        destaques = re.findall(r'oferta--destaque".*?class="oferta-titulo">(.*?)<', html)
        self.assertEqual(destaques, ["Radar"])

    def test_secoes_trazem_a_contagem_e_titulo_cortado_fica_limpo(self):
        _, html = self.gerar([
            _oferta(menor_preco_historico=True),
            _oferta(id="SKU2", posicao=2, loja_slug="amazon", titulo="Headset, Som 7.1,..."),
        ])
        for nome, total in (("Todas", 2), ("Mercado Livre", 0), ("Amazon", 1), ("Magalu", 1), ("Mínima observada", 1)):
            self.assertIn(f'>{nome} <span class="qtd">{total}</span></button>', html)
        self.assertIn('<h3 class="oferta-titulo">Headset, Som 7.1…</h3>', html)

    def test_trecho_ausente_falha_sem_gravar(self):
        pagina = self.docs / "index.html"
        pagina.write_text(pagina.read_text(encoding="utf-8").replace("<!-- gerado:ofertas -->", ""), encoding="utf-8")
        antes = [(self.docs / n).read_bytes() for n in ("index.html", "sitemap.xml", "llms.txt")]
        with self.assertRaises(ValueError):
            self.gerar([_oferta()])
        self.assertEqual([(self.docs / n).read_bytes() for n in ("index.html", "sitemap.xml", "llms.txt")], antes)

    def test_pagina_publicada_traz_ofertas_e_workflow_grava(self):
        html = (DOCS / "index.html").read_text(encoding="utf-8")
        self.assertIn('class="oferta-titulo"', html)
        self.assertIn('data-edicao="', html)
        workflow = (DOCS.parent / ".github" / "workflows" / "alpha-profit-bot.yml").read_text(encoding="utf-8")
        self.assertIn("python vitrine_html.py", workflow)
        self.assertIn("git add docs/ofertas.json docs/index.html docs/sitemap.xml docs/llms.txt", workflow)


if __name__ == "__main__":
    unittest.main()
