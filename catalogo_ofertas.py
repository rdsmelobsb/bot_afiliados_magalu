"""Validação das candidatas e montagem de ofertas exclusivamente por SKU."""

import math
import re
import unicodedata
from urllib.parse import urlsplit


def _sku(valor):
    if isinstance(valor, bool) or not isinstance(valor, (str, int)):
        return ""
    texto = str(valor).strip()
    return "" if texto.lower() in {"nan", "none", "null"} else texto


def _url_https(valor):
    if not isinstance(valor, str):
        return ""
    url = valor.strip()
    if re.search(r"[\s\\<>]", url):
        return ""
    try:
        partes = urlsplit(url)
        if partes.scheme == "https" and partes.hostname and partes.username is None and partes.port != 0:
            return url
    except ValueError:
        pass
    return ""


def _numero(valor):
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return numero if math.isfinite(numero) and not isinstance(valor, bool) else 0.0


def indexar_candidatas(candidatas):
    """Mantém uma linha válida por SKU, sem recorrer a campos da resposta do modelo."""
    if hasattr(candidatas, "to_dict"):
        candidatas = candidatas.to_dict(orient="records")
    indice = {}
    for row in candidatas or []:
        if not isinstance(row, dict):
            continue
        sku = _sku(row.get("sku"))
        url = _url_https(row.get("url_afiliado"))
        preco = _numero(row.get("preco_atual"))
        nome = row.get("nome_produto")
        if not sku or sku in indice or not url or preco <= 0 or not isinstance(nome, str) or not nome.strip():
            continue
        item = {
            k: v for k, v in row.items()
            if v is not None and not (isinstance(v, float) and not math.isfinite(v))
        }
        item.update(sku=sku, nome_produto=nome.strip(), preco_atual=preco, url_afiliado=url)
        for campo in ("preco_antigo", "percentual_desconto", "preco_medio_historico", "queda_real_percent"):
            item[campo] = _numero(item.get(campo))
        item["menor_preco_historico"] = item.get("menor_preco_historico") is True
        item["imagem_url"] = _url_https(item.get("imagem_url"))
        indice[sku] = item
    return indice


# Rejeita o campo de texto inteiro para não deixar frases truncadas ou ambíguas.
_ALEGACAO_OU_LINK = re.compile(
    r"[$€£%@<>/\\]|\w\.\w|\b(?:https?|www|off|pix|reais|(?<!tempo )real|por cento|juros|cashback|"
    r"precos?|valor|metade|custa|custo|pague|pagando|menor|descont\w*|economi\w*|minim[ao]s?|recorde|historico|mediana|"
    r"barat\w*|abaixo|queda|caiu|frete|gratis|gratuit\w*|cupom|parcel\w*|estoque|"
    r"promocao|liquidacao|ultimas? unidades?|entrega|so hoje|"
    r"(?:por |apenas |so |de )(?:apenas |so )?(?:um|dois|tres|quatro|cinco|seis|sete|oito|nove|"
    r"dez|onze|doze|treze|catorze|quatorze|quinze|dez[ae]s?\w+|vinte|trinta|quarenta|cinquenta|"
    r"sessenta|setenta|oitenta|noventa|cem|cento|\w+centos|quinhentos|mil))\b"
)


def _texto_seguro(valor, nome, padrao):
    if not isinstance(valor, str) or not valor.strip():
        return padrao
    texto = " ".join(valor.split())
    normalizado = unicodedata.normalize("NFKD", texto.casefold())
    limpo = "".join(c for c in normalizado if not unicodedata.combining(c))
    if _ALEGACAO_OU_LINK.search(limpo):
        return padrao
    # Permite identificadores como PS5 e iPhone 17 que constem no nome coletado.
    tokens = re.findall(r"\w+", texto.casefold())
    modelo = re.findall(r"\w+", nome.casefold())
    for i, token in enumerate(tokens):
        if not any(c.isdigit() for c in token):
            continue
        if token not in modelo:
            return padrao
        if token.isdigit() and (not i or (tokens[i - 1], token) not in zip(modelo, modelo[1:])):
            return padrao
    return texto


def montar_oportunidades(sugestoes, indice):
    """Aceita apenas o identificador e os três campos de copy da sugestão."""
    vistas = set()
    ofertas = []
    for sugestao in sugestoes:
        if not isinstance(sugestao, dict):
            continue
        sku = _sku(sugestao.get("sku_selecionado", sugestao.get("sku")))
        if sku not in indice or sku in vistas:
            continue
        vistas.add(sku)
        produto = indice[sku]
        nome = produto["nome_produto"]
        copy = sugestao.get("copy_venda")
        if not isinstance(copy, dict):
            copy = {}
        ofertas.append({
            **produto,
            "sku_selecionado": sku,
            "copy_venda": {
                "titulo": _texto_seguro(copy.get("titulo"), nome, nome),
                "corpo": _texto_seguro(copy.get("corpo"), nome, ""),
                "cta": _texto_seguro(copy.get("cta"), nome, "Confira na loja!"),
            },
        })
    return ofertas
