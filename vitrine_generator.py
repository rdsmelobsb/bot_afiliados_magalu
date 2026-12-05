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


def _calcular_economia_relevante(preco_atual, preco_antigo, preco_medio_historico, percentual_desconto, queda_real_percent):
    """
    Aplica a regra factual de economia relevante (>= 5% e >= R$ 15, ou >= 10% em itens baratos).
    Retorna `(economia_relevante, preco_referencia, economia_reais, desconto_exibicao)`.
    """
    atual = max(0.0, _safe_float(preco_atual, 0.0))
    ant = max(0.0, _safe_float(preco_antigo, 0.0))
    med = max(0.0, _safe_float(preco_medio_historico, 0.0))
    desc_vit = max(0.0, _safe_float(percentual_desconto, 0.0))
    queda = max(0.0, _safe_float(queda_real_percent, 0.0))

    ref = ant if ant > atual else (med if med > atual else 0.0)
    eco_reais = round(ref - atual, 2) if (atual > 0.0 and ref > atual) else 0.0
    pct_ref = round((eco_reais / ref) * 100.0, 2) if (ref > 0.0 and eco_reais > 0.0) else 0.0
    desc_efetivo = max(desc_vit, queda, pct_ref)

    eco_ok = (pct_ref >= 5.0) and (eco_reais >= 15.0 or pct_ref >= 10.0)
    desc_exibicao = int(round(desc_efetivo)) if desc_efetivo >= 5.0 else 0

    if not eco_ok:
        return False, 0.0, 0.0, desc_exibicao
    return True, round(ref, 2), eco_reais, desc_exibicao


def _converter_catalogo_para_mapas(df_todos_produtos):
    mapa_sku, mapa_url, mapa_nome = {}, {}, {}
    if df_todos_produtos is None:
        return mapa_sku, mapa_url, mapa_nome

    if hasattr(df_todos_produtos, "to_dict"):
        if getattr(df_todos_produtos, "empty", False):
            return mapa_sku, mapa_url, mapa_nome
        linhas = df_todos_produtos.to_dict(orient="records")
    elif isinstance(df_todos_produtos, list):
        linhas = [r for r in df_todos_produtos if isinstance(r, dict)]
    else:
        return mapa_sku, mapa_url, mapa_nome

    for row in linhas:
        sku = str(row.get("sku", "") or "").strip()
        url_af = str(row.get("url_afiliado", "") or "").strip()
        nome_norm = str(row.get("nome_produto", "") or "").strip().lower()[:40]
        if sku:
            mapa_sku[sku] = row
        if url_af:
            mapa_url[url_af] = row
        if nome_norm:
            mapa_nome[nome_norm] = row
    return mapa_sku, mapa_url, mapa_nome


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

    if callable(scorer_fn) and bruto_ops:
        bruto_ops = sorted(bruto_ops, key=scorer_fn, reverse=True)

    mapa_sku, mapa_url, mapa_nome = _converter_catalogo_para_mapas(df_todos_produtos)

    ofertas_finais = []
    skus_vistos = set()
    modelos_vistos = set()
    lojas_ativas = []

    for op in bruto_ops:
        if not isinstance(op, dict):
            continue
        sku = str(_primeiro_valido(op.get("sku_selecionado"), op.get("sku")) or "").strip()
        url_raw = str(_primeiro_valido(op.get("url_afiliado")) or "").strip()
        nome_raw = str(_primeiro_valido(op.get("nome_produto")) or "").strip()
        extra = (
            mapa_sku.get(sku)
            or mapa_url.get(url_raw)
            or mapa_nome.get(nome_raw.lower()[:40])
            or {}
        )

        url_candidata = _primeiro_valido(url_raw, extra.get("url_afiliado")) or ""
        loja_nome, loja_slug = _normalizar_loja(
            _primeiro_valido(op.get("loja"), extra.get("loja")),
            sku=sku,
            url=url_candidata,
        )
        url_final = _garantir_url_afiliado(url_candidata, loja_slug)
        if not url_final:
            continue

        preco_atual = round(_safe_float(_primeiro_valido(op.get("preco_atual"), extra.get("preco_atual")), 0.0), 2)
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

        preco_antigo = _primeiro_valido(op.get("preco_antigo"), extra.get("preco_antigo"))
        preco_medio = _primeiro_valido(op.get("preco_medio_historico"), extra.get("preco_medio_historico"))
        desc_vit = _primeiro_valido(op.get("percentual_desconto"), extra.get("percentual_desconto"))
        queda_real = _primeiro_valido(op.get("queda_real_percent"), extra.get("queda_real_percent"))
        is_min_hist = bool(
            op.get("menor_preco_historico")
            if op.get("menor_preco_historico") is not None and not _is_missing(op.get("menor_preco_historico"))
            else extra.get("menor_preco_historico", False)
        )

        eco_ok, preco_ref, eco_reais, desc_exib = _calcular_economia_relevante(
            preco_atual=preco_atual,
            preco_antigo=preco_antigo,
            preco_medio_historico=preco_medio,
            percentual_desconto=desc_vit,
            queda_real_percent=queda_real,
        )

        img_url = _sanitizar_url_https(_primeiro_valido(op.get("imagem_url"), extra.get("imagem_url")) or "")
        categoria = _limpar_texto_vitrine(
            _primeiro_valido(op.get("categoria"), extra.get("categoria")) or "Tech & Gamer",
            limite=36,
        )

        if is_min_hist:
            destaque = "Menor preço 180d"
        elif desc_exib >= 5:
            destaque = f"{desc_exib}% OFF"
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
