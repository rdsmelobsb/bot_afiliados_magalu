import logging
import os
import re
import time

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"
_RE_URL = re.compile(r"https?://\S+", re.IGNORECASE)


def _env_bool(nome, default=False):
    val = os.getenv(nome)
    if val is None:
        return bool(default)
    return str(val).strip().lower() in ("1", "true", "yes", "on", "sim")


def ig_habilitado():
    """Retorna True somente quando IG_ENABLED=true."""
    return _env_bool("IG_ENABLED", False)


def limpar_urls_legenda_ig(texto):
    """Remove URLs cruas (não clicáveis no Instagram) preservando quebras de linha."""
    limpo = _RE_URL.sub("", str(texto or ""))
    linhas = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in limpo.splitlines()]
    return "\n".join(linhas).strip()


def formatar_legenda_ig(oportunidade, preco_antigo=None):
    """Formata legenda limpa para o Instagram (@gamestore.afiliado) sem links e com CTA para Link na Bio + Telegram."""
    copy = oportunidade.get("copy_venda", {}) or {}
    titulo = limpar_urls_legenda_ig(copy.get("titulo") or oportunidade.get("nome_produto") or "Super Oferta!")
    corpo = limpar_urls_legenda_ig(copy.get("corpo") or "")
    cta = limpar_urls_legenda_ig(copy.get("cta") or "Aproveite antes que o preço suba!")
    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    desconto = float(oportunidade.get("percentual_desconto", 0.0) or 0.0)

    loja_raw = str(oportunidade.get("loja", "") or "").lower()
    if "amazon" in loja_raw:
        badge = "🟠 [AMAZON BR]"
    elif "mercado" in loja_raw:
        badge = "🟡 [MERCADO LIVRE]"
    else:
        badge = "🔵 [MAGALU]"

    media_ant = float(oportunidade.get("preco_medio_historico") or 0.0)
    ref_preco = (
        float(preco_antigo)
        if (preco_antigo and float(preco_antigo) > preco_atual)
        else (media_ant if media_ant > preco_atual else 0.0)
    )
    economia = round(ref_preco - preco_atual, 2) if (preco_atual > 0 and ref_preco > preco_atual) else 0.0
    eco_pct = round((economia / ref_preco) * 100.0, 2) if (ref_preco > 0 and economia > 0) else 0.0
    eco_relevante = (eco_pct >= 5.0) and (economia >= 15.0 or eco_pct >= 10.0)

    is_min_hist = bool(oportunidade.get("menor_preco_historico"))
    if is_min_hist:
        linha1 = f"📉 MENOR PREÇO 180D: {titulo} por R$ {preco_atual:.2f}" if preco_atual > 0 else f"📉 MENOR PREÇO 180D: {titulo}"
    elif eco_relevante and economia >= 20:
        linha1 = f"🔥 Economize R$ {economia:.0f}: {titulo}"
    else:
        linha1 = f"🔥 {titulo} por R$ {preco_atual:.2f}" if preco_atual > 0 else f"🔥 {titulo}"

    if is_min_hist and media_ant > preco_atual:
        linha2 = f"{badge} • Mediana 180d: R$ {media_ant:.2f}"
    else:
        linha2 = badge

    linhas = [linha1, linha2, ""]
    if corpo:
        linhas.extend([corpo, ""])

    if eco_relevante and preco_antigo and float(preco_antigo) > preco_atual:
        linhas.append(f"❌ De: R$ {float(preco_antigo):.2f}")
    if desconto >= 5:
        linhas.append(f"✅ Por apenas: R$ {preco_atual:.2f} ({desconto:.0f}% OFF!)")
    else:
        linhas.append(f"✅ Por apenas: R$ {preco_atual:.2f}")

    linhas.extend([
        "",
        f"⚡ {cta}",
        "🔗 Link direto no Link na Bio (@gamestore.afiliado)",
        "📢 Alertas em tempo real no Telegram: @promosgeektech",
        "",
        "#SetupGamer #PromocaoGamer #HardwareBR #OfertasTech #Gamestore",
    ])
    return "\n".join(linhas)


def resolver_ig_user_id(page_token, ig_user_id=None, http_get=None):
    """Retorna IG_USER_ID configurado ou tenta descobrir via /me/accounts?fields=instagram_business_account."""
    cand = (ig_user_id or os.getenv("IG_USER_ID") or "").strip()
    if cand:
        return cand
    if not page_token:
        return ""
    if http_get is None:
        if requests is None:
            return ""
        http_get = requests.get
    try:
        resp = http_get(
            f"{GRAPH_API_BASE}/me/accounts",
            params={"fields": "id,name,instagram_business_account", "access_token": page_token},
            timeout=12,
        )
        if getattr(resp, "status_code", 0) == 200:
            for conta in (resp.json() or {}).get("data", []):
                ig_acc = conta.get("instagram_business_account") or {}
                if ig_acc.get("id"):
                    return str(ig_acc["id"])
    except Exception as e:
        logging.warning(f"Falha ao descobrir IG_USER_ID via /me/accounts: {e}")
    return ""


def obter_url_publica_foto_fb(photo_id, page_token, http_get=None):
    """Consulta a URL pública de maior resolução na CDN da Meta a partir de um photo_id do Facebook."""
    if not photo_id or not page_token:
        return ""
    if http_get is None:
        if requests is None:
            return ""
        http_get = requests.get
    try:
        resp = http_get(
            f"{GRAPH_API_BASE}/{photo_id}",
            params={"fields": "images", "access_token": page_token},
            timeout=12,
        )
        if getattr(resp, "status_code", 0) == 200:
            imagens = (resp.json() or {}).get("images") or []
            if imagens and isinstance(imagens, list):
                return str(imagens[0].get("source") or "").strip()
        else:
            logging.warning(
                f"📸 [IG CDN] Falha ao consultar images de photo_id={photo_id} "
                f"(status={getattr(resp, 'status_code', 0)})."
            )
    except Exception as e:
        logging.warning(f"📸 [IG CDN] Exceção ao consultar photo_id={photo_id}: {e}")
    return ""


def obter_url_publica_video_fb(video_id, page_token, max_tentativas=4, intervalo=5.0, http_get=None):
    """Consulta a URL pública MP4 (source) na CDN da Meta com backoff curto após upload no Facebook."""
    if not video_id or not page_token:
        return ""
    if http_get is None:
        if requests is None:
            return ""
        http_get = requests.get

    for tentativa in range(1, max(1, int(max_tentativas)) + 1):
        try:
            resp = http_get(
                f"{GRAPH_API_BASE}/{video_id}",
                params={"fields": "source", "access_token": page_token},
                timeout=12,
            )
            if getattr(resp, "status_code", 0) == 200:
                src = str((resp.json() or {}).get("source") or "").strip()
                if src:
                    return src
        except Exception as e:
            logging.warning(f"🎬 [IG CDN] Exceção na tentativa {tentativa} para video_id={video_id}: {e}")

        if tentativa < max_tentativas and intervalo > 0:
            time.sleep(intervalo)

    logging.warning(f"🎬 [IG CDN] URL source indisponível para video_id={video_id} após {max_tentativas} tentativas.")
    return ""


def aguardar_container_ig(creation_id, page_token, timeout_segundos=60, intervalo=5.0, http_get=None):
    """Faz polling no status_code/status do container de mídia do Instagram até FINISHED (ou aborta em ERROR/EXPIRED/timeout)."""
    if not creation_id or not page_token:
        return False
    if http_get is None:
        if requests is None:
            return False
        http_get = requests.get

    deadline = time.monotonic() + max(0, float(timeout_segundos))
    while True:
        try:
            resp = http_get(
                f"{GRAPH_API_BASE}/{creation_id}",
                params={"fields": "status_code,status", "access_token": page_token},
                timeout=12,
            )
            if getattr(resp, "status_code", 0) == 200:
                data_st = resp.json() or {}
                status = str(data_st.get("status_code") or "").upper()
                detalhe = str(data_st.get("status") or "").strip()
                if status == "FINISHED":
                    return True
                if status in ("ERROR", "EXPIRED"):
                    logging.warning(
                        f"⚠️ [IG] Container {creation_id} falhou com status_code={status}"
                        + (f" | detalhe={detalhe}" if detalhe else ".")
                    )
                    return False
        except Exception as e:
            logging.warning(f"⚠️ [IG] Exceção no polling do container {creation_id}: {e}")

        if time.monotonic() >= deadline:
            logging.warning(f"⚠️ [IG] Timeout ({timeout_segundos}s) aguardando container {creation_id}.")
            return False
        if intervalo > 0:
            time.sleep(intervalo)


def _publicar_container_ig(ig_user_id, page_token, creation_id, http_post):
    try:
        resp_pub = http_post(
            f"{GRAPH_API_BASE}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": page_token},
            timeout=20,
        )
        if getattr(resp_pub, "status_code", 0) == 200:
            return str((resp_pub.json() or {}).get("id") or "").strip() or None
        logging.warning(
            f"⚠️ [IG] Falha em /media_publish ({getattr(resp_pub, 'status_code', 0)}): "
            f"{getattr(resp_pub, 'text', '')[:300]}"
        )
    except Exception as e:
        logging.warning(f"⚠️ [IG] Exceção em /media_publish: {e}")
    return None


def publicar_foto_feed_ig(
    ig_user_id, page_token, image_url, caption, timeout_segundos=30, intervalo=3.0, http_get=None, http_post=None
):
    """Publica foto no Feed do Instagram via Graph API (/media -> polling FINISHED -> /media_publish)."""
    if not ig_user_id or not page_token or not image_url:
        return None
    if http_post is None:
        if requests is None:
            return None
        http_post = requests.post
    try:
        resp = http_post(
            f"{GRAPH_API_BASE}/{ig_user_id}/media",
            data={
                "image_url": image_url,
                "caption": limpar_urls_legenda_ig(caption),
                "access_token": page_token,
            },
            timeout=20,
        )
        if getattr(resp, "status_code", 0) != 200:
            logging.warning(
                f"⚠️ [IG Feed] Falha ao criar container ({getattr(resp, 'status_code', 0)}): "
                f"{getattr(resp, 'text', '')[:300]}"
            )
            return None
        creation_id = (resp.json() or {}).get("id")
        if not creation_id:
            return None
        if not aguardar_container_ig(
            creation_id, page_token, timeout_segundos=timeout_segundos, intervalo=intervalo, http_get=http_get
        ):
            return None
        return _publicar_container_ig(ig_user_id, page_token, creation_id, http_post)
    except Exception as e:
        logging.warning(f"⚠️ [IG Feed] Exceção ao publicar foto: {e}")
        return None


def publicar_story_ig(
    ig_user_id, page_token, image_url, timeout_segundos=30, intervalo=3.0, http_get=None, http_post=None
):
    """Publica Story 9:16 estático no Instagram via Graph API (media_type=STORIES + polling FINISHED)."""
    if not ig_user_id or not page_token or not image_url:
        return None
    if http_post is None:
        if requests is None:
            return None
        http_post = requests.post
    try:
        resp = http_post(
            f"{GRAPH_API_BASE}/{ig_user_id}/media",
            data={
                "media_type": "STORIES",
                "image_url": image_url,
                "access_token": page_token,
            },
            timeout=20,
        )
        if getattr(resp, "status_code", 0) != 200:
            logging.warning(
                f"⚠️ [IG Story] Falha ao criar container ({getattr(resp, 'status_code', 0)}): "
                f"{getattr(resp, 'text', '')[:300]}"
            )
            return None
        creation_id = (resp.json() or {}).get("id")
        if not creation_id:
            return None
        if not aguardar_container_ig(
            creation_id, page_token, timeout_segundos=timeout_segundos, intervalo=intervalo, http_get=http_get
        ):
            return None
        return _publicar_container_ig(ig_user_id, page_token, creation_id, http_post)
    except Exception as e:
        logging.warning(f"⚠️ [IG Story] Exceção ao publicar story: {e}")
        return None


def publicar_reel_ig_resumable(
    ig_user_id,
    page_token,
    mp4_path,
    caption,
    timeout_segundos=90,
    intervalo=5.0,
    max_tentativas=2,
    intervalo_retry=3.0,
    thumb_offset=None,
    cover_url=None,
    share_to_feed=True,
    http_get=None,
    http_post=None,
):
    """Publica Reel 9:16 no Instagram via Resumable Upload binário oficial (rupload.facebook.com/ig-api-upload)."""
    if not ig_user_id or not page_token or not mp4_path or not os.path.exists(mp4_path):
        return None
    if http_post is None:
        if requests is None:
            return None
        http_post = requests.post

    with open(mp4_path, "rb") as f_mp4:
        mp4_bytes = f_mp4.read()
    size_bytes = len(mp4_bytes)
    size_kb = size_bytes // 1024
    tentativas_total = max(1, int(max_tentativas))

    for tentativa in range(1, tentativas_total + 1):
        t0 = time.monotonic()
        try:
            payload_init = {
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": limpar_urls_legenda_ig(caption),
                "share_to_feed": "true" if share_to_feed else "false",
                "access_token": page_token,
            }
            if cover_url:
                payload_init["cover_url"] = str(cover_url).strip()
            elif thumb_offset is not None and int(thumb_offset) > 0:
                payload_init["thumb_offset"] = str(int(thumb_offset))

            resp = http_post(
                f"{GRAPH_API_BASE}/{ig_user_id}/media",
                data=payload_init,
                timeout=25,
            )
            if getattr(resp, "status_code", 0) != 200:
                logging.warning(
                    f"⚠️ [IG Reel Resumable] Falha ao criar sessão (tentativa {tentativa}/{tentativas_total}, "
                    f"status={getattr(resp, 'status_code', 0)}): {getattr(resp, 'text', '')[:300]}"
                )
                if tentativa < tentativas_total and intervalo_retry > 0:
                    time.sleep(intervalo_retry)
                continue

            data_c = resp.json() or {}
            creation_id = data_c.get("id")
            upload_uri = data_c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{creation_id}"
            if not creation_id:
                return None

            # Headers idênticos à especificação cURL oficial da Meta e ao upload de Facebook Reels
            # (sem Content-Type: application/octet-stream, que pode causar ProcessingFailedError no rupload)
            resp_up = http_post(
                upload_uri,
                headers={
                    "Authorization": f"OAuth {page_token}",
                    "offset": "0",
                    "file_size": str(size_bytes),
                },
                data=mp4_bytes,
                timeout=90,
            )
            elapsed = time.monotonic() - t0
            if getattr(resp_up, "status_code", 0) != 200:
                logging.warning(
                    f"⚠️ [IG Reel Resumable] Falha no upload binário (tentativa {tentativa}/{tentativas_total}, "
                    f"status={getattr(resp_up, 'status_code', 0)}, {size_kb} KB, {elapsed:.1f}s, "
                    f"creation_id={creation_id}): {getattr(resp_up, 'text', '')[:300]}"
                )
                if tentativa < tentativas_total and intervalo_retry > 0:
                    time.sleep(intervalo_retry)
                continue

            if not aguardar_container_ig(
                creation_id,
                page_token,
                timeout_segundos=timeout_segundos,
                intervalo=intervalo,
                http_get=http_get,
            ):
                if tentativa < tentativas_total and intervalo_retry > 0:
                    time.sleep(intervalo_retry)
                continue
            return _publicar_container_ig(ig_user_id, page_token, creation_id, http_post)
        except Exception as e:
            elapsed = time.monotonic() - t0
            logging.warning(
                f"⚠️ [IG Reel Resumable] Exceção ao publicar Reel (tentativa {tentativa}/{tentativas_total}, "
                f"{size_kb} KB, {elapsed:.1f}s): {e}"
            )
            if tentativa < tentativas_total and intervalo_retry > 0:
                time.sleep(intervalo_retry)
    return None


def publicar_reel_ig(
    ig_user_id,
    page_token,
    video_url,
    caption,
    timeout_segundos=60,
    intervalo=5.0,
    thumb_offset=None,
    cover_url=None,
    share_to_feed=True,
    http_get=None,
    http_post=None,
):
    """Publica Reel 9:16 no Instagram via Graph API (media_type=REELS + polling FINISHED + /media_publish)."""
    if not ig_user_id or not page_token or not video_url:
        return None
    if http_post is None:
        if requests is None:
            return None
        http_post = requests.post
    try:
        payload_reel = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": limpar_urls_legenda_ig(caption),
            "share_to_feed": "true" if share_to_feed else "false",
            "access_token": page_token,
        }
        if cover_url:
            payload_reel["cover_url"] = str(cover_url).strip()
        elif thumb_offset is not None and int(thumb_offset) > 0:
            payload_reel["thumb_offset"] = str(int(thumb_offset))

        resp = http_post(
            f"{GRAPH_API_BASE}/{ig_user_id}/media",
            data=payload_reel,
            timeout=25,
        )
        if getattr(resp, "status_code", 0) != 200:
            logging.warning(
                f"⚠️ [IG Reel] Falha ao criar container ({getattr(resp, 'status_code', 0)}): "
                f"{getattr(resp, 'text', '')[:300]}"
            )
            return None
        creation_id = (resp.json() or {}).get("id")
        if not creation_id:
            return None
        if not aguardar_container_ig(
            creation_id,
            page_token,
            timeout_segundos=timeout_segundos,
            intervalo=intervalo,
            http_get=http_get,
        ):
            return None
        return _publicar_container_ig(ig_user_id, page_token, creation_id, http_post)
    except Exception as e:
        logging.warning(f"⚠️ [IG Reel] Exceção ao publicar Reel: {e}")
        return None


def espelhar_foto_fb_no_ig(photo_id, page_token, caption, ig_user_id=None, http_get=None, http_post=None):
    """Helper isolado: obtém URL da CDN Meta de photo_id e publica no Feed do Instagram."""
    if not ig_habilitado():
        return None
    ig_id = resolver_ig_user_id(page_token, ig_user_id=ig_user_id, http_get=http_get)
    if not ig_id:
        logging.warning("⚠️ [IG Feed] IG_USER_ID não configurado/encontrado. Pulando espelhamento.")
        return None
    img_url = obter_url_publica_foto_fb(photo_id, page_token, http_get=http_get)
    if not img_url:
        return None
    media_id = publicar_foto_feed_ig(ig_id, page_token, img_url, caption, http_post=http_post)
    if media_id:
        logging.info(f"📸 [IG Feed] Publicado com sucesso no Instagram (media_id={media_id})!")
    return media_id


def espelhar_story_fb_no_ig(photo_id, page_token, ig_user_id=None, http_get=None, http_post=None):
    """Helper isolado: obtém URL da CDN Meta de photo_id e publica como Story 9:16 no Instagram."""
    if not ig_habilitado() or not _env_bool("IG_STORIES_ENABLED", True):
        return None
    ig_id = resolver_ig_user_id(page_token, ig_user_id=ig_user_id, http_get=http_get)
    if not ig_id:
        logging.warning("⚠️ [IG Story] IG_USER_ID não configurado/encontrado. Pulando espelhamento.")
        return None
    img_url = obter_url_publica_foto_fb(photo_id, page_token, http_get=http_get)
    if not img_url:
        return None
    media_id = publicar_story_ig(ig_id, page_token, img_url, http_post=http_post)
    if media_id:
        logging.info(f"📱 [IG Story] Publicado com sucesso no Instagram (media_id={media_id})!")
    return media_id


def espelhar_reel_fb_no_ig(
    video_id,
    page_token,
    caption,
    ig_user_id=None,
    mp4_path=None,
    thumb_offset=2500,
    cover_url=None,
    share_to_feed=True,
    http_get=None,
    http_post=None,
):
    """Helper isolado: publica Reel no Instagram via Resumable Upload (mp4_path) ou fallback CDN Meta (video_id)."""
    if not ig_habilitado() or not _env_bool("IG_REELS_ENABLED", True):
        return None
    ig_id = resolver_ig_user_id(page_token, ig_user_id=ig_user_id, http_get=http_get)
    if not ig_id:
        logging.warning("⚠️ [IG Reel] IG_USER_ID não configurado/encontrado. Pulando espelhamento.")
        return None

    media_id = None
    if mp4_path and os.path.exists(mp4_path):
        media_id = publicar_reel_ig_resumable(
            ig_id,
            page_token,
            mp4_path,
            caption,
            thumb_offset=thumb_offset,
            cover_url=cover_url,
            share_to_feed=share_to_feed,
            http_get=http_get,
            http_post=http_post,
        )
    if not media_id and video_id:
        vid_url = obter_url_publica_video_fb(video_id, page_token, http_get=http_get)
        if vid_url:
            host_vid = vid_url.split("/")[2] if "://" in vid_url else "unknown"
            logging.info(f"🎬 [IG Reel] Acionando fallback via video_url (host={host_vid})...")
            media_id = publicar_reel_ig(
                ig_id,
                page_token,
                vid_url,
                caption,
                thumb_offset=thumb_offset,
                cover_url=cover_url,
                share_to_feed=share_to_feed,
                http_get=http_get,
                http_post=http_post,
            )
    if media_id:
        logging.info(
            f"🎬 [IG Reel] Publicado com sucesso no Instagram (media_id={media_id}, "
            f"share_to_feed={share_to_feed}, thumb_offset={thumb_offset})!"
        )
    return media_id


def formatar_legenda_carrossel_ig(ofertas):
    """Monta legenda limpa (sem URLs) para o Carrossel Light 'Radar do Dia — Top 3 Achados' no Instagram."""
    linhas = [
        "📊 RADAR 180D • TOP 3 ACHADOS DE HOJE",
        "Preços conferidos contra a mediana dos últimos 180 dias — sem metade do dobro.",
        "",
    ]
    for idx, item in enumerate(list(ofertas or [])[:3], start=1):
        op = item[0] if isinstance(item, (tuple, list)) else item
        preco_ant = item[2] if isinstance(item, (tuple, list)) and len(item) >= 3 else op.get("preco_antigo")
        copy = (op or {}).get("copy_venda", {}) or {}
        nome = limpar_urls_legenda_ig(copy.get("titulo") or (op or {}).get("nome_produto") or f"Oferta #{idx}")
        if len(nome) > 68:
            nome = nome[:65].rsplit(" ", 1)[0] + "..."
        preco_atual = float((op or {}).get("preco_atual", 0.0) or 0.0)
        loja_raw = str((op or {}).get("loja", "") or "").lower()
        if "amazon" in loja_raw:
            loja_tag = "🟠 Amazon BR"
        elif "mercado" in loja_raw:
            loja_tag = "🟡 Mercado Livre"
        else:
            loja_tag = "🔵 Magalu"
        selo = " • 📉 Mínima 180D" if (op or {}).get("menor_preco_historico") else ""
        ref = float(preco_ant or 0.0)
        if ref <= preco_atual:
            ref = float((op or {}).get("preco_medio_historico") or 0.0)
        eco_val = round(ref - preco_atual, 2) if (preco_atual > 0 and ref > preco_atual) else 0.0
        eco_pct = round((eco_val / ref) * 100.0, 2) if (ref > 0 and eco_val > 0) else 0.0
        eco_ok = (eco_pct >= 5.0) and (eco_val >= 15.0 or eco_pct >= 10.0)
        eco_txt = f" (economia de R$ {eco_val:.0f})" if eco_ok else ""
        linhas.append(f"{idx}. {nome} — R$ {preco_atual:.2f}{eco_txt} [{loja_tag}{selo}]")

    linhas.extend([
        "",
        "👉 Arraste para ver os detalhes de cada oferta.",
        "💾 Salve o post e mande para quem está montando ou atualizando o setup.",
        "🔗 Links oficiais no Link na Bio (@gamestore.afiliado)",
        "📢 Alertas em tempo real às 10h, 15h e 20h no Telegram: @promosgeektech",
        "",
        "#Radar180D #SetupGamer #HardwareBR #PromocaoGamer #OfertasTech #Gamestore",
    ])
    return "\n".join(linhas)


def subir_foto_oculta_fb_para_cdn(img_path, page_id, page_token, http_get=None, http_post=None):
    """Sobe um JPEG local como foto não publicada no Facebook e devolve a URL pública na CDN da Meta."""
    if not img_path or not os.path.exists(img_path) or not page_id or not page_token:
        return ""
    if http_post is None:
        if requests is None:
            return ""
        http_post = requests.post
    try:
        with open(img_path, "rb") as f_img:
            img_bytes = f_img.read()
        resp = http_post(
            f"{GRAPH_API_BASE}/{page_id}/photos",
            data={"published": "false", "access_token": page_token},
            files={"source": (os.path.basename(img_path), img_bytes, "image/jpeg")},
            timeout=25,
        )
        if getattr(resp, "status_code", 0) != 200:
            logging.warning(
                f"📸 [IG CDN] Falha no upload oculto de {os.path.basename(img_path)} "
                f"(status={getattr(resp, 'status_code', 0)}): {getattr(resp, 'text', '')[:240]}"
            )
            return ""
        photo_id = (resp.json() or {}).get("id")
        if not photo_id:
            return ""
        return obter_url_publica_foto_fb(photo_id, page_token, http_get=http_get)
    except Exception as exc:
        logging.warning(f"📸 [IG CDN] Exceção ao subir slide {img_path}: {exc}")
        return ""


def publicar_carrossel_ig(
    ig_user_id,
    page_token,
    image_urls,
    caption,
    timeout_segundos=45,
    intervalo=3.0,
    http_get=None,
    http_post=None,
):
    """Publica um Carrossel (2 a 10 imagens) no Feed do Instagram via Graph API."""
    urls_validas = [str(u).strip() for u in (image_urls or []) if str(u or "").strip()]
    if not ig_user_id or not page_token or len(urls_validas) < 2:
        return None
    if http_post is None:
        if requests is None:
            return None
        http_post = requests.post

    child_ids = []
    try:
        for idx, url_img in enumerate(urls_validas[:10], start=1):
            r_item = http_post(
                f"{GRAPH_API_BASE}/{ig_user_id}/media",
                data={
                    "image_url": url_img,
                    "is_carousel_item": "true",
                    "access_token": page_token,
                },
                timeout=20,
            )
            if getattr(r_item, "status_code", 0) != 200:
                logging.warning(
                    f"⚠️ [IG Carrossel] Falha no slide {idx} ({getattr(r_item, 'status_code', 0)}): "
                    f"{getattr(r_item, 'text', '')[:240]}"
                )
                return None
            cid = (r_item.json() or {}).get("id")
            if not cid:
                return None
            if not aguardar_container_ig(
                cid, page_token, timeout_segundos=timeout_segundos, intervalo=intervalo, http_get=http_get
            ):
                return None
            child_ids.append(str(cid))

        r_parent = http_post(
            f"{GRAPH_API_BASE}/{ig_user_id}/media",
            data={
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": limpar_urls_legenda_ig(caption),
                "access_token": page_token,
            },
            timeout=25,
        )
        if getattr(r_parent, "status_code", 0) != 200:
            logging.warning(
                f"⚠️ [IG Carrossel] Falha ao criar container pai ({getattr(r_parent, 'status_code', 0)}): "
                f"{getattr(r_parent, 'text', '')[:240]}"
            )
            return None
        parent_id = (r_parent.json() or {}).get("id")
        if not parent_id:
            return None
        if not aguardar_container_ig(
            parent_id, page_token, timeout_segundos=timeout_segundos, intervalo=intervalo, http_get=http_get
        ):
            return None
        return _publicar_container_ig(ig_user_id, page_token, parent_id, http_post)
    except Exception as exc:
        logging.warning(f"⚠️ [IG Carrossel] Exceção ao publicar carrossel: {exc}")
        return None


def publicar_carrossel_local_no_ig(
    page_id,
    page_token,
    slide_paths,
    caption,
    ig_user_id=None,
    http_get=None,
    http_post=None,
):
    """Helper isolado Zero-Infra: hospeda slides JPEGs na CDN Meta (foto oculta FB) e publica Carrossel no IG."""
    if not ig_habilitado() or not _env_bool("IG_CAROUSEL_ENABLED", True):
        return None
    ig_id = resolver_ig_user_id(page_token, ig_user_id=ig_user_id, http_get=http_get)
    if not ig_id:
        logging.warning("⚠️ [IG Carrossel] IG_USER_ID não configurado/encontrado. Pulando carrossel.")
        return None

    urls_cdn = []
    for path in list(slide_paths or [])[:10]:
        url = subir_foto_oculta_fb_para_cdn(path, page_id, page_token, http_get=http_get, http_post=http_post)
        if not url:
            logging.warning(f"⚠️ [IG Carrossel] Slide {path} não gerou URL na CDN Meta. Abortando carrossel.")
            return None
        urls_cdn.append(url)

    if len(urls_cdn) < 2:
        return None

    media_id = publicar_carrossel_ig(
        ig_id, page_token, urls_cdn, caption, http_get=http_get, http_post=http_post
    )
    if media_id:
        logging.info(f"🎠 [IG Carrossel] Publicado com sucesso no Instagram ({len(urls_cdn)} slides, media_id={media_id})!")
    return media_id
