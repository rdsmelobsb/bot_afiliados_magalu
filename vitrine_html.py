"""
Grava a edição atual da vitrine dentro de `docs/index.html`, para que buscadores e
robôs de IA que não executam JavaScript também encontrem as ofertas.

Lê `docs/ofertas.json` e preenche os trechos entre `<!-- gerado:nome -->` e
`<!-- /gerado:nome -->`. O HTML espelha o que o script da página monta no navegador:
mudou lá (renderCapa, createDealCard), mude aqui. Também atualiza as datas de
`sitemap.xml` e `llms.txt`. 100% Python stdlib.
"""

from html import escape
import json
import math
import os
from pathlib import Path
import re

SITE = "https://ofertasgamestore.com.br/"
PERFIS_OFICIAIS = [
    "https://t.me/promosgeektech",
    "https://www.instagram.com/gamestore.afiliado/",
    "https://www.facebook.com/people/Gamestore/100094708423836/",
]
LOJAS = {
    "mercadolivre": ("Mercado Livre", "no"),
    "amazon": ("Amazon", "na"),
    "magalu": ("Magalu", "na"),
}
SETA = '<svg class="seta" aria-hidden="true"><use href="#forma-seta"></use></svg>'


def _brl(valor):
    texto = f"{float(valor or 0):,.2f}"
    return "R$\u00a0" + texto.replace(",", "_").replace(".", ",").replace("_", ".")


def _titulo(oferta):
    titulo = str(oferta.get("titulo") or oferta.get("nome_produto") or "Achado Gamestore")
    # Título cortado pelo gerador: tira a pontuação solta antes das reticências
    return re.sub(r"[\s,;:-]*\.\.\.$", "…", titulo)


def _loja(oferta):
    slug = oferta.get("loja_slug")
    return LOJAS.get(slug) or (str(oferta.get("loja") or "loja oficial"), "na")


def _na_loja(oferta):
    nome, preposicao = _loja(oferta)
    return f"{preposicao} {nome}"


def _desconto(oferta):
    return math.floor(float(oferta.get("desconto_percent") or 0))


def _queda(oferta):
    """Queda contra a mediana do histórico; abaixo de 5% não vira destaque."""
    queda = math.floor(float(oferta.get("queda_real_percent") or 0))
    return queda if queda >= 5 else 0


def _vantagem(oferta):
    return max(_queda(oferta), _desconto(oferta))


def _peso_na_capa(oferta):
    """Na capa, queda forte medida pelo radar vem antes do desconto que a loja anuncia."""
    return 100 + _queda(oferta) if _queda(oferta) >= 20 else _vantagem(oferta)


def _https(url):
    return isinstance(url, str) and url.strip().startswith("https://")


def _abre_link(oferta, atributos=""):
    return (
        f'<a{atributos} href="{escape(oferta["url_afiliado"])}" target="_blank" '
        f'rel="sponsored noopener noreferrer" data-oferta="{escape(str(oferta.get("id") or ""))}"'
    )


def _botao(oferta, texto):
    rotulo = escape(f"{texto}: {_titulo(oferta)}")
    link = _abre_link(oferta, ' class="botao"')
    return f'{link} aria-label="{rotulo}">{escape(texto)}{SETA}</a>'


def _preco(oferta, classe):
    completo = _brl(oferta.get("preco_atual"))
    reais, centavos = completo.split("\u00a0")[1].split(",")
    return (
        f'<p class="preco {classe}"><span class="sr-only">{completo}</span>'
        f'<small aria-hidden="true">R$</small><span aria-hidden="true">{reais}</span>'
        f'<small aria-hidden="true">,{centavos}</small></p>'
    )


def _preco_anterior(oferta, classe):
    referencia = float(oferta.get("preco_referencia") or 0)
    if oferta.get("economia_relevante") is not True or referencia <= float(oferta.get("preco_atual") or 0):
        return ""
    economia = float(oferta.get("economia_reais") or 0)
    extra = f", economize {_brl(economia)}" if economia >= 10 else ""
    return f'<p class="{classe}">De <s>{_brl(referencia)}</s>{extra}</p>'


def _faixa_queda(oferta, classe):
    if not _queda(oferta):
        return ""
    return (
        f'<p class="queda {classe}"><svg aria-hidden="true"><use href="#forma-queda"></use></svg>'
        f"{_queda(oferta)}% abaixo do habitual</p>"
    )


def _foto(oferta, imediata):
    if _https(oferta.get("imagem_url")):
        prioridade = 'fetchpriority="high"' if imediata else 'loading="lazy"'
        foto = f'<img alt="" decoding="async" {prioridade} src="{escape(oferta["imagem_url"])}">'
    else:
        foto = f'<span class="sem-foto">{escape(str(oferta.get("categoria") or _loja(oferta)[0]))}</span>'
    minima = oferta.get("menor_preco_historico") is True
    if minima or _desconto(oferta) >= 5:
        classe = "selo" if minima else "selo selo--desconto"
        texto = "Mínima observada" if minima else f"-{_desconto(oferta)}%"
        foto += f'<div class="{classe}"><svg aria-hidden="true"><use href="#forma-selo"></use></svg><span>{texto}</span></div>'
    return foto


def _capa_foto(oferta):
    atalho = ' class="materia-foto-link" tabindex="-1" aria-hidden="true"'
    return _foto(oferta, True) + _abre_link(oferta, atalho) + "></a>"


def _capa_texto(oferta):
    return (
        f'<h2 class="materia-titulo">{escape(_titulo(oferta))}</h2>'
        + _preco_anterior(oferta, "materia-de")
        + _faixa_queda(oferta, "materia-queda")
        + _preco(oferta, "materia-preco")
        + _botao(oferta, f"Ver oferta {_na_loja(oferta)}")
    )


def _chamada(oferta):
    if _peso_na_capa(oferta) > 100 or _queda(oferta) >= _desconto(oferta):
        return f"{_queda(oferta)}% abaixo do habitual"
    return f"{_desconto(oferta)}% off"


def _chamadas(ofertas):
    maiores = sorted(
        (o for o in ofertas[1:] if _vantagem(o) >= 5),
        key=_peso_na_capa,
        reverse=True,
    )[:3]
    return "".join(
        f"<li>{_abre_link(o)}><b>{_chamada(o)}</b><span>{escape(_titulo(o))}</span></a></li>" for o in maiores
    )


def _secoes(ofertas):
    minimas = sum(o.get("menor_preco_historico") is True for o in ofertas)
    secoes = [("todas", "Todas", len(ofertas))]
    secoes += [(slug, nome, sum(o.get("loja_slug") == slug for o in ofertas)) for slug, (nome, _) in LOJAS.items()]
    secoes.append(("minima", "Mínima observada", minimas))
    return "".join(
        f'<button type="button" class="secao{" is-active" if slug == "todas" else ""}" data-filtro="{slug}" '
        f'aria-pressed="{"true" if slug == "todas" else "false"}">{nome} <span class="qtd">{total}</span></button>'
        for slug, nome, total in secoes
    )


def _cartao(oferta):
    slug = oferta.get("loja_slug") if oferta.get("loja_slug") in LOJAS else "mercadolivre"
    destaque = _queda(oferta) >= 20 or _desconto(oferta) >= 50
    return (
        f'<article class="oferta oferta--{slug}{" oferta--destaque" if destaque else ""}" '
        f'style="view-transition-name: oferta-{int(oferta.get("posicao") or 0)};">'
        f'<div class="oferta-miolo"><div class="oferta-foto">{_foto(oferta, False)}</div>'
        f'<div class="oferta-texto"><h3 class="oferta-titulo">{escape(_titulo(oferta))}</h3>'
        + _preco_anterior(oferta, "oferta-de")
        + _faixa_queda(oferta, "oferta-queda")
        + '<div class="oferta-compra">'
        + _preco(oferta, "oferta-preco")
        + _botao(oferta, f"Ver {_na_loja(oferta)}")
        + "</div></div></div></article>"
    )


def _dados_estruturados(dados, ofertas):
    organizacao = SITE + "#organizacao"
    itens = []
    for posicao, oferta in enumerate(ofertas, 1):
        produto = {
            "@type": "Product",
            "name": _titulo(oferta),
            "category": str(oferta.get("categoria") or ""),
            "offers": {
                "@type": "Offer",
                "price": f"{float(oferta['preco_atual']):.2f}",
                "priceCurrency": "BRL",
                "url": oferta["url_afiliado"],
                "seller": {"@type": "Organization", "name": str(oferta.get("loja") or "")},
            },
        }
        if _https(oferta.get("imagem_url")):
            produto["image"] = oferta["imagem_url"]
        itens.append({"@type": "ListItem", "position": posicao, "item": produto})
    grafo = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "@id": organizacao,
                "name": "Gamestore",
                "url": SITE,
                "logo": SITE + "assets/logo-gamestore.png",
                "description": "Radar gratuito de ofertas de games, hardware, periféricos e tecnologia no Brasil, "
                "com histórico de preços de até 180 dias.",
                "sameAs": PERFIS_OFICIAIS,
            },
            {
                "@type": "WebSite",
                "@id": SITE + "#site",
                "name": "Gamestore",
                "url": SITE,
                "inLanguage": "pt-BR",
                "publisher": {"@id": organizacao},
            },
            {
                "@type": "CollectionPage",
                "@id": SITE + "#pagina",
                "name": "Achados do dia da Gamestore",
                "url": SITE,
                "inLanguage": "pt-BR",
                "isPartOf": {"@id": SITE + "#site"},
                "dateModified": dados["atualizado_em"],
                "mainEntity": {
                    "@type": "ItemList",
                    "name": "Achados do dia",
                    "numberOfItems": len(itens),
                    "itemListElement": itens,
                },
            },
        ],
    }
    # "<" escapado impede que um título de produto feche a tag <script>
    corpo = json.dumps(grafo, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    return f'<script type="application/ld+json">\n{corpo}\n</script>'


def _preencher(html, nome, conteudo):
    padrao = re.compile(rf"(<!-- gerado:{nome} -->).*?(<!-- /gerado:{nome} -->)", re.S)
    novo, trocas = padrao.subn(lambda m: m[1] + conteudo + m[2], html)
    if trocas != 1:
        raise ValueError(f"index.html deveria ter 1 trecho gerado:{nome}, tem {trocas}")
    return novo


def _trocar_data(texto, padrao, data):
    novo, trocas = re.subn(padrao, lambda m: m[1] + data, texto)
    if trocas != 1:
        raise ValueError(f"data não encontrada com {padrao}")
    return novo


def _gravar(caminho, texto):
    temporario = caminho.with_name(caminho.name + ".tmp")
    temporario.write_text(texto, encoding="utf-8")
    os.replace(temporario, caminho)


def atualizar_pagina(docs="docs"):
    """Grava a edição de ofertas.json na página. Sem ofertas válidas, não altera nada e retorna 0."""
    docs = Path(docs)
    dados = json.loads((docs / "ofertas.json").read_text(encoding="utf-8"))
    ofertas = [o for o in dados.get("ofertas") or [] if isinstance(o, dict) and _https(o.get("url_afiliado"))]
    if not ofertas:
        return 0

    capa, demais = ofertas[0], ofertas[1:]
    chamadas = _chamadas(ofertas)
    edicao = re.sub(r"\s*BRT\s*$", "", str(dados["atualizado_label"])).strip()
    n = len(demais)
    trechos = {
        "dados": _dados_estruturados(dados, ofertas),
        "abre-capa": f'<section class="capa" id="capa" data-edicao="{escape(dados["atualizado_em"])}" aria-label="Oferta de capa">',
        "edicao": escape(f"Edição de {edicao}"),
        "capa-foto": _capa_foto(capa),
        "capa-texto": _capa_texto(capa),
        "chamadas": f'<ul class="chamadas" id="capa-chamadas" aria-label="Também nesta edição"{"" if chamadas else " hidden"}>{chamadas}</ul>',
        "secoes": _secoes(ofertas),
        "contagem": f"{n} oferta{'' if n == 1 else 's'} e mais a da capa",
        "ofertas": "".join(map(_cartao, demais)),
    }
    html = (docs / "index.html").read_text(encoding="utf-8")
    for nome, conteudo in trechos.items():
        html = _preencher(html, nome, conteudo)

    data = dados["atualizado_em"][:10]
    sitemap = _trocar_data((docs / "sitemap.xml").read_text(encoding="utf-8"), r"(<lastmod>)\d{4}-\d{2}-\d{2}", data)
    llms = _trocar_data((docs / "llms.txt").read_text(encoding="utf-8"), r"(Atualizado em: )\d{4}-\d{2}-\d{2}", data)

    _gravar(docs / "index.html", html)
    _gravar(docs / "sitemap.xml", sitemap)
    _gravar(docs / "llms.txt", llms)
    return len(ofertas)


if __name__ == "__main__":
    print(f"Página atualizada com {atualizar_pagina()} ofertas")
