"""
Gerador da Vitrine Viva (docs/ofertas.json) — 100% Python stdlib.

Exporta as melhores ofertas da rodada (ordenadas, deduplicadas e com tags de afiliado
verificadas) para consumo client-side em `docs/index.html` (GitHub Pages).
"""

from datetime import datetime, timedelta, timezone
import json
import logging
import math
import os
import re
import unicodedata
from urllib import parse as urllib_parse

from catalogo_ofertas import indexar_candidatas, montar_oportunidades
from precos import desconto_loja, numero_br

TZ_BRT = timezone(timedelta(hours=-3))
DEFAULT_VITRINE_PATH = os.path.join("docs", "ofertas.json")
AMAZON_TAG_PADRAO = "rdsmelobsb-20"
ML_MATT_TOOL_PADRAO = "61727000"
ML_MATT_WORD_PADRAO = "rafaelmelo825"


def _is_missing(val):
    if val is None:
        return True
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return True
    if isinstance(val, str):
        limpo = val.strip().lower()
        return limpo in ("", "nan", "none", "null")
    return False


def _safe_float(val, default=0.0):
    if _is_missing(val):
        return float(default)
    try:
        num = float(val)
    except (TypeError, ValueError):
        return float(default)
    if math.isnan(num) or math.isinf(num):
        return float(default)
    return num


def _primeiro_valido(*valores):
    for v in valores:
        if not _is_missing(v):
            return v
    return None


def _normalizar_loja(loja_raw, sku="", url=""):
    raw = "" if _is_missing(loja_raw) else str(loja_raw).strip().lower()
    sku_up = "" if _is_missing(sku) else str(sku).strip().upper()
    url_low = "" if _is_missing(url) else str(url).strip().lower()
    if "amazon" in raw or sku_up.startswith("AMZ_") or "amazon.com.br" in url_low:
        return "Amazon Brasil", "amazon"
    if (
        "mercado" in raw
        or sku_up.startswith("ML_")
        or sku_up.startswith("MLB")
        or "mercadolivre.com" in url_low
        or "mercadolibre.com" in url_low
    ):
        return "Mercado Livre", "mercadolivre"
    return "Magalu", "magalu"


_STOPWORDS_MODELO = {"de", "da", "do", "das", "dos", "em", "no", "na", "com", "para", "por"}


def _chave_modelo(nome_produto):
    bruto = unicodedata.normalize("NFKD", str(nome_produto or "").lower())
    sem_acentos = "".join(ch for ch in bruto if not unicodedata.combining(ch))
    tokens = [
        t for t in re.findall(r"[a-z0-9]+", sem_acentos)
        if t not in _STOPWORDS_MODELO
    ]
    if not tokens:
        return str(nome_produto or "").strip().lower()[:32]
    return " ".join(tokens[:5])


def _sanitizar_url_https(url_raw):
    if _is_missing(url_raw):
        return ""
    url = str(url_raw).strip()
    if not url:
        return ""
    parsed = urllib_parse.urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        return ""
    return urllib_parse.urlunparse(parsed._replace(scheme="https"))


def _garantir_url_afiliado(url_raw, loja_slug):
    """Garante HTTPS válido e impõe parâmetros de afiliado oficiais (sobrescrevendo tags alheias)."""
    url = _sanitizar_url_https(url_raw)
    if not url:
        return ""

    parsed = urllib_parse.urlparse(url)
    host = parsed.netloc.lower()
    qs = urllib_parse.parse_qs(parsed.query, keep_blank_values=True)

    if loja_slug == "mercadolivre" or "mercadolivre.com" in host or "mercadolibre.com" in host:
        qs["matt_tool"] = [ML_MATT_TOOL_PADRAO]
        qs["matt_word"] = [ML_MATT_WORD_PADRAO]
        if "forceInApp" not in qs:
            qs["forceInApp"] = ["true"]
        return urllib_parse.urlunparse(parsed._replace(query=urllib_parse.urlencode(qs, doseq=True)))

    if loja_slug == "amazon" or "amazon.com.br" in host:
        tag = (os.getenv("AMAZON_ASSOCIATE_TAG") or AMAZON_TAG_PADRAO).strip() or AMAZON_TAG_PADRAO
        qs["tag"] = [tag]
        return urllib_parse.urlunparse(parsed._replace(query=urllib_parse.urlencode(qs, doseq=True)))

    return url


def _inferir_rodada_brt(dt_brt):
    hora = dt_brt.hour
    if hora < 13:
        return "10h BRT"
    if hora < 18:
        return "15h BRT"
    return "20h BRT"


def _limpar_texto_vitrine(texto, limite=84):
    limpo = re.sub(r"\s+", " ", str(texto or "")).strip()
    limpo = limpo.replace("—", "-").replace("–", "-")
    if len(limpo) > limite:
        cortado = limpo[: limite - 1].rsplit(" ", 1)[0].strip()
        limpo = (cortado or limpo[: limite - 1].strip()) + "..."
    return limpo


def gerar_vitrine_ofertas_json(
    oportunidades_dict,
    df_todos_produtos=None,
    output_path=DEFAULT_VITRINE_PATH,
    max_itens=15,
    scorer_fn=None,
    agora_brt=None,
):
    """
    Gera e grava atomicamente `docs/ofertas.json` com os achados ranqueados da rodada.
    Retorna o dicionário completo gravado no JSON.
    """
    dt = agora_brt if isinstance(agora_brt, datetime) else datetime.now(TZ_BRT)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ_BRT)
    else:
        dt = dt.astimezone(TZ_BRT)

    bruto_ops = []
    if isinstance(oportunidades_dict, dict):
        bruto_ops = list(oportunidades_dict.get("oportunidades") or [])
    elif isinstance(oportunidades_dict, list):
        bruto_ops = list(oportunidades_dict)

    if df_todos_produtos is not None:
        bruto_ops = montar_oportunidades(bruto_ops, indexar_candidatas(df_todos_produtos))
    if callable(scorer_fn) and bruto_ops:
        bruto_ops = sorted(bruto_ops, key=scorer_fn, reverse=True)

    ofertas_finais = []
    skus_vistos = set()
    modelos_vistos = set()
    lojas_ativas = []

    for op in bruto_ops:
        if not isinstance(op, dict):
            continue
        sku = str(_primeiro_valido(op.get("sku_selecionado"), op.get("sku")) or "").strip()
        nome_raw = str(_primeiro_valido(op.get("nome_produto")) or "").strip()
        url_candidata = _primeiro_valido(op.get("url_afiliado")) or ""
        loja_nome, loja_slug = _normalizar_loja(op.get("loja"), sku=sku, url=url_candidata)
        url_final = _garantir_url_afiliado(url_candidata, loja_slug)
        if not url_final:
            continue

        preco_atual = round(_safe_float(op.get("preco_atual"), 0.0), 2)
        if preco_atual <= 0.0:
            continue

        copy = op.get("copy_venda") if isinstance(op.get("copy_venda"), dict) else {}
        titulo_raw = _primeiro_valido(copy.get("titulo"), nome_raw) or "Achado Gamestore"
        nome_produto = _limpar_texto_vitrine(nome_raw or titulo_raw, limite=110)
        titulo = _limpar_texto_vitrine(titulo_raw, limite=78)

        chave_sku = sku or url_final
        chave_mod = _chave_modelo(nome_raw or titulo_raw)
        if chave_sku in skus_vistos or (chave_mod and chave_mod in modelos_vistos):
            continue

        preco_antigo = op.get("preco_antigo")
        queda_real = op.get("queda_real_percent")
        is_min_hist = op.get("menor_preco_historico") is True

        desconto, economia, eco_ok = desconto_loja(preco_atual, preco_antigo)
        preco_ref = round(float(preco_antigo), 2) if eco_ok else 0.0
        eco_reais = economia if eco_ok else 0.0
        desc_exib = desconto if desconto >= 5 else 0.0

        img_url = _sanitizar_url_https(op.get("imagem_url") or "")
        categoria = _limpar_texto_vitrine(
            _primeiro_valido(op.get("categoria")) or "Tech & Gamer",
            limite=36,
        )

        if is_min_hist:
            destaque = "Menor preço registrado"
        elif desc_exib >= 5:
            destaque = f"{numero_br(desc_exib)}% OFF"
        else:
            destaque = "Oferta verificada"

        skus_vistos.add(chave_sku)
        if chave_mod:
            modelos_vistos.add(chave_mod)
        if loja_nome not in lojas_ativas:
            lojas_ativas.append(loja_nome)

        ofertas_finais.append({
            "id": sku or f"OFERTA_{len(ofertas_finais) + 1:02d}",
            "posicao": len(ofertas_finais) + 1,
            "titulo": titulo,
            "nome_produto": nome_produto,
            "loja": loja_nome,
            "loja_slug": loja_slug,
            "categoria": categoria,
            "preco_atual": preco_atual,
            "preco_referencia": preco_ref,
            "desconto_percent": desc_exib,
            "economia_reais": eco_reais,
            "economia_relevante": eco_ok,
            "menor_preco_historico": is_min_hist,
            "queda_real_percent": round(max(0.0, _safe_float(queda_real, 0.0)), 1),
            "imagem_url": img_url,
            "url_afiliado": url_final,
            "destaque": destaque,
        })
        if len(ofertas_finais) >= int(max_itens):
            break

    payload = {
        "atualizado_em": dt.isoformat(timespec="seconds"),
        "atualizado_label": dt.strftime("%d/%m às %Hh%M BRT"),
        "rodada": _inferir_rodada_brt(dt),
        "total_ofertas": len(ofertas_finais),
        "lojas_ativas": lojas_ativas,
        "ofertas": ofertas_finais,
    }

    destino_dir = os.path.dirname(os.path.abspath(output_path))
    if destino_dir:
        os.makedirs(destino_dir, exist_ok=True)
    tmp_path = f"{output_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f_out:
        json.dump(payload, f_out, ensure_ascii=False, indent=2, allow_nan=False)
        f_out.write("\n")
    os.replace(tmp_path, output_path)
    logging.info(
        f"🛍️ Vitrine Viva atualizada em {output_path}: {len(ofertas_finais)} ofertas ({payload['atualizado_label']})."
    )
    return payload
