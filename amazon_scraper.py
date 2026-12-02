import json
import logging
import os
import random
import re
import time
from html.parser import HTMLParser

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

AMAZON_TAG_PADRAO = "rdsmelobsb-20"

ROTAS_AMAZON_PADRAO = [
    ("https://www.amazon.com.br/gp/bestsellers/videogames", "Games"),
    ("https://www.amazon.com.br/gp/bestsellers/computers", "Informática"),
    ("https://www.amazon.com.br/gp/bestsellers/electronics", "Áudio & Geek"),
    ("https://www.amazon.com.br/gp/movers-and-shakers/videogames", "Games"),
    ("https://www.amazon.com.br/gp/movers-and-shakers/computers", "Informática"),
    ("https://www.amazon.com.br/gp/movers-and-shakers/electronics", "Áudio & Geek"),
]

# Tabela aproximada de comissões Amazon Associados Brasil (%)
TABELA_COMISSAO_AMAZON = {
    "games": 8.0,
    "console": 7.0,
    "playstation": 7.0,
    "xbox": 7.0,
    "nintendo": 7.0,
    "informática": 9.0,
    "informatica": 9.0,
    "computador": 9.0,
    "notebook": 8.0,
    "monitor": 9.0,
    "ssd": 9.0,
    "placa de vídeo": 8.0,
    "placa de video": 8.0,
    "áudio": 10.0,
    "audio": 10.0,
    "headset": 10.0,
    "fone": 10.0,
    "mouse": 10.0,
    "teclado": 10.0,
    "celular": 8.0,
    "smartphone": 8.0,
}

_TERMOS_BANIDOS_AMAZON = (
    "fralda",
    "shampoo",
    "condicionador",
    "sabonete",
    "detergente",
    "papel higiênico",
    "papel higienico",
    "cafeteira",
    "panela",
    "frigideira",
    "cueca",
    "calcinha",
    "meia ",
    "livro ",
    "capa comum",
    "edição kindle",
    "edicao kindle",
    "fechadura",
    "cadeado",
    "vitrola",
    "ração",
    "racao",
    "lenço umedecido",
    "lenco umedecido",
    "esponja",
)

_INDICADORES_CAPTCHA_AMAZON = (
    "validatecaptcha",
    "type the characters you see in this image",
    "enter the characters you see below",
    "api-services-support@amazon.com",
    "robot check",
    "digite os caracteres",
)

_INDICADORES_INTERSTITIAL_AMAZON = (
    "sorry! something went wrong",
    "clique no botão abaixo para continuar",
    "clique no botao abaixo para continuar",
    "continuar comprando",
)

_MAX_BYTES_INTERSTITIAL_AMAZON = 80_000

_USER_AGENTS_AMAZON = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
)

_RE_ASIN_PATH = re.compile(r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE)
_RE_ASIN_PURO = re.compile(r"^[A-Z0-9]{10}$", re.IGNORECASE)
_RE_DATA_ASIN_CARD = re.compile(r'data-asin\s*=\s*["\'][A-Z0-9]{10}["\']', re.IGNORECASE)
_RE_PRECO_BR = re.compile(r"R\$\s*([\d\.]+,\d{2})")
_RE_PRECO_SPANS_BR = re.compile(r"R\$\s*([\d\.]+)\s*,\s*(\d{2})")
_RE_PARCELAMENTO_BR = re.compile(r"\b\d+\s*x\s*(?:de\s*)?R\$", re.IGNORECASE)
_RE_IMG_RES = re.compile(r"\._AC_[A-Z]{2}\d+(?:,\d+)?_\.")


def obter_tag_amazon(tag=None):
    """Retorna a tag de Associado Amazon Brasil configurada."""
    cand = (tag or os.getenv("AMAZON_ASSOCIATE_TAG") or AMAZON_TAG_PADRAO).strip()
    return cand or AMAZON_TAG_PADRAO


def creators_api_disponivel():
    """Indica se as credenciais da Amazon Creators API (OAuth 2.0 pós-10 vendas/30d) estão configuradas."""
    return bool(
        (os.getenv("AMAZON_CREATORS_CLIENT_ID") or "").strip()
        and (os.getenv("AMAZON_CREATORS_CLIENT_SECRET") or "").strip()
    )


def extrair_asin_amazon(url_ou_texto):
    """Extrai o ASIN canônico de 10 caracteres alfanuméricos de uma URL Amazon ou ASIN puro."""
    bruto = str(url_ou_texto or "").strip()
    if not bruto:
        return ""
    if _RE_ASIN_PURO.match(bruto):
        return bruto.upper()
    m = _RE_ASIN_PATH.search(bruto)
    if m:
        return m.group(1).upper()
    m_data = re.search(r"data-asin=[\"']([A-Z0-9]{10})[\"']", bruto, re.IGNORECASE)
    if m_data:
        return m_data.group(1).upper()
    return ""


def converter_link_afiliado_amazon(url_ou_asin, tag=None):
    """Normaliza qualquer URL/ASIN da Amazon BR para o link canônico rastreado com ?tag=."""
    asin = extrair_asin_amazon(url_ou_asin)
    if not asin:
        return ""
    tag_limpa = obter_tag_amazon(tag)
    return f"https://www.amazon.com.br/dp/{asin}?tag={tag_limpa}"


def calcular_comissao_amazon(categoria_nome, nome_produto):
    """Calcula a taxa estimada de comissão Amazon Associados Brasil (%)."""
    texto = f"{categoria_nome or ''} {nome_produto or ''}".lower()
    for chave, taxa in TABELA_COMISSAO_AMAZON.items():
        if chave in texto:
            return round(float(taxa), 2)
    return 9.0


def extrair_melhor_imagem_amazon(raw_dynamic_image, fallback_src=""):
    """
    Extrai a URL de imagem de maior resolução a partir do JSON `data-a-dynamic-image`
    (suportando images-na.ssl-images-amazon.com e m.media-amazon.com) com fallback para `src`.
    """
    dyn = str(raw_dynamic_image or "").strip()
    if dyn.startswith("{"):
        try:
            parsed = json.loads(dyn)
            if isinstance(parsed, dict) and parsed:
                melhor_url = ""
                melhor_area = -1
                for url_cand, dims in parsed.items():
                    url_s = str(url_cand or "").strip()
                    if not url_s.startswith("http"):
                        continue
                    area = 0
                    if isinstance(dims, (list, tuple)) and len(dims) >= 2:
                        try:
                            area = int(dims[0]) * int(dims[1])
                        except (TypeError, ValueError):
                            area = 0
                    if area >= melhor_area:
                        melhor_area = area
                        melhor_url = url_s
                if melhor_url:
                    return melhor_url
        except Exception:
            m_url = re.search(r"https?://[^\s\"'\\}]+", dyn)
            if m_url:
                return m_url.group(0)

    fb = str(fallback_src or "").strip()
    if fb and not fb.startswith("data:image") and fb.startswith("http"):
        return fb
    return ""


def normalizar_imagem_amazon(url_imagem):
    """Promove miniaturas _AC_UL320_ da m.media-amazon.com para alta resolução _AC_SL1000_."""
    url = str(url_imagem or "").strip()
    if not url or url.startswith("data:image"):
        return ""
    if "m.media-amazon.com" in url:
        url = _RE_IMG_RES.sub("._AC_SL1000_.", url)
    return url


def limpar_preco_amazon(texto):
    """Converte string de preço brasileiro ('R$ 1.299,90') para float."""
    if texto is None:
        return None
    m = _RE_PRECO_BR.search(str(texto))
    if not m:
        return None
    num = m.group(1).replace(".", "").replace(",", ".")
    try:
        val = float(num)
        return round(val, 2) if val > 0 else None
    except ValueError:
        return None


def _extrair_precos_textos_card(texts):
    """Extrai preços à vista de nós de texto (incluindo spans fragmentados) ignorando parcelas ('10x de R$')."""
    precos = []
    textos_validos = [str(t or "") for t in (texts or []) if not _RE_PARCELAMENTO_BR.search(str(t or ""))]
    for txt in textos_validos:
        p = limpar_preco_amazon(txt)
        if p is not None:
            precos.append(p)
    if precos:
        return precos

    junto = " ".join(textos_validos)
    for inteiro, dec in _RE_PRECO_SPANS_BR.findall(junto):
        try:
            val = float(f"{inteiro.replace('.', '')}.{dec}")
            if val > 0:
                precos.append(round(val, 2))
        except ValueError:
            continue
    return precos


def _item_amazon_aderente(nome_produto, preco_atual):
    if not nome_produto or preco_atual is None or preco_atual < 25.0:
        return False
    nome_l = nome_produto.lower()
    if any(t in nome_l for t in _TERMOS_BANIDOS_AMAZON):
        return False
    return True


class _AmazonCatalogHTMLParser(HTMLParser):
    """Parser leve stdlib para cards de ranking (data-asin) em páginas públicas da Amazon BR."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self._current = None
        self._depth = 0
        self._in_title_anchor = False

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        asin = (attrs_dict.get("data-asin") or "").strip().upper()

        if self._current is None and asin and _RE_ASIN_PURO.match(asin):
            self._current = {
                "asin": asin,
                "href": "",
                "img": "",
                "img_alt": "",
                "texts": [],
            }
            self._depth = 1
            return

        if self._current is not None:
            self._depth += 1
            if tag == "a":
                href = attrs_dict.get("href") or ""
                if "/dp/" in href or "/gp/product/" in href:
                    if not self._current["href"]:
                        self._current["href"] = href
                    self._in_title_anchor = True
            elif tag == "img":
                src = extrair_melhor_imagem_amazon(
                    attrs_dict.get("data-a-dynamic-image"),
                    attrs_dict.get("src"),
                )
                if src and not self._current["img"]:
                    self._current["img"] = src
                alt = (attrs_dict.get("alt") or "").strip()
                if alt and not self._current["img_alt"]:
                    self._current["img_alt"] = alt

    def handle_endtag(self, tag):
        if self._current is not None:
            if tag == "a":
                self._in_title_anchor = False
            self._depth -= 1
            if self._depth <= 0:
                self.cards.append(self._current)
                self._current = None
                self._depth = 0

    def handle_data(self, data):
        if self._current is not None:
            txt = re.sub(r"\s+", " ", data or "").strip()
            if txt:
                self._current["texts"].append(txt)


def parsear_html_amazon_catalogo(html_content, categoria_padrao="Games", tag=None):
    """Extrai e normaliza produtos Tech/Gamer de HTML de ranking público da Amazon BR."""
    if not html_content:
        return []

    parser = _AmazonCatalogHTMLParser()
    parser.feed(str(html_content))

    itens = []
    asins_vistos = set()
    tag_limpa = obter_tag_amazon(tag)

    for card in parser.cards:
        asin = card.get("asin", "").upper()
        if not asin or asin in asins_vistos:
            continue

        precos = _extrair_precos_textos_card(card.get("texts", []))
        titulo_candidato = ""
        for txt in card.get("texts", []):
            if limpar_preco_amazon(txt) is None and len(txt) >= 12 and not txt.startswith("#") and "estrelas" not in txt.lower():
                if len(txt) > len(titulo_candidato):
                    titulo_candidato = txt

        nome = (card.get("img_alt") or titulo_candidato or "").strip()
        nome = re.sub(r"\s+", " ", nome)
        if not precos:
            continue

        preco_atual = min(precos)
        preco_antigo = max(precos) if len(precos) > 1 and max(precos) > preco_atual else preco_atual
        if not _item_amazon_aderente(nome, preco_atual):
            continue

        url_afiliado = converter_link_afiliado_amazon(asin, tag=tag_limpa)
        if not url_afiliado:
            continue

        desconto = 0.0
        if preco_antigo > preco_atual:
            desconto = round(((preco_antigo - preco_atual) / preco_antigo) * 100, 2)

        comissao = calcular_comissao_amazon(categoria_padrao, nome)
        lucro = round(preco_atual * (comissao / 100.0), 2)

        asins_vistos.add(asin)
        itens.append({
            "sku": f"AMZ_{asin}",
            "nome_produto": nome,
            "loja": "Amazon Brasil",
            "preco_atual": float(preco_atual),
            "preco_antigo": float(preco_antigo),
            "percentual_desconto": float(desconto),
            "categoria": categoria_padrao,
            "seller_id": "Amazon Brasil",
            "comissao_percent": comissao,
            "lucro_estimado_reais": lucro,
            "imagem_url": normalizar_imagem_amazon(card.get("img", "")),
            "url_afiliado": url_afiliado,
        })

    return itens


def diagnosticar_html_amazon_vazio(url, status_code, html_content):
    """Gera resumo diagnóstico quando uma resposta 200 OK sem CAPTCHA retorna 0 itens."""
    html_s = str(html_content or "")
    m_title = re.search(r"<title[^>]*>(.*?)</title>", html_s, re.IGNORECASE | re.DOTALL)
    title = re.sub(r"\s+", " ", m_title.group(1)).strip()[:80] if m_title else ""
    return {
        "url": url,
        "status_code": status_code,
        "bytes": len(html_s.encode("utf-8", errors="ignore")),
        "title": title,
        "qtd_data_asin": len(re.findall(r"data-asin=", html_s, re.IGNORECASE)),
        "qtd_rs": len(re.findall(r"R\$", html_s)),
    }


def _resposta_eh_bloqueio_amazon(status_code, html_content):
    if status_code in (403, 406, 429, 503):
        return True
    html_s = str(html_content or "")
    if not html_s:
        return False
    if _RE_DATA_ASIN_CARD.search(html_s):
        return False
    html_l = html_s.lower()
    if any(ind in html_l for ind in _INDICADORES_CAPTCHA_AMAZON):
        return True
    if len(html_s.encode("utf-8", errors="ignore")) <= _MAX_BYTES_INTERSTITIAL_AMAZON:
        return any(ind in html_l for ind in _INDICADORES_INTERSTITIAL_AMAZON)
    return False


def coletar_catalogo_amazon(
    rotas=None,
    tag=None,
    http_get=None,
    max_rotas=3,
    max_bloqueios=2,
    pausa_segundos=2.5,
    diagnosticar_fn=None,
):
    """
    Coleta ofertas públicas Tech/Gamer da Amazon Brasil com Circuit Breaker anti-CAPTCHA.
    Nunca tenta burlar CAPTCHA: detecta bloqueio, diagnostica e degrada com segurança.
    """
    stats = {
        "rotas_tentadas": 0,
        "bloqueios_waf": 0,
        "rotas_sem_itens": 0,
        "circuit_breaker_ativado": False,
        "total_itens": 0,
        "modo": "creators_api_pronta" if creators_api_disponivel() else "vitrines_publicas",
    }

    if http_get is None:
        if requests is None:
            logging.warning("Biblioteca 'requests' indisponível; pulando coleta Amazon Brasil.")
            return [], stats
        http_get = requests.get

    lista_rotas = list(rotas) if rotas is not None else list(ROTAS_AMAZON_PADRAO)
    if rotas is None and len(lista_rotas) > int(max_rotas):
        lista_rotas = random.sample(lista_rotas, k=int(max_rotas))
    else:
        lista_rotas = lista_rotas[: int(max_rotas)]

    tag_limpa = obter_tag_amazon(tag)
    itens_unicos = {}
    bloqueios_consecutivos = 0

    for idx, (url, categoria) in enumerate(lista_rotas):
        stats["rotas_tentadas"] += 1
        headers = {
            "User-Agent": random.choice(_USER_AGENTS_AMAZON),
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        try:
            resp = http_get(url, headers=headers, timeout=15)
            status_code = getattr(resp, "status_code", 0)
            html_content = getattr(resp, "text", "") or ""
        except Exception as e:
            logging.warning(f"Erro HTTP ao consultar Amazon Brasil ({url}): {e}")
            bloqueios_consecutivos += 1
            stats["bloqueios_waf"] += 1
            if bloqueios_consecutivos >= int(max_bloqueios):
                stats["circuit_breaker_ativado"] = True
                logging.warning("🛡️ Circuit Breaker Amazon Brasil ativado após falhas consecutivas.")
                break
            continue

        if _resposta_eh_bloqueio_amazon(status_code, html_content):
            bloqueios_consecutivos += 1
            stats["bloqueios_waf"] += 1
            if diagnosticar_fn is not None:
                diagnosticar_fn("Amazon Brasil", url, status_code, html_content, "captcha_ou_waf")
            else:
                logging.warning(
                    f"🚧 [Amazon Brasil] Bloqueio/CAPTCHA detectado (status={status_code}) em {url}."
                )
            if bloqueios_consecutivos >= int(max_bloqueios):
                stats["circuit_breaker_ativado"] = True
                logging.warning(
                    "🛡️ Circuit Breaker Amazon Brasil ativado (zero bypass de CAPTCHA). "
                    "Demais lojas seguem normalmente."
                )
                break
            continue

        bloqueios_consecutivos = 0
        extraidos = parsear_html_amazon_catalogo(html_content, categoria_padrao=categoria, tag=tag_limpa)
        if not extraidos:
            stats["rotas_sem_itens"] += 1
            diag = diagnosticar_html_amazon_vazio(url, status_code, html_content)
            logging.warning(
                f"🔍 [Amazon Brasil] 0 itens extraídos sem CAPTCHA | status={diag['status_code']} "
                f"| bytes={diag['bytes']} | data-asin={diag['qtd_data_asin']} | R$={diag['qtd_rs']} "
                f"| title='{diag['title']}' | url={diag['url']}"
            )
        for item in extraidos:
            itens_unicos.setdefault(item["sku"], item)

        if pausa_segundos > 0 and idx < len(lista_rotas) - 1:
            time.sleep(pausa_segundos)

    resultado = list(itens_unicos.values())
    stats["total_itens"] = len(resultado)
    return resultado, stats
