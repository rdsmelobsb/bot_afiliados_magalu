import asyncio
import html
import json
import logging
import math
import os
import random
import re
import shutil
import subprocess
import textwrap
import time
import unicodedata
from io import BytesIO

import threejs_scenes

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
    PILLOW_OK = True
except ImportError:
    PILLOW_OK = False

try:
    import edge_tts
    EDGE_TTS_OK = True
except ImportError:
    EDGE_TTS_OK = False

OUTPUT_DIR = "media_output"
ASSETS_BACKGROUNDS_DIR = os.path.join("assets", "backgrounds")
ASSETS_OUTROS_DIR = os.path.join("assets", "outros")
WIDTH = 1080
HEIGHT = 1920
VOZ_PADRAO_REEL = "pt-BR-ThalitaMultilingualNeural"


def _env_bool_media(nome, default=True):
    val = os.getenv(nome)
    if val is None or str(val).strip() == "":
        return bool(default)
    return str(val).strip().lower() in ("1", "true", "sim", "yes", "on")


def _obter_caminho_fonte_ffmpeg():
    """Retorna o caminho TrueType existente para filtros drawtext do FFmpeg."""
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
    ):
        if os.path.exists(path):
            return path
    return None


def selecionar_broll_fundo(backgrounds_dir=None):
    """Seleciona aleatoriamente um B-Roll .mp4 válido em assets/backgrounds/, ou None se vazio/desabilitado."""
    if not _env_bool_media("REEL_BROLL_ENABLED", default=True):
        return None
    alvo_dir = backgrounds_dir or ASSETS_BACKGROUNDS_DIR
    if not os.path.isdir(alvo_dir):
        return None
    candidatos = [
        os.path.join(alvo_dir, nome)
        for nome in sorted(os.listdir(alvo_dir))
        if nome.lower().endswith(".mp4")
        and os.path.isfile(os.path.join(alvo_dir, nome))
        and os.path.getsize(os.path.join(alvo_dir, nome)) > 0
    ]
    if not candidatos:
        return None
    return random.choice(candidatos)


def selecionar_outro_gamestore(outros_dir=None):
    """Retorna assets/outros/outro_gamestore.mp4 (ou 1º .mp4 válido), ou None se vazio/desabilitado."""
    if not _env_bool_media("REEL_OUTRO_ENABLED", default=True):
        return None
    alvo_dir = outros_dir or ASSETS_OUTROS_DIR
    if not os.path.isdir(alvo_dir):
        return None
    arquivos = [
        nome
        for nome in sorted(os.listdir(alvo_dir))
        if nome.lower().endswith(".mp4")
        and os.path.isfile(os.path.join(alvo_dir, nome))
        and os.path.getsize(os.path.join(alvo_dir, nome)) > 0
    ]
    if not arquivos:
        return None
    preferido = next((n for n in arquivos if n.lower() == "outro_gamestore.mp4"), None)
    return os.path.join(alvo_dir, preferido or arquivos[0])


def _video_tem_audio(video_path):
    """Verifica via ffprobe se o vídeo possui ao menos uma faixa de áudio."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin or not video_path or not os.path.exists(video_path):
        return False
    try:
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v", "error",
                "-select_streams", "a:0",
                "-show_entries", "stream=codec_type",
                "-of", "csv=p=0",
                video_path,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.returncode == 0 and "audio" in (res.stdout or "").lower()
    except Exception:
        return False


def preparar_broll_fundo_mp4(broll_path, duracao_segundos, arquivo_saida):
    """
    Normaliza um B-Roll do Google Flow em loop contínuo cortado na duração exata:
    1080x1920, 30fps, yuv420p, com scrim equilibrado (black@0.28) para preservar cor e textura.
    """
    if not broll_path or not os.path.exists(broll_path):
        return None
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None

    os.makedirs(os.path.dirname(os.path.abspath(arquivo_saida)), exist_ok=True)
    dur_str = f"{max(1.0, float(duracao_segundos)):.2f}"
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,fps=30,"
        "drawbox=x=0:y=0:w=iw:h=ih:color=black@0.28:t=fill,"
        "format=yuv420p"
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-stream_loop", "-1",
        "-i", broll_path,
        "-t", dur_str,
        "-vf", vf,
        "-an",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-movflags", "+faststart",
        arquivo_saida,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if res.returncode == 0 and os.path.exists(arquivo_saida) and os.path.getsize(arquivo_saida) > 10000:
            logging.info(f"🎞️ B-Roll de fundo normalizado ({dur_str}s): {os.path.basename(broll_path)}")
            return arquivo_saida
        logging.warning(f"Falha ao normalizar B-Roll ({res.returncode}): {(res.stderr or '')[-300:]}")
    except Exception as exc:
        logging.warning(f"Exceção ao preparar B-Roll de fundo: {exc}")
    return None


def anexar_outro_gamestore(
    reel_path,
    outro_path=None,
    arquivo_saida=None,
    cta_texto="SIGA @PROMOSGEEKTECH • LINK NA BIO",
):
    """
    Concatena a vinheta Outro de ~2s da Gamestore ao final do Reel com normalização obrigatória
    (1080x1920, 30fps, yuv420p, AAC 44100Hz estéreo), injetando anullsrc se algum clipe não tiver áudio
    e adicionando o CTA discreto na Safe Zone acima dos últimos 540px.
    """
    if not reel_path or not os.path.exists(reel_path):
        return reel_path

    outro_alvo = outro_path if outro_path is not None else selecionar_outro_gamestore()
    if not outro_alvo or not os.path.exists(outro_alvo):
        return reel_path

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        logging.warning("ffmpeg indisponível para anexar Outro Gamestore. Mantendo Reel original.")
        return reel_path

    reel_tem_audio = _video_tem_audio(reel_path)
    outro_tem_audio = _video_tem_audio(outro_alvo)
    dur_reel = _obter_duracao_audio(reel_path) or 10.0
    dur_outro = _obter_duracao_audio(outro_alvo) or 2.0

    inputs = ["-i", reel_path, "-i", outro_alvo]
    next_idx = 2

    if reel_tem_audio:
        a0_expr = "[0:a]aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a0]"
    else:
        inputs.extend(["-f", "lavfi", "-t", f"{dur_reel:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"])
        a0_expr = f"[{next_idx}:a]atrim=duration={dur_reel:.2f},aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a0]"
        next_idx += 1

    if outro_tem_audio:
        a1_expr = "[1:a]aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a1]"
    else:
        inputs.extend(["-f", "lavfi", "-t", f"{dur_outro:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"])
        a1_expr = f"[{next_idx}:a]atrim=duration={dur_outro:.2f},aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a1]"
        next_idx += 1

    drawtext_cta = ""
    cta_limpo = re.sub(r"[:'\";\\]", " ", str(cta_texto or "")).strip()
    if cta_limpo:
        font_path = _obter_caminho_fonte_ffmpeg()
        font_opt = ""
        if font_path:
            font_esc = font_path.replace("\\", "/").replace(":", "\\:")
            font_opt = f"fontfile='{font_esc}':"
        # Posicionado em y=1290 (mantém os últimos ~540px / 28% da base livres — Safe Zone Reels)
        drawtext_cta = (
            f",drawtext={font_opt}text='{cta_limpo}':"
            "fontcolor=#F5F7FA:fontsize=30:x=(w-text_w)/2:y=1290:"
            "box=1:boxcolor=0x0A0B0E@0.72:boxborderw=18"
        )

    filter_complex = ";".join([
        "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=#0A0B0E,fps=30,setsar=1,format=yuv420p[v0]",
        f"[1:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        f"crop=1080:1920,fps=30,setsar=1{drawtext_cta},format=yuv420p[v1]",
        a0_expr,
        a1_expr,
        "[v0][a0][v1][a1]concat=n=2:v=1:a=1[vout][aout]",
    ])

    destino = arquivo_saida or reel_path
    destino_tmp = f"{destino}.outro_tmp.mp4"
    cmd = [
        ffmpeg_bin,
        "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level:v", "4.0",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-g", "60",
        "-sc_threshold", "0",
        "-flags", "+cgop",
        "-preset", "veryfast",
        "-crf", "24",
        "-maxrate", "5M",
        "-bufsize", "10M",
        "-c:a", "aac",
        "-profile:a", "aac_low",
        "-ar", "48000",
        "-ac", "2",
        "-b:a", "160k",
        "-use_editlist", "0",
        "-movflags", "+faststart",
        "-shortest",
        destino_tmp,
    ]

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode == 0 and os.path.exists(destino_tmp) and os.path.getsize(destino_tmp) > 10000:
            os.replace(destino_tmp, destino)
            tamanho_kb = os.path.getsize(destino) // 1024
            logging.info(f"⚡ Vinheta Outro Gamestore anexada ao Reel ({tamanho_kb} KB): {destino}")
            return destino
        logging.warning(f"FFmpeg concat Outro falhou ({res.returncode}): {(res.stderr or '')[-400:]}")
    except Exception as exc:
        logging.warning(f"Exceção ao anexar Outro Gamestore: {exc}")
    finally:
        if os.path.exists(destino_tmp):
            try:
                os.remove(destino_tmp)
            except Exception:
                pass

    return reel_path


def _carregar_fonte(tamanho, bold=True):
    """Carrega fonte TrueType disponível no Linux (GitHub Actions) ou Windows."""
    candidatos = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
        ]
    )
    for path in candidatos:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, tamanho)
            except Exception:
                continue
    return ImageFont.load_default()


def _desenhar_gradiente_vertical(largura, altura, cor_topo, cor_base):
    """Cria um fundo vertical suave com gradiente escuro moderno."""
    img = Image.new("RGB", (largura, altura), cor_topo)
    draw = ImageDraw.Draw(img)
    r1, g1, b1 = cor_topo
    r2, g2, b2 = cor_base
    for y in range(altura):
        ratio = y / max(altura - 1, 1)
        r = int(r1 + (r2 - r1) * ratio)
        g = int(g1 + (g2 - g1) * ratio)
        b = int(b1 + (b2 - b1) * ratio)
        draw.line([(0, y), (largura, y)], fill=(r, g, b))
    return img


def _centralizar_texto(draw, y, texto, fonte, cor, largura=WIDTH):
    bbox = draw.textbbox((0, 0), texto, font=fonte)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = (largura - tw) // 2
    draw.text((x, y), texto, font=fonte, fill=cor)
    return x, y, tw, th


def economia_eh_relevante(preco_atual, ref_preco, min_pct=5.0, min_reais=15.0):
    """
    Valida se a economia entre `ref_preco` e `preco_atual` é relevante o suficiente para
    ser anunciada como oferta (barra casos como R$ 45 em produto de R$ 6.266 = 0,73%).
    Retorna `(eh_relevante, economia_reais, economia_pct)`.
    """
    try:
        atual = float(preco_atual or 0.0)
        ref = float(ref_preco or 0.0)
    except (TypeError, ValueError):
        return False, 0.0, 0.0
    if atual <= 0.0 or ref <= atual:
        return False, 0.0, 0.0
    eco = round(ref - atual, 2)
    pct = round((eco / ref) * 100.0, 2)
    eh_relevante = (pct >= float(min_pct)) and (eco >= float(min_reais) or pct >= 10.0)
    return eh_relevante, eco, pct


def _ajustar_fonte_para_largura(draw, texto, tam_max, max_width, bold=True, tam_min=14):
    """Reduz gradualmente o tamanho da fonte até caber estritamente em `max_width` pixels."""
    alvo_w = max(20, int(max_width))
    t_max = max(int(tam_min), int(tam_max))
    t_min = max(8, int(tam_min))
    tamanhos = list(range(t_max, t_min - 1, -2))
    if tamanhos[-1] != t_min:
        tamanhos.append(t_min)

    fonte_sel = _carregar_fonte(t_min, bold=bold)
    tw_sel, th_sel = 0, 0
    for tam in tamanhos:
        cand = _carregar_fonte(tam, bold=bold)
        bb = draw.textbbox((0, 0), texto, font=cand)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        fonte_sel, tw_sel, th_sel = cand, tw, th
        if tw <= alvo_w:
            return fonte_sel, tw_sel, th_sel
    return fonte_sel, tw_sel, th_sel


def _desenhar_texto_centralizado_fit(
    draw,
    box_x,
    box_y,
    box_w,
    box_h,
    texto,
    tam_max,
    cor,
    bold=True,
    pad_x=32,
    tam_min=14,
):
    """Desenha texto centralizado horizontal e verticalmente dentro de uma caixa com auto-fit garantido."""
    max_w = max(30, int(box_w) - int(pad_x) * 2)
    fonte, _, _ = _ajustar_fonte_para_largura(
        draw, texto, tam_max=tam_max, max_width=max_w, bold=bold, tam_min=tam_min
    )
    bb = draw.textbbox((0, 0), texto, font=fonte)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    tx = int(box_x) + (int(box_w) - tw) // 2 - bb[0]
    ty = int(box_y) + (int(box_h) - th) // 2 - bb[1]
    draw.text((tx, ty), texto, font=fonte, fill=cor)
    return tx, ty, tw, th, fonte


def _quebrar_texto_por_px(draw, texto, fonte, max_width, max_linhas=2):
    """Quebra texto palavra a palavra medindo largura real em pixels via textbbox (com reticências se exceder)."""
    alvo_w = max(40, int(max_width))
    limpo = re.sub(r"\s+", " ", str(texto or "")).strip()
    if not limpo:
        return []

    def _medir(s):
        bb = draw.textbbox((0, 0), s, font=fonte)
        return bb[2] - bb[0]

    def _truncar_elipse(s):
        if _medir(s) <= alvo_w:
            return s
        base = s.rstrip(" .,-–—")
        while base and _medir(base + "…") > alvo_w:
            base = base[:-1].rstrip()
        return (base + "…") if base else "…"

    palavras = limpo.split()
    linhas = []
    atual = ""
    i = 0
    while i < len(palavras):
        pal = palavras[i]
        candidato = f"{atual} {pal}".strip() if atual else pal
        if _medir(candidato) <= alvo_w:
            atual = candidato
            i += 1
        elif not atual:
            linhas.append(_truncar_elipse(pal))
            i += 1
            if len(linhas) >= max_linhas:
                return linhas
        else:
            if len(linhas) + 1 >= max_linhas:
                restante = " ".join([atual] + palavras[i:])
                linhas.append(_truncar_elipse(restante))
                return linhas
            linhas.append(atual)
            atual = ""
    if atual and len(linhas) < max_linhas:
        linhas.append(_truncar_elipse(atual))
    return linhas[:max_linhas]


def escolher_variante_visual_rodada(agora=None, indice=0):
    """
    Alterna determinística e equilibradamente entre 'light' (Off-White Studio) e 'dark' (Vibrant Store)
    para evitar sequência monocromática no Grid do Instagram.
    Regra: 10h BRT -> 'light' (respiro claro no topo do dia); 15h/20h -> 'dark' (vibrante por loja),
    pois às 15h entra foto editorial e às 20h entra o Carrossel Light 4:5.
    """
    if not _env_bool_media("REEL_LIGHT_ALTERNATION", default=True):
        return "dark"
    from datetime import datetime, timedelta, timezone
    tz_brt = timezone(timedelta(hours=-3))
    dt = agora if isinstance(agora, datetime) else datetime.now(tz_brt)
    if dt.tzinfo is not None:
        dt = dt.astimezone(tz_brt)
    hora = dt.hour
    if 8 <= hora <= 12:
        return "light" if (int(indice) % 2 == 0) else "dark"
    if 13 <= hora <= 17:
        return "dark" if (int(indice) % 2 == 0) else "light"
    return "dark" if (int(indice) % 2 == 0) else "light"


def _resolver_tema_loja(oportunidade, variante=None):
    """Resolve paleta multi-superfície (Vibrant Dark por loja, Emerald 180D ou Light Editorial) para Cards e Reels."""
    url_af = str((oportunidade or {}).get("url_afiliado", "") or "").lower()
    sku = str((oportunidade or {}).get("sku_selecionado") or (oportunidade or {}).get("sku") or "").upper()
    loja_raw = str((oportunidade or {}).get("loja", "") or "").strip()
    loja_l = loja_raw.lower()
    is_min_hist = bool((oportunidade or {}).get("menor_preco_historico"))
    is_light = str(variante or "").strip().lower() == "light"

    if "amazon" in loja_l or "amazon.com" in url_af or sku.startswith("AMZ_"):
        base = {
            "loja": "Amazon Brasil",
            "label": "AMAZON BRASIL",
            "accent_hex": "#FF9900",
            "accent_rgb": (255, 153, 0),
            "price_light_hex": "#B45309",
            "price_light_rgb": (180, 83, 9),
            "store_bg_hex": "#FF9900",
            "store_bg_rgb": (255, 153, 0),
            "store_fg_hex": "#0A0B0E",
            "store_fg_rgb": (10, 11, 14),
            "bg_top_hex": "#1E1612",
            "bg_bot_hex": "#382212",
            "bg_top_rgb": (30, 22, 18),
            "bg_bot_rgb": (56, 34, 18),
            "glow_rgb": (255, 153, 0),
            "scrim_rgba_mid": "rgba(30, 22, 18, 0.42)",
            "scrim_rgba_edge": "rgba(18, 13, 10, 0.72)",
            "surface_dark_hex": "#241B16",
            "surface_dark_rgb": (36, 27, 22),
            "savings_bg_dark": (54, 34, 16),
        }
    elif "mercado" in loja_l or "mercadolivre" in url_af or sku.startswith("ML_"):
        base = {
            "loja": "Mercado Livre",
            "label": "MERCADO LIVRE",
            "accent_hex": "#FFE600",
            "accent_rgb": (255, 230, 0),
            "price_light_hex": "#0F296B",
            "price_light_rgb": (15, 41, 107),
            "store_bg_hex": "#FFE600",
            "store_bg_rgb": (255, 230, 0),
            "store_fg_hex": "#0A0B0E",
            "store_fg_rgb": (10, 11, 14),
            "bg_top_hex": "#0E1A38",
            "bg_bot_hex": "#182D5C",
            "bg_top_rgb": (14, 26, 56),
            "bg_bot_rgb": (24, 45, 92),
            "glow_rgb": (255, 230, 0),
            "scrim_rgba_mid": "rgba(14, 26, 56, 0.44)",
            "scrim_rgba_edge": "rgba(9, 17, 38, 0.74)",
            "surface_dark_hex": "#152347",
            "surface_dark_rgb": (21, 35, 71),
            "savings_bg_dark": (36, 44, 24),
        }
    else:
        base = {
            "loja": "Magalu",
            "label": "MAGALU OFICIAL",
            "accent_hex": "#38BDF8",
            "accent_rgb": (56, 189, 248),
            "price_light_hex": "#0052CC",
            "price_light_rgb": (0, 82, 204),
            "store_bg_hex": "#0086FF",
            "store_bg_rgb": (0, 134, 255),
            "store_fg_hex": "#FFFFFF",
            "store_fg_rgb": (255, 255, 255),
            "bg_top_hex": "#07214C",
            "bg_bot_hex": "#0B3A82",
            "bg_top_rgb": (7, 33, 76),
            "bg_bot_rgb": (11, 58, 130),
            "glow_rgb": (56, 189, 248),
            "scrim_rgba_mid": "rgba(7, 33, 76, 0.42)",
            "scrim_rgba_edge": "rgba(5, 20, 48, 0.72)",
            "surface_dark_hex": "#0D2B5E",
            "surface_dark_rgb": (13, 43, 94),
            "savings_bg_dark": (14, 48, 86),
        }

    if is_min_hist and not is_light:
        base.update({
            "accent_hex": "#D9FF00",
            "accent_rgb": (217, 255, 0),
            "bg_top_hex": "#071F18",
            "bg_bot_hex": "#0F3D30",
            "bg_top_rgb": (7, 31, 24),
            "bg_bot_rgb": (15, 61, 48),
            "glow_rgb": (16, 185, 129),
            "scrim_rgba_mid": "rgba(7, 31, 24, 0.42)",
            "scrim_rgba_edge": "rgba(5, 20, 16, 0.72)",
            "surface_dark_hex": "#0E2D24",
            "surface_dark_rgb": (14, 45, 36),
            "savings_bg_dark": (16, 56, 40),
        })

    base["is_light"] = is_light
    if is_light:
        base.update({
            "bg_top_hex": "#F4F6FA",
            "bg_bot_hex": "#E6ECF5",
            "bg_top_rgb": (244, 246, 250),
            "bg_bot_rgb": (230, 236, 245),
            "surface_hex": "#FFFFFF",
            "surface_rgb": (255, 255, 255),
            "text_hex": "#0B0E14",
            "text_rgb": (11, 14, 20),
            "muted_hex": "#475569",
            "muted_rgb": (71, 85, 105),
            "border_hex": "#CBD5E1",
            "border_rgb": (203, 213, 225),
            "grid_rgb": (222, 229, 240),
            "price_hex": "#047857" if is_min_hist else base["price_light_hex"],
            "price_rgb": (4, 120, 87) if is_min_hist else base["price_light_rgb"],
            "cta_bg_hex": "#0B0E14",
            "cta_bg_rgb": (11, 14, 20),
            "cta_fg_hex": "#FFFFFF",
            "cta_fg_rgb": (255, 255, 255),
            "savings_bg_rgb": (220, 252, 231) if is_min_hist else (239, 246, 255),
            "savings_fg_rgb": (4, 120, 87) if is_min_hist else base["price_light_rgb"],
        })
    else:
        base.update({
            "surface_hex": base["surface_dark_hex"],
            "surface_rgb": base["surface_dark_rgb"],
            "text_hex": "#F5F7FA",
            "text_rgb": (245, 247, 250),
            "muted_hex": "#B6C2D4",
            "muted_rgb": (182, 194, 212),
            "border_hex": "rgba(255, 255, 255, 0.16)",
            "border_rgb": (62, 74, 96),
            "grid_rgb": (
                min(255, base["bg_top_rgb"][0] + 14),
                min(255, base["bg_top_rgb"][1] + 16),
                min(255, base["bg_top_rgb"][2] + 22),
            ),
            "price_hex": base["accent_hex"],
            "price_rgb": base["accent_rgb"],
            "cta_bg_hex": "#FFFFFF",
            "cta_bg_rgb": (255, 255, 255),
            "cta_fg_hex": "#0A0B0E",
            "cta_fg_rgb": (10, 11, 14),
            "savings_bg_rgb": base["savings_bg_dark"],
            "savings_fg_rgb": base["accent_rgb"],
        })
    return base


def gerar_card_vertical_9x16(
    oportunidade,
    img_bytes=None,
    preco_antigo=None,
    modo="reel",
    arquivo_saida=None,
    variante=None,
):
    """
    Gera um criativo vertical 9:16 (1080x1920) com estética Impeccable Multi-Superfície:
      - Zona segura calibrada para UI do Facebook/Instagram Stories & Reels
      - Suporta variante 'dark' (gradiente cromático por loja + glow) e 'light' (Off-White Studio #F4F6FA)
      - Cabeçalho GAMESTORE // RADAR + tag MENOR PREÇO 180D / OFERTA VERIFICADA
      - Palco branco de estúdio com foto do produto + carimbo -XX% OFF e selo da loja integrados
      - Painel de preço com De/Por + tag ECONOMIZE R$ ...
      - Barra de CTA de alto contraste sem estouro de texto
    """
    if not PILLOW_OK:
        logging.warning("Pillow não disponível para gerar card vertical.")
        return None

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, f"card_{modo}.jpg")

    copy = oportunidade.get("copy_venda", {})
    titulo = (copy.get("titulo") or oportunidade.get("nome_produto") or "Super Oferta!").strip()
    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    desconto = float(oportunidade.get("percentual_desconto", 0.0) or 0.0)
    tema_loja = _resolver_tema_loja(oportunidade, variante=variante)
    is_light = tema_loja["is_light"]
    is_min_hist = bool(oportunidade.get("menor_preco_historico"))

    cor_grid = tema_loja["grid_rgb"]
    cor_surface = tema_loja["surface_rgb"]
    cor_border = tema_loja["border_rgb"]
    cor_text = tema_loja["text_rgb"]
    cor_muted = tema_loja["muted_rgb"]
    cor_accent = tema_loja["accent_rgb"]
    cor_price = tema_loja["price_rgb"]
    cor_danger = (239, 68, 68) if is_light else (255, 59, 48)
    cor_store_bg = tema_loja["store_bg_rgb"]
    cor_store_fg = tema_loja["store_fg_rgb"]

    # 1. Fundo em gradiente cromático da loja (ou Off-White Light Studio) + halo radial + micro-grade
    canvas = _desenhar_gradiente_vertical(WIDTH, HEIGHT, tema_loja["bg_top_rgb"], tema_loja["bg_bot_rgb"])
    if not is_light:
        glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        dg = ImageDraw.Draw(glow)
        gr, gg, gb = tema_loja["glow_rgb"]
        for rad, alp in ((540, 26), (360, 34), (200, 42)):
            dg.ellipse([WIDTH // 2 - rad, 240 - rad // 2, WIDTH // 2 + rad, 240 + rad + 180], fill=(gr, gg, gb, alp))
        canvas = Image.alpha_composite(canvas.convert("RGBA"), glow).convert("RGB")

    draw = ImageDraw.Draw(canvas)
    for gx in range(0, WIDTH, 54):
        draw.line([(gx, 0), (gx, HEIGHT)], fill=cor_grid, width=1)
    for gy in range(0, HEIGHT, 54):
        draw.line([(0, gy), (WIDTH, gy)], fill=cor_grid, width=1)
    draw.rectangle([0, 0, WIDTH, 14], fill=cor_store_bg if is_light else cor_accent)

    pad_x = 76
    inner_w = WIDTH - (pad_x * 2)  # 928px

    # 2. Masthead editorial abaixo da zona segura do Reels/Stories e do crop 3:4 do Grid IG (y=264)
    y_head = 264
    f_brand = _carregar_fonte(34, bold=True)
    f_tag = _carregar_fonte(24, bold=True)
    draw.rounded_rectangle([pad_x, y_head + 10, pad_x + 14, y_head + 24], radius=3, fill=cor_price if is_light else cor_accent)
    draw.text((pad_x + 28, y_head), "GAMESTORE // RADAR", font=f_brand, fill=cor_text)

    tag_txt = "MENOR PREÇO 180D" if is_min_hist else "OFERTA VERIFICADA"
    tb = draw.textbbox((0, 0), tag_txt, font=f_tag)
    tw_tag = (tb[2] - tb[0]) + 36
    th_tag = 48
    tx_tag = WIDTH - pad_x - tw_tag
    draw.rounded_rectangle(
        [tx_tag, y_head - 4, WIDTH - pad_x, y_head - 4 + th_tag],
        radius=8, fill=cor_surface, outline=cor_price if is_light else cor_border, width=2,
    )
    draw.text((tx_tag + 18, y_head + 6), tag_txt, font=f_tag, fill=cor_price if is_light else cor_accent)
    draw.line([(pad_x, y_head + 60), (WIDTH - pad_x, y_head + 60)], fill=cor_border, width=2)

    # 3. Palco branco de estúdio para foto do produto + selos integrados (calibrado para crop 3:4)
    box_x = pad_x
    box_y = y_head + 82  # 346px
    box_w = inner_w      # 928px
    box_h = 610

    sombra_cor = (203, 213, 225) if is_light else (4, 5, 8)
    draw.rounded_rectangle([box_x + 8, box_y + 12, box_x + box_w + 8, box_y + box_h + 12], radius=28, fill=sombra_cor)
    draw.rounded_rectangle(
        [box_x, box_y, box_x + box_w, box_y + box_h],
        radius=28,
        fill=(255, 255, 255),
        outline=cor_border if is_light else None,
        width=2 if is_light else 0,
    )

    if img_bytes:
        try:
            prod = Image.open(BytesIO(img_bytes))
            if prod.mode in ("RGBA", "LA", "P"):
                fundo = Image.new("RGB", prod.size, (255, 255, 255))
                if prod.mode == "P":
                    prod = prod.convert("RGBA")
                fundo.paste(prod, mask=prod.split()[-1] if prod.mode == "RGBA" else None)
                prod = fundo
            else:
                prod = prod.convert("RGB")
            prod = ImageOps.contain(prod, (box_w - 110, box_h - 110), Image.Resampling.LANCZOS)
            px = box_x + (box_w - prod.width) // 2
            py = box_y + (box_h - prod.height) // 2
            canvas.paste(prod, (px, py))
        except Exception as e:
            logging.warning(f"Falha ao colar foto do produto no card 9:16: {e}")

    # Selo da loja integrado (canto inferior esquerdo do palco)
    f_store = _carregar_fonte(28, bold=True)
    texto_loja = tema_loja["label"]
    sb = draw.textbbox((0, 0), texto_loja, font=f_store)
    sw = (sb[2] - sb[0]) + 42
    sh = 54
    sx = box_x + 26
    sy = box_y + box_h - sh - 26
    draw.rounded_rectangle([sx, sy, sx + sw, sy + sh], radius=10, fill=cor_store_bg)
    draw.text((sx + 21, sy + 11), texto_loja, font=f_store, fill=cor_store_fg)

    # Carimbo de desconto integrado (canto superior direito do palco)
    if desconto >= 5:
        f_disc = _carregar_fonte(46, bold=True)
        texto_disc = f"-{desconto:.0f}% OFF"
        db = draw.textbbox((0, 0), texto_disc, font=f_disc)
        dw = (db[2] - db[0]) + 46
        dh = 74
        dx = box_x + box_w - dw - 26
        dy = box_y + 26
        draw.rounded_rectangle([dx, dy, dx + dw, dy + dh], radius=14, fill=cor_danger)
        draw.text((dx + 23, dy + 11), texto_disc, font=f_disc, fill=(255, 255, 255))

    # 4. Título do Produto (alinhado à esquerda, até 2 linhas limpas com quebra por pixels)
    f_title = _carregar_fonte(44, bold=True)
    linhas_titulo = _quebrar_texto_por_px(draw, titulo, f_title, inner_w, max_linhas=2)
    y_curr = box_y + box_h + 36
    for linha in linhas_titulo:
        draw.text((pad_x, y_curr), linha, font=f_title, fill=cor_text)
        tb_l = draw.textbbox((0, 0), linha, font=f_title)
        y_curr += (tb_l[3] - tb_l[1]) + 14

    # 5. Painel de Preço (#13161D) + Economia Real em Reais (somente quando >= 5%)
    panel_y = y_curr + 22
    panel_h = 228
    draw.rounded_rectangle(
        [pad_x, panel_y, WIDTH - pad_x, panel_y + panel_h],
        radius=24, fill=cor_surface, outline=cor_border, width=2,
    )

    inner_px = pad_x + 34
    eco_9x16_ok, economia_f, _ = economia_eh_relevante(preco_atual, preco_antigo)
    if eco_9x16_ok:
        preco_antigo_f = float(preco_antigo)
        f_old = _carregar_fonte(36, bold=True)
        txt_old = f"DE R$ {preco_antigo_f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        ob = draw.textbbox((0, 0), txt_old, font=f_old)
        ow, oh = ob[2] - ob[0], ob[3] - ob[1]
        oy = panel_y + 28
        draw.text((inner_px, oy), txt_old, font=f_old, fill=cor_muted)
        draw.line([(inner_px - 6, oy + oh // 2 + 4), (inner_px + ow + 6, oy + oh // 2 + 4)], fill=cor_danger, width=5)

        # Pill ECONOMIZE R$ ... alinhada à direita dentro do painel (com proteção anti-colisão)
        txt_sav = f"ECONOMIZE R$ {economia_f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        max_sav_txt_w = max(120, (WIDTH - pad_x - 34) - (inner_px + ow + 24) - 32)
        f_sav, sav_tw, _ = _ajustar_fonte_para_largura(draw, txt_sav, tam_max=24, max_width=max_sav_txt_w, bold=True, tam_min=16)
        ew = sav_tw + 32
        eh = 44
        ex = WIDTH - pad_x - 34 - ew
        ey = panel_y + 24
        draw.rounded_rectangle(
            [ex, ey, ex + ew, ey + eh],
            radius=8,
            fill=tema_loja["savings_bg_rgb"],
            outline=tema_loja["savings_fg_rgb"],
            width=2,
        )
        _desenhar_texto_centralizado_fit(
            draw, ex, ey, ew, eh, txt_sav, tam_max=24, cor=tema_loja["savings_fg_rgb"], bold=True, pad_x=14, tam_min=16
        )

    txt_price = f"R$ {preco_atual:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    f_price, _, _ = _ajustar_fonte_para_largura(draw, txt_price, tam_max=102, max_width=inner_w - 68, bold=True, tam_min=62)
    draw.text((inner_px, panel_y + 88), txt_price, font=f_price, fill=cor_price)

    # 6. Botão CTA de alto contraste (escuro no tema Light, branco no tema Dark) com auto-fit garantido
    cta_txt = "LINK NA BIO OU 1º COMENTÁRIO" if modo == "reel" else "TELEGRAM: @PROMOSGEEKTECH"
    cta_y = panel_y + panel_h + 30
    cta_h = 98
    draw.rounded_rectangle([pad_x, cta_y, WIDTH - pad_x, cta_y + cta_h], radius=20, fill=tema_loja["cta_bg_rgb"])
    _desenhar_texto_centralizado_fit(
        draw,
        pad_x,
        cta_y,
        inner_w,
        cta_h,
        cta_txt,
        tam_max=33 if modo == "reel" else 38,
        cor=tema_loja["cta_fg_rgb"],
        bold=True,
        pad_x=32,
        tam_min=18,
    )

    # Rodapé editorial
    f_foot = _carregar_fonte(24, bold=True)
    y_foot = cta_y + cta_h + 24
    draw.text((pad_x, y_foot), "@PROMOSGEEKTECH", font=f_foot, fill=cor_muted)
    fb_r = draw.textbbox((0, 0), "ESTOQUE LIMITADO", font=f_foot)
    draw.text((WIDTH - pad_x - (fb_r[2] - fb_r[0]), y_foot), "ESTOQUE LIMITADO", font=f_foot, fill=cor_muted)

    canvas.save(arquivo_saida, format="JPEG", quality=93)
    logging.info(f"🎨 Card vertical 9:16 (Impeccable) gerado: {arquivo_saida}")
    return arquivo_saida


def _formatar_preco_falado(valor):
    """Formata um float para leitura natural em português (ex: 199.90 -> '199 reais e 90 centavos')."""
    reais = int(valor)
    centavos = int(round((valor - reais) * 100))
    if centavos == 0:
        return f"{reais} reais"
    return f"{reais} reais e {centavos} centavos"


def montar_roteiro_locucao_oferta(oportunidade, preco_antigo=None):
    """Monta roteiro curto (~10-13s) para Reel com gancho de 2s, veracidade 180d e CTA universal (FB+IG+TG)."""
    copy = oportunidade.get("copy_venda", {}) or {}
    nome_raw = (oportunidade.get("nome_produto") or copy.get("titulo") or "esse produto").strip()
    nome_limpo = re.sub(r"[^\w\sÀ-ÿ\-\+\.]", " ", nome_raw)
    nome_limpo = re.sub(r"\s+", " ", nome_limpo).strip()
    if len(nome_limpo) > 42:
        cortado = nome_limpo[:42].rsplit(" ", 1)[0].strip()
        nome_limpo = cortado or nome_limpo[:42].strip()

    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    desconto = float(oportunidade.get("percentual_desconto", 0.0) or 0.0)
    media_hist = float(oportunidade.get("preco_medio_historico", 0.0) or 0.0)
    ref_preco = (
        float(preco_antigo)
        if (preco_antigo and float(preco_antigo) > preco_atual)
        else (media_hist if media_hist > preco_atual else 0.0)
    )
    eco_voz_ok, eco_voz_val, _ = economia_eh_relevante(preco_atual, ref_preco)
    economia_reais = int(round(eco_voz_val)) if eco_voz_ok else 0

    is_min_hist = bool(oportunidade.get("menor_preco_historico"))
    if is_min_hist:
        abertura = "Menor preço em 180 dias!"
    elif eco_voz_ok and economia_reais >= 20:
        abertura = f"Economize {economia_reais} reais agora!"
    elif desconto >= 15:
        abertura = f"Queda de {int(round(desconto))} por cento!"
    else:
        abertura = "Achado verificado no radar!"

    partes = [abertura, f"{nome_limpo} por {_formatar_preco_falado(preco_atual)}!"]
    if is_min_hist and eco_voz_ok and economia_reais >= 20:
        partes.append(f"Economia de {economia_reais} reais!")

    partes.append("Link na bio ou no primeiro comentário. Alertas no Telegram promosgeektech.")
    return " ".join(partes)


def gerar_locucao_ptbr(
    oportunidade,
    preco_antigo=None,
    arquivo_saida=None,
    voice=VOZ_PADRAO_REEL,
    rate="+10%",
):
    """
    Gera locução neural em PT-BR (gratuita via edge-tts, voz ThalitaMultilingualNeural)
    para narrar o achado no Reel com pronúncia natural de termos gamer/tech.
    """
    if not EDGE_TTS_OK:
        logging.warning("Biblioteca 'edge-tts' não instalada. Reel será gerado sem locução.")
        return None

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, "reel_voz.mp3")

    texto_fala = montar_roteiro_locucao_oferta(oportunidade, preco_antigo=preco_antigo)

    try:
        async def _run():
            comm = edge_tts.Communicate(texto_fala, voice=voice, rate=rate)
            await comm.save(arquivo_saida)

        asyncio.run(_run())
        if os.path.exists(arquivo_saida) and os.path.getsize(arquivo_saida) > 1000:
            logging.info(f"🎙️ Locução PT-BR ({voice}) gerada: {arquivo_saida}")
            return arquivo_saida
    except Exception as e:
        logging.warning(f"Falha ao gerar locução edge-tts (seguindo sem voz): {e}")

    return None


def _obter_duracao_audio(audio_path):
    """Obtém a duração exata do áudio em segundos via ffprobe para nunca cortar a locução."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin or not audio_path or not os.path.exists(audio_path):
        return None
    try:
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                audio_path,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            return float(res.stdout.strip())
    except Exception:
        pass
    return None


def gerar_video_reel_mp4(
    imagem_card_path,
    arquivo_saida=None,
    duracao_segundos=9,
    audio_path=None,
    usar_broll=True,
    aplicar_outro=True,
):
    """
    Converte o card vertical 1080x1920 em um vídeo MP4 pronto para Reels/Shorts/TikTok
    usando ffmpeg (suporte a B-Roll em loop + zoom suave + fade-in + locução da Thalita + Outro 2s).
    Ajusta automaticamente a duração do vídeo para o tempo exato da locução + 0,8s.
    """
    if not imagem_card_path or not os.path.exists(imagem_card_path):
        return None

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        logging.warning("ffmpeg não encontrado no ambiente. Pulando geração do vídeo MP4.")
        return None

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, "reel_oferta.mp4")

    tem_audio_real = bool(audio_path and os.path.exists(audio_path))
    if tem_audio_real:
        dur_audio = _obter_duracao_audio(audio_path)
        if dur_audio:
            duracao_segundos = max(8, min(26, int(math.ceil(dur_audio + 0.8))))

    fps = 30
    total_frames = duracao_segundos * fps
    broll_path = selecionar_broll_fundo() if usar_broll else None
    is_png_alpha = str(imagem_card_path).lower().endswith(".png")

    if tem_audio_real:
        audio_inputs = ["-i", audio_path]
        audio_idx = 2 if (broll_path and is_png_alpha) else 1
    else:
        audio_inputs = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        audio_idx = 2 if (broll_path and is_png_alpha) else 1

    ig_encode_flags = [
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level:v", "4.0",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-g", str(fps * 2),
        "-sc_threshold", "0",
        "-flags", "+cgop",
        "-preset", "veryfast",
        "-crf", "24",
        "-maxrate", "5M",
        "-bufsize", "10M",
        "-c:a", "aac",
        "-profile:a", "aac_low",
        "-ar", "48000",
        "-ac", "2",
        "-b:a", "160k",
        "-use_editlist", "0",
        "-movflags", "+faststart",
        "-shortest",
    ]

    if broll_path and is_png_alpha:
        filter_complex = (
            f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,fps={fps},"
            f"drawbox=x=0:y=0:w=iw:h=ih:color=black@0.28:t=fill[bg];"
            f"[1:v]scale=1080:1920[fg];"
            f"[bg][fg]overlay=0:0:shortest=1,format=yuv420p[v]"
        )
        cmd = [
            ffmpeg_bin,
            "-y",
            "-stream_loop", "-1",
            "-i", broll_path,
            "-loop", "1",
            "-i", imagem_card_path,
            *audio_inputs,
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", f"{audio_idx}:a",
            "-t", str(duracao_segundos),
            *ig_encode_flags,
            arquivo_saida,
        ]
    else:
        # Zoom suave de 1.00x até ~1.08x centralizado sem fade-in preto (frame 0 já nasce 100% visível!)
        vf = (
            f"scale=1080:1920,"
            f"zoompan=z='min(zoom+0.00028,1.08)':d={total_frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},"
            f"format=yuv420p"
        )
        cmd = [
            ffmpeg_bin,
            "-y",
            "-loop", "1",
            "-i", imagem_card_path,
            *audio_inputs,
            "-vf", vf,
            "-t", str(duracao_segundos),
            *ig_encode_flags,
            arquivo_saida,
        ]

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if res.returncode == 0 and os.path.exists(arquivo_saida):
            tamanho_kb = os.path.getsize(arquivo_saida) // 1024
            modo_som = "com locução PT-BR" if tem_audio_real else "sem locução"
            logging.info(f"🎬 Vídeo Reel MP4 gerado ({duracao_segundos}s, {tamanho_kb} KB, {modo_som}): {arquivo_saida}")
            if aplicar_outro:
                return anexar_outro_gamestore(arquivo_saida)
            return arquivo_saida
        logging.error(f"ffmpeg falhou ao gerar Reel: {res.stderr[-400:]}")
    except Exception as e:
        logging.error(f"Exceção ao executar ffmpeg: {e}")

    return None


def gerar_video_reel_hyperframes(
    oportunidade,
    img_bytes=None,
    preco_antigo=None,
    audio_path=None,
    arquivo_saida=None,
    variante=None,
    usar_threejs=None,
):
    """
    Gera um Reel MP4 1080x1920 com motion graphics GSAP determinísticos via HeyGen HyperFrames
    (100% gratuito/open-source) sincronizado com a locução PT-BR da Thalita.
    Suporta variante 'dark' (gradiente cromático da loja + B-Roll tintado) e 'light' (Off-White Studio #F4F6FA).
    Invariante de capa: frame 0 (t=0.0s) já renderiza produto, selos, título e preço visíveis (zero tela preta).
    """
    hf_bin = shutil.which("hyperframes") or shutil.which("hyperframes.cmd")
    npx_bin = shutil.which("npx") or shutil.which("npx.cmd")
    if not hf_bin and not npx_bin:
        logging.warning("HyperFrames/npx não encontrado. Usando fallback Pillow + ffmpeg.")
        return None

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, "reel_oferta.mp4")
    arquivo_saida_abs = os.path.abspath(arquivo_saida)

    job_dir = os.path.abspath(os.path.join(OUTPUT_DIR, "hf_job"))
    assets_dir = os.path.join(job_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)

    # 1. Prepara imagem do produto em assets/produto.jpg
    prod_img_path = os.path.join(assets_dir, "produto.jpg")
    tem_imagem = False
    if img_bytes:
        try:
            with open(prod_img_path, "wb") as f_img:
                f_img.write(img_bytes)
            tem_imagem = True
        except Exception as e:
            logging.warning(f"Erro ao gravar produto.jpg para HyperFrames: {e}")

    # 2. Prepara áudio da Thalita em assets/voz.mp3 e calcula duração exata
    tem_audio = False
    duracao_audio = 0.0
    duracao_total = 10.0
    if audio_path and os.path.exists(audio_path):
        try:
            shutil.copy2(audio_path, os.path.join(assets_dir, "voz.mp3"))
            dur_probe = _obter_duracao_audio(audio_path)
            duracao_audio = round(dur_probe, 2) if dur_probe else 10.0
            duracao_total = round(max(9.0, min(22.0, duracao_audio + 0.8)), 2)
            tem_audio = True
        except Exception as e:
            logging.warning(f"Erro ao preparar áudio para HyperFrames: {e}")

    # 3. Dados dinâmicos da oferta + Tema multi-superfície
    copy = oportunidade.get("copy_venda", {})
    titulo_raw = (copy.get("titulo") or oportunidade.get("nome_produto") or "Super Oferta!").strip()
    if len(titulo_raw) > 78:
        titulo_raw = titulo_raw[:75].rsplit(" ", 1)[0] + "..."
    titulo_html = html.escape(titulo_raw)

    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    desconto = float(oportunidade.get("percentual_desconto", 0.0) or 0.0)
    tema_loja = _resolver_tema_loja(oportunidade, variante=variante)
    is_light = tema_loja["is_light"]

    store_label = tema_loja["label"]
    store_bg = tema_loja["store_bg_hex"]
    store_fg = tema_loja["store_fg_hex"]
    accent_color = tema_loja["price_hex"] if is_light else tema_loja["accent_hex"]
    top_stripe_color = tema_loja["store_bg_hex"] if is_light else tema_loja["accent_hex"]
    bg_gradient_css = f"linear-gradient(168deg, {tema_loja['bg_top_hex']} 0%, {tema_loja['bg_bot_hex']} 100%)"
    gr, gg, gb = tema_loja["glow_rgb"]
    glow_bg_css = (
        f"radial-gradient(ellipse 75% 45% at 50% 24%, rgba({gr},{gg},{gb},0.14) 0%, transparent 72%)"
        if is_light
        else f"radial-gradient(ellipse 80% 48% at 50% 22%, rgba({gr},{gg},{gb},0.34) 0%, transparent 72%)"
    )
    grid_line_css = "rgba(15, 23, 42, 0.045)" if is_light else "rgba(255, 255, 255, 0.045)"
    status_bg_css = "#FFFFFF" if is_light else "rgba(255, 255, 255, 0.08)"
    stage_shadow_css = "0 24px 52px rgba(15, 23, 42, 0.12)" if is_light else "0 32px 64px rgba(0, 0, 0, 0.45)"
    stage_border_css = "2px solid #CBD5E1" if is_light else f"2px solid rgba({gr},{gg},{gb},0.32)"
    savings_bg_css = (
        f"rgb{tema_loja['savings_bg_rgb']}"
        if is_light
        else f"rgba({gr},{gg},{gb},0.16)"
    )
    savings_border_css = (
        accent_color
        if is_light
        else f"rgba({gr},{gg},{gb},0.48)"
    )
    cta_bg_css = tema_loja["cta_bg_hex"]
    cta_fg_css = tema_loja["cta_fg_hex"]
    cta_shine_css = "rgba(255, 255, 255, 0.18)" if is_light else "rgba(10, 11, 14, 0.14)"

    preco_novo_str = f"R$ {preco_atual:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    bloco_preco_antigo = ""
    bloco_economia = ""
    if preco_antigo and float(preco_antigo) > preco_atual:
        preco_antigo_f = float(preco_antigo)
        economia_f = preco_antigo_f - preco_atual
        preco_antigo_str = f"DE R$ {preco_antigo_f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        economia_str = f"ECONOMIZE R$ {economia_f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        bloco_preco_antigo = f"""
          <div id="old-price-wrap">
            <span>{preco_antigo_str}</span>
            <div id="strike-line"></div>
          </div>"""
        bloco_economia = f'<div id="savings-pill">{economia_str}</div>'

    badge_off_html = (
        f'<div id="badge-off"><span class="off-num">-{desconto:.0f}%</span><span class="off-lbl">OFF</span></div>'
        if desconto >= 5
        else ""
    )
    img_html = '<img id="product-img" src="./assets/produto.jpg" alt="Produto" />' if tem_imagem else ""
    audio_html = (
        f'<audio id="voice-track" src="./assets/voz.mp3" data-start="0.2" data-duration="{duracao_audio}" data-track-index="1"></audio>'
        if tem_audio
        else ""
    )

    # 4. Escreve hyperframes.json e index.html (template Multi-Superfície 1080x1920 com Frame 0 visível)
    with open(os.path.join(job_dir, "hyperframes.json"), "w", encoding="utf-8") as f_cfg:
        json.dump(
            {
                "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
                "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
                "media": {"autoProxy": True},
            },
            f_cfg,
            indent=2,
        )

    is_min_hist = bool(oportunidade.get("menor_preco_historico"))
    header_alert_txt = "MENOR PREÇO 180D" if is_min_hist else "OFERTA VERIFICADA"

    threejs_bloco = None
    threejs_ativo = False
    deve_tentar_threejs = (
        (not is_light and threejs_scenes.threejs_habilitado("oferta"))
        if usar_threejs is None
        else (bool(usar_threejs) and not is_light)
    )
    if deve_tentar_threejs:
        module_rel = threejs_scenes.preparar_asset_threejs(assets_dir)
        if module_rel:
            threejs_bloco = threejs_scenes.gerar_bloco_threejs_oferta(
                tema_loja=tema_loja,
                duracao_total=duracao_total,
                is_min_hist=is_min_hist,
                module_url=module_rel,
            )
            threejs_ativo = True

    broll_selecionado = None if (is_light or threejs_ativo) else selecionar_broll_fundo()
    broll_pronto = None
    if broll_selecionado:
        broll_pronto = preparar_broll_fundo_mp4(
            broll_selecionado,
            duracao_total,
            os.path.join(assets_dir, "broll_bg.mp4"),
        )
    broll_html = (
        f'<video id="broll-bg" src="./assets/broll_bg.mp4" muted playsinline '
        f'data-start="0" data-duration="{duracao_total}" data-track-index="0"></video>'
        '<div id="broll-scrim"></div>'
        if broll_pronto
        else ""
    )
    header_icon_svg = (
        '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 18 13.5 8.5 8.5 13.5 1 6"></polyline><polyline points="17 18 23 18 23 12"></polyline></svg>'
        if is_min_hist
        else '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>'
    )
    cta_icon_svg = '<svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.75" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><polyline points="19 12 12 19 5 12"></polyline></svg>'

    index_html = f"""<!doctype html>
<html lang="pt-BR">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700;800;900&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      :root {{
        --bg: {tema_loja['bg_top_hex']};
        --surface: {tema_loja['surface_hex']};
        --border: {tema_loja['border_hex']};
        --text: {tema_loja['text_hex']};
        --muted: {tema_loja['muted_hex']};
        --accent: {accent_color};
        --top-stripe: {top_stripe_color};
        --danger: #FF3B30;
        --store-bg: {store_bg};
        --store-fg: {store_fg};
      }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{
        width: 1080px; height: 1920px; overflow: hidden;
        background: var(--bg);
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        color: var(--text);
        -webkit-font-smoothing: antialiased;
      }}
      #root {{
        position: relative; width: 1080px; height: 1920px; overflow: hidden;
        background: {bg_gradient_css};
      }}
      #bg-glow {{
        position: absolute; inset: 0; pointer-events: none; z-index: 1;
        background: {glow_bg_css};
      }}
      #bg-grid {{
        position: absolute; inset: 0; pointer-events: none; z-index: 1;
        background-image:
          linear-gradient(to right, {grid_line_css} 1px, transparent 1px),
          linear-gradient(to bottom, {grid_line_css} 1px, transparent 1px);
        background-size: 54px 54px;
        mask-image: radial-gradient(ellipse 85% 75% at 50% 42%, #000 35%, transparent 100%);
      }}
      #broll-bg {{
        position: absolute; inset: 0; width: 1080px; height: 1920px;
        object-fit: cover; z-index: 0;
      }}
      #broll-scrim {{
        position: absolute; inset: 0; pointer-events: none; z-index: 1;
        background: radial-gradient(ellipse 90% 80% at 50% 42%, {tema_loja['scrim_rgba_mid']} 0%, {tema_loja['scrim_rgba_edge']} 100%);
      }}
      #top-accent {{
        position: absolute; top: 0; left: 0; width: 1080px; height: 14px;
        background: var(--top-stripe); z-index: 5;
      }}
      /* Invariante HyperFrames: class="clip" apenas no container raiz #stage (calibrado para crop 3:4 y=240..1680) */
      #stage {{
        position: absolute; inset: 0; width: 1080px; height: 1920px;
        display: flex; flex-direction: column; align-items: center;
        padding: 256px 76px 248px 76px;
        z-index: 2;
      }}
      #masthead {{
        width: 100%;
        display: flex; align-items: center; justify-content: space-between;
        padding-bottom: 22px;
        border-bottom: 1px solid var(--border);
      }}
      #brand-lockup {{
        display: flex; align-items: center; gap: 14px;
      }}
      #brand-dot {{
        width: 14px; height: 14px; border-radius: 3px;
        background: var(--accent);
      }}
      #brand-name {{
        font-family: "Barlow Condensed", sans-serif;
        font-size: 36px; font-weight: 900; letter-spacing: 0.08em;
        color: var(--text); text-transform: uppercase;
      }}
      #status-tag {{
        display: inline-flex; align-items: center; gap: 10px;
        padding: 10px 22px; border-radius: 8px;
        background: {status_bg_css};
        border: 1.5px solid var(--border);
        color: var(--accent);
        font-size: 24px; font-weight: 800; letter-spacing: 0.06em;
        text-transform: uppercase;
      }}
      #product-stage {{
        position: relative;
        margin-top: 26px;
        width: 100%; height: 610px;
        background: #FFFFFF;
        border-radius: 28px;
        border: {stage_border_css};
        padding: 52px;
        display: flex; align-items: center; justify-content: center;
        overflow: hidden;
        box-shadow: {stage_shadow_css};
      }}
      #product-img {{
        max-width: 92%; max-height: 92%; object-fit: contain;
        transform-origin: center center;
      }}
      #badge-store {{
        position: absolute; left: 28px; bottom: 28px;
        padding: 12px 24px; border-radius: 10px;
        background: var(--store-bg); color: var(--store-fg);
        font-family: "Barlow Condensed", sans-serif;
        font-size: 32px; font-weight: 900; letter-spacing: 0.05em;
        text-transform: uppercase;
        box-shadow: 0 10px 24px rgba(0, 0, 0, 0.20);
      }}
      #badge-off {{
        position: absolute; right: 28px; top: 28px;
        background: var(--danger); color: #FFFFFF;
        padding: 14px 26px; border-radius: 14px;
        display: flex; align-items: baseline; gap: 8px;
        box-shadow: 0 14px 30px rgba(255, 59, 48, 0.35);
      }}
      .off-num {{
        font-family: "Barlow Condensed", sans-serif;
        font-size: 62px; font-weight: 900; line-height: 0.92;
        font-variant-numeric: tabular-nums;
      }}
      .off-lbl {{
        font-family: "Barlow Condensed", sans-serif;
        font-size: 30px; font-weight: 800; letter-spacing: 0.04em;
      }}
      #title {{
        margin-top: 38px; width: 100%;
        text-align: left; color: var(--text);
        font-size: 46px; font-weight: 800; line-height: 1.18;
        letter-spacing: -0.025em;
        display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
        overflow: hidden;
      }}
      #price-panel {{
        margin-top: 30px; width: 100%;
        padding: 30px 36px; border-radius: 24px;
        background: var(--surface);
        border: 1.5px solid var(--border);
        display: flex; flex-direction: column; gap: 8px;
      }}
      #price-top-row {{
        display: flex; align-items: center; justify-content: space-between;
        min-height: 44px;
      }}
      #old-price-wrap {{
        position: relative; display: inline-block;
        font-family: "Barlow Condensed", sans-serif;
        font-size: 42px; font-weight: 700; letter-spacing: 0.02em;
        color: var(--muted); font-variant-numeric: tabular-nums;
      }}
      #strike-line {{
        position: absolute; left: -8px; right: -8px; top: 50%; height: 5px;
        background: var(--danger); border-radius: 2px;
        transform-origin: left center; transform: scaleX(0);
      }}
      #savings-pill {{
        padding: 8px 18px; border-radius: 8px;
        background: {savings_bg_css};
        border: 1.5px solid {savings_border_css};
        color: var(--accent);
        font-size: 24px; font-weight: 800; letter-spacing: 0.03em;
        font-variant-numeric: tabular-nums;
      }}
      #new-price {{
        font-family: "Barlow Condensed", sans-serif;
        font-size: 138px; font-weight: 900; line-height: 0.96;
        letter-spacing: -0.02em;
        color: var(--accent);
        font-variant-numeric: tabular-nums;
      }}
      #cta-wrap {{
        margin-top: 32px; position: relative; width: 100%; height: 104px;
        border-radius: 20px; background: {cta_bg_css}; color: {cta_fg_css};
        display: flex; align-items: center; justify-content: center; gap: 16px;
        overflow: hidden;
        box-shadow: 0 18px 36px rgba(0, 0, 0, 0.25);
      }}
      #cta-text {{
        font-family: "Barlow Condensed", sans-serif;
        font-size: 36px; font-weight: 900; letter-spacing: 0.04em;
        text-transform: uppercase;
      }}
      #cta-icon {{
        display: flex; align-items: center; justify-content: center;
      }}
      #cta-shine {{
        position: absolute; top: 0; left: -260px; width: 180px; height: 100%;
        background: linear-gradient(90deg, transparent, {cta_shine_css}, transparent);
        transform: skewX(-22deg);
      }}
      #cta-progress-track {{
        position: absolute; left: 0; bottom: 0; width: 100%; height: 7px;
        background: rgba(128, 128, 128, 0.18);
      }}
      #cta-progress-bar {{
        width: 100%; height: 100%; background: var(--danger);
        transform-origin: left center; transform: scaleX(0);
      }}
      #footer-handle {{
        margin-top: 22px; width: 100%;
        display: flex; justify-content: space-between; align-items: center;
        font-size: 24px; font-weight: 700; color: var(--muted);
        letter-spacing: 0.05em;
      }}
      {threejs_bloco['css'] if threejs_bloco else ''}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{duracao_total}" data-width="1080" data-height="1920">
      <div id="top-accent"></div>
      {threejs_bloco['html'] if threejs_bloco else ''}
      {broll_html}
      <div id="bg-glow"></div>
      <div id="bg-grid"></div>
      <div id="stage" class="clip" data-start="0" data-duration="{duracao_total}" data-track-index="0">
        <header id="masthead">
          <div id="brand-lockup">
            <div id="brand-dot"></div>
            <span id="brand-name">GAMESTORE // RADAR</span>
          </div>
          <div id="status-tag">{header_icon_svg}<span>{header_alert_txt}</span></div>
        </header>

        <section id="product-stage">
          {img_html}
          <div id="badge-store">{store_label}</div>
          {badge_off_html}
        </section>

        <h1 id="title">{titulo_html}</h1>

        <section id="price-panel">
          <div id="price-top-row">
            {bloco_preco_antigo}
            {bloco_economia}
          </div>
          <div id="new-price">{preco_novo_str}</div>
        </section>

        <div id="cta-wrap">
          <span id="cta-icon">{cta_icon_svg}</span>
          <span id="cta-text">LINK NA BIO OU 1º COMENTÁRIO</span>
          <div id="cta-shine"></div>
          <div id="cta-progress-track"><div id="cta-progress-bar"></div></div>
        </div>

        <footer id="footer-handle">
          <span>@PROMOSGEEKTECH</span>
          <span>ESTOQUE LIMITADO</span>
        </footer>
      </div>
      {audio_html}
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      /* Frame 0 já nasce 100% legível e colorido (zero opacity:0 em t=0 -> thumb-stop imediato!) */
      tl.fromTo("#masthead", {{ y: -8 }}, {{ y: 0, duration: 0.35, ease: "power3.out" }}, 0.0);
      tl.fromTo("#product-stage", {{ scale: 0.96 }}, {{ scale: 1.0, duration: 0.45, ease: "power3.out" }}, 0.0);
      if (document.querySelector("#product-img")) {{
        tl.fromTo("#product-img", {{ scale: 0.96 }}, {{ scale: 1.07, duration: {max(duracao_total - 0.2, 5.0)}, ease: "none" }}, 0.0);
      }}
      if (document.querySelector("#badge-off")) {{
        tl.fromTo("#badge-off", {{ scale: 1.12 }}, {{ scale: 1.0, duration: 0.38, ease: "back.out(1.7)" }}, 0.15);
      }}
      tl.fromTo("#price-panel", {{ scale: 0.98 }}, {{ scale: 1.0, duration: 0.40, ease: "power3.out" }}, 0.25);
      if (document.querySelector("#old-price-wrap")) {{
        tl.to("#strike-line", {{ scaleX: 1, duration: 0.42, ease: "power3.inOut" }}, 0.65);
      }}
      tl.fromTo("#new-price", {{ scale: 1.0 }}, {{ scale: 1.04, duration: 0.24, yoyo: true, repeat: 1, ease: "power2.out" }}, 0.95);
      if (document.querySelector("#savings-pill")) {{
        tl.fromTo("#savings-pill", {{ scale: 0.94 }}, {{ scale: 1.0, duration: 0.30, ease: "back.out(1.6)" }}, 1.15);
      }}
      tl.to("#cta-progress-bar", {{ scaleX: 1, duration: {max(duracao_total - 0.4, 4.0)}, ease: "none" }}, 0.3);
      tl.fromTo("#cta-icon", {{ y: -4 }}, {{ y: 5, duration: 0.55, yoyo: true, repeat: 9, ease: "sine.inOut" }}, 0.8);
      tl.fromTo("#cta-shine", {{ left: "-260px" }}, {{ left: "1020px", duration: 0.85, ease: "power2.inOut" }}, 2.0);
      tl.fromTo("#cta-shine", {{ left: "-260px" }}, {{ left: "1020px", duration: 0.85, ease: "power2.inOut" }}, 5.4);

      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
    {threejs_bloco['script'] if threejs_bloco else ''}
  </body>
</html>"""

    with open(os.path.join(job_dir, "index.html"), "w", encoding="utf-8") as f_html:
        f_html.write(index_html)

    cmd = (
        [hf_bin, "render", "--output", arquivo_saida_abs]
        if hf_bin
        else [npx_bin, "--yes", "hyperframes", "render", "--output", arquivo_saida_abs]
    )

    t_ini = time.monotonic()
    try:
        logging.info(f"⚡ Renderizando Reel animado via HyperFrames ({duracao_total}s, threejs={threejs_ativo})...")
        res = subprocess.run(cmd, cwd=job_dir, capture_output=True, text=True, timeout=240)
        render_s = round(time.monotonic() - t_ini, 2)
        if res.returncode == 0 and os.path.exists(arquivo_saida_abs) and os.path.getsize(arquivo_saida_abs) > 50000:
            tamanho_kb = os.path.getsize(arquivo_saida_abs) // 1024
            logging.info(
                f"🎬 Reel HyperFrames gerado com sucesso ({duracao_total}s, {tamanho_kb} KB, render_s={render_s}, threejs={threejs_ativo}): {arquivo_saida_abs}"
            )
            return anexar_outro_gamestore(arquivo_saida_abs)
        err_tail = (res.stderr or res.stdout or "").strip()[-400:]
        logging.warning(f"HyperFrames retornou código {res.returncode} (render_s={render_s}, threejs={threejs_ativo}: {err_tail}).")
    except Exception as e:
        render_s = round(time.monotonic() - t_ini, 2)
        logging.warning(f"Exceção no HyperFrames (render_s={render_s}, threejs={threejs_ativo}): {e}")

    if threejs_ativo:
        logging.warning("🔄 Reexecutando Reel oferta HyperFrames sem Three.js (retry de blindagem)...")
        return gerar_video_reel_hyperframes(
            oportunidade=oportunidade,
            img_bytes=img_bytes,
            preco_antigo=preco_antigo,
            audio_path=audio_path,
            arquivo_saida=arquivo_saida,
            variante=variante,
            usar_threejs=False,
        )

    return None


# --- FÁBRICA EDITORIAL TECH/GAMER (Card 4:5 + Reel 9:16 HyperFrames com Thalita) ---


def _paleta_categoria_editorial(tag_categoria):
    """Retorna paleta neon calibrada para contraste sobre scrim obsidian."""
    cat = str(tag_categoria or "TECH").strip().upper()
    if any(k in cat for k in ("HARD", "GPU", "CPU", "PC", "SSD")):
        return (217, 255, 0), "#D9FF00", "HARDWARE"
    if any(k in cat for k in ("GAME", "JOGO", "CONSOLE", "PS5", "XBOX", "SWITCH")):
        return (0, 240, 255), "#00F0FF", "GAMES"
    if any(k in cat for k in ("TECH", "CEL", "MOBILE", "AI", "IA")):
        return (250, 204, 21), "#FACC15", "TECH"
    return (56, 189, 248), "#38BDF8", (cat[:16] or "TECH")


def _norm_palavra(txt):
    bruto = unicodedata.normalize("NFKD", str(txt or "").lower())
    sem_acentos = "".join(ch for ch in bruto if not unicodedata.combining(ch))
    return re.sub(r"[^\w]", "", sem_acentos)


def _aplicar_destaque_html(headline, destaque):
    """Destaca palavras de destaque_card dentro da headline HTML sem quebrar acentos."""
    hl_str = str(headline or "").strip()
    tokens_dest = {_norm_palavra(p) for p in str(destaque or "").split() if _norm_palavra(p)}
    if not tokens_dest:
        return html.escape(hl_str)

    partes = []
    for palavra in hl_str.split():
        esc = html.escape(palavra)
        if _norm_palavra(palavra) in tokens_dest:
            partes.append(f'<span class="hl-accent">{esc}</span>')
        else:
            partes.append(esc)
    return " ".join(partes)


def gerar_locucao_texto_ptbr(
    texto_fala,
    arquivo_saida=None,
    voice=VOZ_PADRAO_REEL,
    rate="+8%",
):
    """Gera locução neural PT-BR via edge-tts (Thalita) a partir de roteiro pronto."""
    if not EDGE_TTS_OK:
        logging.warning("Biblioteca 'edge-tts' não instalada. Reel editorial será gerado sem voz.")
        return None

    fala_limpa = re.sub(r"https?://\S+", "", str(texto_fala or ""))
    fala_limpa = re.sub(r"\s+", " ", fala_limpa).strip()
    if not fala_limpa:
        return None

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, "reel_editorial_voz.mp3")

    try:
        async def _run():
            comm = edge_tts.Communicate(fala_limpa, voice=voice, rate=rate)
            await comm.save(arquivo_saida)

        asyncio.run(_run())
        if os.path.exists(arquivo_saida) and os.path.getsize(arquivo_saida) > 1000:
            logging.info(f"🎙️ Locução editorial PT-BR ({voice}) gerada: {arquivo_saida}")
            return arquivo_saida
    except Exception as exc:
        logging.warning(f"Falha ao gerar locução editorial edge-tts: {exc}")

    return None


def gerar_card_editorial_rss(
    headline_card,
    destaque_card="",
    tag_categoria="TECH",
    fonte="Redação",
    img_bytes=None,
    arquivo_saida=None,
    tamanho=(1080, 1350),
    modo="feed",
):
    """
    Gera card editorial (4:5 Feed 1080x1350, 9:16 Story 1080x1920 ou 9:16 Reel fallback):
      - Foto real da notícia com smart-crop (ou fundo obsidian com grade e glow quando sem foto)
      - Scrim cinematográfico escuro calibrado para safe zones e contraste WCAG na tipografia
      - Pill de categoria neon no topo + headline bold com palavras em destaque neon
      - Barra de rodapé limpa: GAMESTORE / GIRO GAMESTORE  •  VIA [FONTE]
    """
    if not PILLOW_OK:
        logging.warning("Pillow não disponível para gerar card editorial.")
        return None

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, "card_editorial_rss.jpg")

    w, h = int(tamanho[0]), int(tamanho[1])
    modo_norm = str(modo or "feed").strip().lower()
    if modo_norm == "feed" and h >= 1700:
        modo_norm = "story"

    cor_accent, _, cat_label = _paleta_categoria_editorial(tag_categoria)
    cor_bg = (10, 11, 14)
    cor_text = (245, 247, 250)
    cor_muted = (165, 174, 190)

    # 1. Fundo: foto real com crop inteligente ou obsidian tech editorial
    canvas = None
    if img_bytes:
        try:
            foto = Image.open(BytesIO(img_bytes))
            if foto.mode in ("RGBA", "LA", "P"):
                fundo = Image.new("RGB", foto.size, cor_bg)
                if foto.mode == "P":
                    foto = foto.convert("RGBA")
                fundo.paste(foto, mask=foto.split()[-1] if foto.mode == "RGBA" else None)
                foto = fundo
            else:
                foto = foto.convert("RGB")
            foto = ImageOps.fit(foto, (w, h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.35))
            foto = ImageEnhance.Contrast(foto).enhance(1.06)
            canvas = foto
        except Exception as exc:
            logging.warning(f"Falha ao processar foto da notícia no card editorial (usando fallback dark): {exc}")
            canvas = None

    if canvas is None:
        canvas = Image.new("RGB", (w, h), cor_bg)
        draw_bg = ImageDraw.Draw(canvas)
        for gx in range(0, w, 54):
            draw_bg.line([(gx, 0), (gx, h)], fill=(20, 23, 30), width=1)
        for gy in range(0, h, 54):
            draw_bg.line([(0, gy), (w, gy)], fill=(20, 23, 30), width=1)
        # Glow sutil no topo direito com a cor da categoria
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dg = ImageDraw.Draw(glow)
        for rad, alp in ((520, 22), (380, 28), (240, 34)):
            dg.ellipse([w - rad - 40, -rad // 2, w + rad // 2, rad + 120], fill=(*cor_accent, alp))
        canvas = Image.alpha_composite(canvas.convert("RGBA"), glow).convert("RGB")

    # 2. Scrim cinematográfico vertical tintado pela categoria + Safe Zones por formato
    if modo_norm == "reel":
        pad_left, pad_right = 72, 164
        y_top = 224
        footer_bottom_margin = 544
        bot_start_frac, bot_solid_frac = 0.28, 0.58
    elif modo_norm == "story":
        pad_left, pad_right = 72, 72
        y_top = 224
        footer_bottom_margin = 310
        bot_start_frac, bot_solid_frac = 0.36, 0.72
    else:
        pad_left, pad_right = 72, 72
        y_top = 58
        footer_bottom_margin = 72
        bot_start_frac, bot_solid_frac = 0.42, 0.80

    # Tintagem sutil do scrim de acordo com a categoria editorial (quebra preto neutro chapado)
    if cat_label == "HARDWARE":
        scrim_rgb = (8, 22, 16)
    elif cat_label == "GAMES":
        scrim_rgb = (10, 14, 34)
    else:
        scrim_rgb = (14, 16, 30)

    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    scrim_draw = ImageDraw.Draw(scrim)
    top_end = int(h * 0.20)
    bot_start = int(h * bot_start_frac)
    bot_solid = int(h * bot_solid_frac)
    max_bot_alpha = 236 if modo_norm == "feed" else 244

    for y in range(h):
        alpha = 0
        if y < top_end:
            ratio = 1.0 - (y / max(top_end, 1))
            alpha = int(160 * ratio)
        if y >= bot_start:
            if y >= bot_solid:
                alpha = max(alpha, max_bot_alpha)
            else:
                ratio = (y - bot_start) / max(bot_solid - bot_start, 1)
                alpha = max(alpha, int(max_bot_alpha * (ratio ** 1.4)))
        if alpha > 0:
            scrim_draw.line([(0, y), (w, y)], fill=(*scrim_rgb, alpha))

    canvas = Image.alpha_composite(canvas.convert("RGBA"), scrim).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    # Faixa superior de acento
    draw.rectangle([0, 0, w, 9], fill=cor_accent)

    max_txt_w = max(320, w - pad_left - pad_right)

    # 3. Pill de categoria no topo + selo discreto
    f_pill = _carregar_fonte(26, bold=True)
    pill_txt = cat_label
    pb = draw.textbbox((0, 0), pill_txt, font=f_pill)
    pill_w = (pb[2] - pb[0]) + 62
    pill_h = 52
    draw.rounded_rectangle(
        [pad_left, y_top, pad_left + pill_w, y_top + pill_h],
        radius=12,
        fill=(15, 18, 25),
        outline=cor_accent,
        width=2,
    )
    draw.rounded_rectangle(
        [pad_left + 18, y_top + 17, pad_left + 34, y_top + 33],
        radius=4,
        fill=cor_accent,
    )
    draw.text((pad_left + 44, y_top + 11), pill_txt, font=f_pill, fill=cor_text)

    f_giro = _carregar_fonte(24, bold=True)
    top_right_txt = "@PROMOSGEEKTECH" if modo_norm == "story" else "GIRO GAMESTORE"
    gb = draw.textbbox((0, 0), top_right_txt, font=f_giro)
    draw.text((w - pad_right - (gb[2] - gb[0]), y_top + 13), top_right_txt, font=f_giro, fill=cor_muted)

    # 4. Headline editorial com auto-ajuste de fonte + destaque neon inline
    headline_limpa = re.sub(r"\s+", " ", str(headline_card or "Novidade Tech & Gamer")).strip()
    tokens_dest = {_norm_palavra(p) for p in str(destaque_card or "").split() if _norm_palavra(p)}

    font_hl = _carregar_fonte(60, bold=True)
    linhas_hl = [headline_limpa]
    line_step = 72
    tamanhos_candidatos = (58, 52, 46, 42) if modo_norm == "reel" else (68, 62, 56, 50, 44)
    for tam_fonte in tamanhos_candidatos:
        cand_font = _carregar_fonte(tam_fonte, bold=True)
        # Calcula largura aproximada e envolve palavra a palavra com precisão em px
        palavras = headline_limpa.split()
        linhas_tmp = []
        atual = ""
        for pal in palavras:
            teste = f"{atual} {pal}".strip()
            tb = draw.textbbox((0, 0), teste, font=cand_font)
            if (tb[2] - tb[0]) <= max_txt_w or not atual:
                atual = teste
            else:
                linhas_tmp.append(atual)
                atual = pal
        if atual:
            linhas_tmp.append(atual)
        if len(linhas_tmp) <= 4:
            font_hl = cand_font
            linhas_hl = linhas_tmp
            line_step = int(tam_fonte * 1.18)
            break
    else:
        font_hl = _carregar_fonte(42 if modo_norm == "reel" else 44, bold=True)
        linhas_hl = textwrap.wrap(headline_limpa, width=22 if modo_norm == "reel" else 26)[:4]
        line_step = 50 if modo_norm == "reel" else 54

    # Posicionamento acima do rodapé respeitando a safe zone do modo
    y_footer_txt = h - footer_bottom_margin
    y_divider = y_footer_txt - 28
    hl_block_h = len(linhas_hl) * line_step
    y_accent_bar = y_divider - hl_block_h - 36
    y_hl_start = y_accent_bar + 22

    # Barra de acento curta antes da manchete
    draw.rounded_rectangle([pad_left, y_accent_bar, pad_left + 92, y_accent_bar + 7], radius=4, fill=cor_accent)

    # Renderização palavra por palavra com sombra leve + cor neon nas palavras-chave
    for idx_l, linha in enumerate(linhas_hl):
        y_line = y_hl_start + (idx_l * line_step)
        x_cursor = pad_left
        palavras_linha = linha.split()
        for p_idx, pal in enumerate(palavras_linha):
            is_hi = _norm_palavra(pal) in tokens_dest
            cor_pal = cor_accent if is_hi else cor_text
            sufixo = " " if p_idx < len(palavras_linha) - 1 else ""
            trecho = pal + sufixo
            draw.text((x_cursor + 2, y_line + 3), trecho, font=font_hl, fill=(0, 0, 0))
            draw.text((x_cursor, y_line), trecho, font=font_hl, fill=cor_pal)
            pb_w = draw.textbbox((0, 0), trecho, font=font_hl)
            x_cursor += pb_w[2] - pb_w[0]

    # 5. Barra de rodapé limpa
    draw.line([(pad_left, y_divider), (w - pad_right, y_divider)], fill=(48, 54, 68), width=2)
    f_foot = _carregar_fonte(24 if modo_norm == "reel" else 26, bold=True)
    fonte_upper = str(fonte or "REDAÇÃO").strip().upper()

    if modo_norm == "story":
        foot_story = f"GIRO GAMESTORE  •  VIA {fonte_upper}"
        draw.text((pad_left, y_footer_txt), foot_story, font=f_foot, fill=cor_muted)
    elif modo_norm == "reel":
        foot_reel = f"GAMESTORE  •  VIA {fonte_upper}"
        draw.text((pad_left, y_footer_txt), foot_reel, font=f_foot, fill=cor_text)
    else:
        foot_left = f"GAMESTORE  •  VIA {fonte_upper}"
        draw.text((pad_left, y_footer_txt), foot_left, font=f_foot, fill=cor_text)

        foot_right = "@PROMOSGEEKTECH"
        frb = draw.textbbox((0, 0), foot_right, font=f_foot)
        draw.text((w - pad_right - (frb[2] - frb[0]), y_footer_txt), foot_right, font=f_foot, fill=cor_accent)

    canvas.save(arquivo_saida, format="JPEG", quality=93)
    logging.info(f"🎨 Card editorial {w}x{h} ({modo_norm}) gerado: {arquivo_saida}")
    return arquivo_saida


def gerar_story_editorial_rss(
    headline_card,
    destaque_card="",
    tag_categoria="TECH",
    fonte="Redação",
    img_bytes=None,
    arquivo_saida=None,
):
    """Gera Story editorial estático 9:16 (1080x1920, sem narração) em media_output/story_editorial.jpg."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, "story_editorial.jpg")
    return gerar_card_editorial_rss(
        headline_card=headline_card,
        destaque_card=destaque_card,
        tag_categoria=tag_categoria,
        fonte=fonte,
        img_bytes=img_bytes,
        arquivo_saida=arquivo_saida,
        tamanho=(1080, 1920),
        modo="story",
    )


def gerar_reel_editorial_rss(
    headline_card,
    destaque_card="",
    tag_categoria="TECH",
    fonte="Redação",
    roteiro_reel="",
    img_bytes=None,
    arquivo_saida=None,
    usar_threejs=None,
):
    """
    Gera Reel Editorial 9:16 (1080x1920) via HeyGen HyperFrames + locução da Thalita (edge-tts),
    com fallback automático para Card 9:16 Pillow + ffmpeg.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, "reel_editorial_rss.mp4")
    arquivo_saida_abs = os.path.abspath(arquivo_saida)

    voz_path = gerar_locucao_texto_ptbr(
        roteiro_reel or headline_card,
        arquivo_saida=os.path.join(OUTPUT_DIR, "reel_editorial_voz.mp3"),
    )

    duracao_audio = 0.0
    duracao_total = 12.0
    tem_audio = False
    if voz_path and os.path.exists(voz_path):
        dur_probe = _obter_duracao_audio(voz_path)
        duracao_audio = round(dur_probe, 2) if dur_probe else 12.0
        duracao_total = round(max(10.0, min(26.0, duracao_audio + 0.8)), 2)
        tem_audio = True

    hf_bin = shutil.which("hyperframes") or shutil.which("hyperframes.cmd")
    npx_bin = shutil.which("npx") or shutil.which("npx.cmd")

    if hf_bin or npx_bin:
        job_dir = os.path.abspath(os.path.join(OUTPUT_DIR, "hf_editorial_job"))
        assets_dir = os.path.join(job_dir, "assets")
        os.makedirs(assets_dir, exist_ok=True)

        tem_img = False
        if img_bytes:
            try:
                with open(os.path.join(assets_dir, "noticia.jpg"), "wb") as f_img:
                    f_img.write(img_bytes)
                tem_img = True
            except Exception as exc:
                logging.warning(f"Erro ao gravar noticia.jpg para Reel editorial: {exc}")

        if tem_audio:
            shutil.copy2(voz_path, os.path.join(assets_dir, "voz_editorial.mp3"))

        _, accent_hex, cat_label = _paleta_categoria_editorial(tag_categoria)
        headline_markup = _aplicar_destaque_html(headline_card, destaque_card)
        fonte_esc = html.escape(str(fonte or "REDAÇÃO").strip().upper())

        with open(os.path.join(job_dir, "hyperframes.json"), "w", encoding="utf-8") as f_cfg:
            json.dump(
                {
                    "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
                    "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
                    "media": {"autoProxy": True},
                },
                f_cfg,
                indent=2,
            )

        bg_img_html = '<img id="hero-img" src="./assets/noticia.jpg" alt="Notícia" />' if tem_img else ""
        audio_html = (
            f'<audio id="voice-track" src="./assets/voz_editorial.mp3" data-start="0.2" data-duration="{duracao_audio}" data-track-index="1"></audio>'
            if tem_audio
            else ""
        )

        threejs_bloco = None
        threejs_ativo = False
        deve_tentar_threejs = (
            threejs_scenes.threejs_habilitado("editorial")
            if usar_threejs is None
            else bool(usar_threejs)
        )
        if deve_tentar_threejs:
            module_rel = threejs_scenes.preparar_asset_threejs(assets_dir)
            if module_rel:
                threejs_bloco = threejs_scenes.gerar_bloco_threejs_editorial(
                    accent_hex=accent_hex,
                    tag_categoria=tag_categoria,
                    duracao_total=duracao_total,
                    module_url=module_rel,
                )
                threejs_ativo = True

        index_html = f"""<!doctype html>
<html lang="pt-BR">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700;800;900&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      :root {{
        --bg: #0A0B0E;
        --text: #F5F7FA;
        --muted: #A5AEBE;
        --accent: {accent_hex};
      }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{
        width: 1080px; height: 1920px; overflow: hidden;
        background: var(--bg);
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
        color: var(--text);
      }}
      #root {{
        position: relative; width: 1080px; height: 1920px; overflow: hidden;
        background: var(--bg);
      }}
      #bg-grid {{
        position: absolute; inset: 0;
        background-image:
          linear-gradient(to right, rgba(255,255,255,0.035) 1px, transparent 1px),
          linear-gradient(to bottom, rgba(255,255,255,0.035) 1px, transparent 1px);
        background-size: 54px 54px;
      }}
      #hero-img {{
        position: absolute; inset: 0; width: 1080px; height: 1920px;
        object-fit: cover; object-position: 50% 35%;
        transform-origin: center center;
      }}
      #scrim {{
        position: absolute; inset: 0;
        background: linear-gradient(
          180deg,
          rgba(10,11,14,0.78) 0%,
          rgba(10,11,14,0.20) 20%,
          rgba(10,11,14,0.34) 34%,
          rgba(10,11,14,0.88) 54%,
          rgba(10,11,14,0.96) 72%,
          rgba(10,11,14,0.99) 100%
        );
      }}
      #top-stripe {{
        position: absolute; top: 0; left: 0; width: 1080px; height: 10px;
        background: var(--accent); z-index: 6;
      }}
      /* Invariante HyperFrames: class="clip" apenas no container raiz #stage + Safe Zone Reels */
      #stage {{
        position: absolute; inset: 0; width: 1080px; height: 1920px;
        display: flex; flex-direction: column; justify-content: space-between;
        padding: 224px 164px 540px 72px; z-index: 4;
      }}
      #masthead {{
        display: flex; align-items: center; justify-content: space-between; gap: 16px;
      }}
      #cat-pill {{
        display: inline-flex; align-items: center; gap: 12px;
        padding: 10px 22px; border-radius: 12px;
        background: rgba(15, 18, 25, 0.90);
        border: 2px solid var(--accent);
        font-family: "Barlow Condensed", sans-serif;
        font-size: 28px; font-weight: 900; letter-spacing: 0.08em;
      }}
      #cat-dot {{ width: 12px; height: 12px; border-radius: 4px; background: var(--accent); }}
      #brand-tag {{
        font-family: "Barlow Condensed", sans-serif;
        font-size: 26px; font-weight: 800; letter-spacing: 0.08em;
        color: var(--muted);
      }}
      #bottom-block {{
        display: flex; flex-direction: column; gap: 22px;
      }}
      #accent-rule {{
        width: 100px; height: 8px; border-radius: 4px;
        background: var(--accent); transform-origin: left center;
      }}
      #headline {{
        font-size: 58px; font-weight: 800; line-height: 1.14;
        letter-spacing: -0.025em;
        text-shadow: 0 4px 20px rgba(0, 0, 0, 0.72);
      }}
      .hl-accent {{ color: var(--accent); }}
      #progress-track {{
        width: 100%; height: 6px; border-radius: 999px;
        background: rgba(255, 255, 255, 0.14); overflow: hidden;
      }}
      #progress-bar {{
        width: 100%; height: 100%; background: var(--accent);
        transform-origin: left center; transform: scaleX(0);
      }}
      #footer-bar {{
        display: flex; justify-content: space-between; align-items: center;
        gap: 12px; flex-wrap: wrap;
        font-family: "Barlow Condensed", sans-serif;
        font-size: 26px; font-weight: 800; letter-spacing: 0.05em;
      }}
      #footer-handle {{ color: var(--accent); }}
      {threejs_bloco['css'] if threejs_bloco else ''}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="editorial" data-start="0" data-duration="{duracao_total}" data-width="1080" data-height="1920">
      <div id="top-stripe"></div>
      <div id="bg-grid"></div>
      {bg_img_html}
      <div id="scrim"></div>
      {threejs_bloco['html'] if threejs_bloco else ''}
      <div id="stage" class="clip" data-start="0" data-duration="{duracao_total}" data-track-index="0">
        <header id="masthead">
          <div id="cat-pill"><span id="cat-dot"></span><span>{cat_label}</span></div>
          <span id="brand-tag">GIRO GAMESTORE</span>
        </header>
        <section id="bottom-block">
          <div id="accent-rule"></div>
          <h1 id="headline">{headline_markup}</h1>
          <div id="progress-track"><div id="progress-bar"></div></div>
          <footer id="footer-bar">
            <span>GAMESTORE  •  VIA {fonte_esc}</span>
            <span id="footer-handle">@PROMOSGEEKTECH</span>
          </footer>
        </section>
      </div>
      {audio_html}
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      /* Frame 0 editorial já nasce 100% legível (manchete + categoria visíveis desde t=0.0s) */
      if (document.querySelector("#hero-img")) {{
        tl.fromTo("#hero-img", {{ scale: 1.0 }}, {{ scale: 1.12, duration: {duracao_total}, ease: "none" }}, 0.0);
      }}
      tl.fromTo("#masthead", {{ y: -8 }}, {{ y: 0, duration: 0.40, ease: "power3.out" }}, 0.0);
      tl.fromTo("#accent-rule", {{ scaleX: 0.7 }}, {{ scaleX: 1, duration: 0.45, ease: "power3.out" }}, 0.0);
      tl.fromTo("#headline", {{ y: 12 }}, {{ y: 0, duration: 0.50, ease: "power3.out" }}, 0.0);
      tl.fromTo("#footer-bar", {{ y: 8 }}, {{ y: 0, duration: 0.40, ease: "power2.out" }}, 0.15);
      tl.to("#progress-bar", {{ scaleX: 1, duration: {max(duracao_total - 0.4, 4.0)}, ease: "none" }}, 0.3);
      window.__timelines["editorial"] = tl;
      tl.seek(0);
    </script>
    {threejs_bloco['script'] if threejs_bloco else ''}
  </body>
</html>"""

        with open(os.path.join(job_dir, "index.html"), "w", encoding="utf-8") as f_html:
            f_html.write(index_html)

        cmd = (
            [hf_bin, "render", "--output", arquivo_saida_abs]
            if hf_bin
            else [npx_bin, "--yes", "hyperframes", "render", "--output", arquivo_saida_abs]
        )
        t_ini = time.monotonic()
        try:
            logging.info(f"⚡ Renderizando Reel editorial via HyperFrames ({duracao_total}s, threejs={threejs_ativo})...")
            res = subprocess.run(cmd, cwd=job_dir, capture_output=True, text=True, timeout=240)
            render_s = round(time.monotonic() - t_ini, 2)
            if res.returncode == 0 and os.path.exists(arquivo_saida_abs) and os.path.getsize(arquivo_saida_abs) > 50000:
                tamanho_kb = os.path.getsize(arquivo_saida_abs) // 1024
                logging.info(
                    f"🎬 Reel Editorial HyperFrames gerado ({duracao_total}s, {tamanho_kb} KB, render_s={render_s}, threejs={threejs_ativo}): {arquivo_saida_abs}"
                )
                return anexar_outro_gamestore(arquivo_saida_abs)
            err_tail = (res.stderr or res.stdout or "").strip()[-400:]
            logging.warning(f"HyperFrames editorial falhou (render_s={render_s}, threejs={threejs_ativo}, {res.returncode}: {err_tail}).")
        except Exception as exc:
            render_s = round(time.monotonic() - t_ini, 2)
            logging.warning(f"Exceção HyperFrames editorial (render_s={render_s}, threejs={threejs_ativo}): {exc}")

        if threejs_ativo:
            logging.warning("🔄 Reexecutando Reel editorial HyperFrames sem Three.js (retry de blindagem)...")
            return gerar_reel_editorial_rss(
                headline_card=headline_card,
                destaque_card=destaque_card,
                tag_categoria=tag_categoria,
                fonte=fonte,
                roteiro_reel=roteiro_reel,
                img_bytes=img_bytes,
                arquivo_saida=arquivo_saida,
                usar_threejs=False,
            )

    # Fallback Pillow + ffmpeg (Card 9:16 com Safe Zone Reels + áudio da Thalita)
    card_9x16 = gerar_card_editorial_rss(
        headline_card=headline_card,
        destaque_card=destaque_card,
        tag_categoria=tag_categoria,
        fonte=fonte,
        img_bytes=img_bytes,
        arquivo_saida=os.path.join(OUTPUT_DIR, "reel_editorial_card_fallback.jpg"),
        tamanho=(1080, 1920),
        modo="reel",
    )
    if not card_9x16:
        return None
    return gerar_video_reel_mp4(
        card_9x16,
        arquivo_saida=arquivo_saida_abs,
        duracao_segundos=int(math.ceil(duracao_total)),
        audio_path=voz_path,
        usar_broll=False,
        aplicar_outro=True,
    )


# --- CARROSSEL LIGHT EDITORIAL 4:5 (RADAR DO DIA) & CAPAS DE DESTAQUES IG ---


def _formatar_brl(valor):
    return f"R$ {float(valor or 0.0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _colar_produto_no_palco(canvas, img_bytes, box_x, box_y, box_w, box_h, margem=46):
    """Abre imagem de produto em bytes, converte transparência sobre branco e centraliza no palco."""
    if not img_bytes:
        return False
    try:
        prod = Image.open(BytesIO(img_bytes))
        if prod.mode in ("RGBA", "LA", "P"):
            fundo = Image.new("RGB", prod.size, (255, 255, 255))
            if prod.mode == "P":
                prod = prod.convert("RGBA")
            fundo.paste(prod, mask=prod.split()[-1] if prod.mode == "RGBA" else None)
            prod = fundo
        else:
            prod = prod.convert("RGB")
        prod = ImageOps.contain(prod, (max(40, box_w - margem * 2), max(40, box_h - margem * 2)), Image.Resampling.LANCZOS)
        px = box_x + (box_w - prod.width) // 2
        py = box_y + (box_h - prod.height) // 2
        canvas.paste(prod, (px, py))
        return True
    except Exception as exc:
        logging.warning(f"Falha ao colar foto de produto no slide 4:5: {exc}")
        return False


def gerar_card_oferta_4x5_light(
    oportunidade,
    img_bytes=None,
    preco_antigo=None,
    indice=1,
    total=3,
    arquivo_saida=None,
):
    """
    Gera slide 4:5 (1080x1350) em tema Light Editorial (#F4F6FA) para quebrar a parede dark
    no Grid do Instagram: foto ampla em palco branco, selo colorido da loja, preço em alto contraste
    e badge factual 'MENOR PREÇO 180D' somente quando menor_preco_historico=True.
    """
    if not PILLOW_OK:
        return None
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not arquivo_saida:
        arquivo_saida = os.path.join(OUTPUT_DIR, f"carrossel_slide_oferta_{indice}.jpg")

    w, h = 1080, 1350
    tema = _resolver_tema_loja(oportunidade, variante="light")
    is_min_hist = bool((oportunidade or {}).get("menor_preco_historico"))
    copy = (oportunidade or {}).get("copy_venda", {}) or {}
    titulo = (copy.get("titulo") or (oportunidade or {}).get("nome_produto") or "Achado Tech & Gamer").strip()
    preco_atual = float((oportunidade or {}).get("preco_atual", 0.0) or 0.0)
    desconto = float((oportunidade or {}).get("percentual_desconto", 0.0) or 0.0)
    media_hist = float((oportunidade or {}).get("preco_medio_historico", 0.0) or 0.0)

    canvas = _desenhar_gradiente_vertical(w, h, tema["bg_top_rgb"], tema["bg_bot_rgb"])
    draw = ImageDraw.Draw(canvas)

    # Micro-grade editorial sutil + faixa superior na cor oficial da loja
    for gx in range(0, w, 54):
        draw.line([(gx, 0), (gx, h)], fill=tema["grid_rgb"], width=1)
    for gy in range(0, h, 54):
        draw.line([(0, gy), (w, gy)], fill=tema["grid_rgb"], width=1)
    draw.rectangle([0, 0, w, 16], fill=tema["store_bg_rgb"])

    pad_x = 68
    inner_w = w - pad_x * 2

    # Cabeçalho limpo com anti-colisão horizontal
    f_pill = _carregar_fonte(24, bold=True)
    y_top = 54
    tag_txt = "MENOR PREÇO 180D" if is_min_hist else "OFERTA VERIFICADA"
    tb = draw.textbbox((0, 0), tag_txt, font=f_pill)
    tw_tag = (tb[2] - tb[0]) + 34
    tx_tag = w - pad_x - tw_tag
    draw.rounded_rectangle(
        [tx_tag, y_top - 4, w - pad_x, y_top + 42],
        radius=10,
        fill=(220, 252, 231) if is_min_hist else (255, 255, 255),
        outline=tema["price_rgb"],
        width=2,
    )
    _desenhar_texto_centralizado_fit(
        draw, tx_tag, y_top - 4, tw_tag, 46, tag_txt, tam_max=24, cor=tema["price_rgb"], bold=True, pad_x=14, tam_min=16
    )

    brand_txt = f"RADAR 180D  •  ACHADO {indice:02d}/{total:02d}"
    max_brand_w = max(200, tx_tag - (pad_x + 26) - 20)
    f_brand, _, _ = _ajustar_fonte_para_largura(draw, brand_txt, tam_max=30, max_width=max_brand_w, bold=True, tam_min=20)
    draw.rounded_rectangle([pad_x, y_top + 6, pad_x + 14, y_top + 26], radius=4, fill=tema["price_rgb"])
    draw.text((pad_x + 26, y_top), brand_txt, font=f_brand, fill=tema["text_rgb"])
    draw.line([(pad_x, y_top + 56), (w - pad_x, y_top + 56)], fill=tema["border_rgb"], width=2)

    # Palco branco grande do produto
    box_x, box_y, box_w, box_h = pad_x, 136, inner_w, 580
    draw.rounded_rectangle([box_x + 6, box_y + 10, box_x + box_w + 6, box_y + box_h + 10], radius=28, fill=(210, 219, 232))
    draw.rounded_rectangle([box_x, box_y, box_x + box_w, box_y + box_h], radius=28, fill=(255, 255, 255), outline=tema["border_rgb"], width=2)
    _colar_produto_no_palco(canvas, img_bytes, box_x, box_y, box_w, box_h, margem=56)

    # Selo oficial da loja (canto inferior esquerdo)
    f_store = _carregar_fonte(26, bold=True)
    sb = draw.textbbox((0, 0), tema["label"], font=f_store)
    sw, sh = (sb[2] - sb[0]) + 40, 50
    draw.rounded_rectangle([box_x + 24, box_y + box_h - sh - 24, box_x + 24 + sw, box_y + box_h - 24], radius=10, fill=tema["store_bg_rgb"])
    _desenhar_texto_centralizado_fit(
        draw, box_x + 24, box_y + box_h - sh - 24, sw, sh, tema["label"], tam_max=26, cor=tema["store_fg_rgb"], bold=True, pad_x=16, tam_min=18
    )

    # Carimbo de desconto (canto superior direito)
    if desconto >= 5:
        f_disc = _carregar_fonte(42, bold=True)
        txt_disc = f"-{desconto:.0f}% OFF"
        db = draw.textbbox((0, 0), txt_disc, font=f_disc)
        dw, dh = (db[2] - db[0]) + 42, 68
        dx, dy = box_x + box_w - dw - 24, box_y + 24
        draw.rounded_rectangle([dx, dy, dx + dw, dy + dh], radius=14, fill=(239, 68, 68))
        _desenhar_texto_centralizado_fit(
            draw, dx, dy, dw, dh, txt_disc, tam_max=42, cor=(255, 255, 255), bold=True, pad_x=16, tam_min=26
        )

    # Título em até 2 linhas com quebra real por pixels
    f_title = _carregar_fonte(42, bold=True)
    linhas_t = _quebrar_texto_por_px(draw, titulo, f_title, inner_w, max_linhas=2)
    y_curr = box_y + box_h + 32
    for ln in linhas_t:
        draw.text((pad_x, y_curr), ln, font=f_title, fill=tema["text_rgb"])
        tb_l = draw.textbbox((0, 0), ln, font=f_title)
        y_curr += (tb_l[3] - tb_l[1]) + 12

    # Painel de preço claro de alto contraste
    panel_y = max(y_curr + 16, 868)
    panel_h = 250
    draw.rounded_rectangle(
        [pad_x, panel_y, w - pad_x, panel_y + panel_h],
        radius=24,
        fill=(255, 255, 255),
        outline=tema["border_rgb"],
        width=2,
    )
    draw.rounded_rectangle([pad_x, panel_y, pad_x + 12, panel_y + panel_h], radius=6, fill=tema["store_bg_rgb"])

    inner_px = pad_x + 40
    ref_preco = float(preco_antigo or 0.0)
    if ref_preco <= preco_atual and media_hist > preco_atual:
        ref_preco = media_hist

    eco_card_ok, eco, _ = economia_eh_relevante(preco_atual, ref_preco)
    if eco_card_ok:
        f_old = _carregar_fonte(34, bold=True)
        txt_old = f"DE {_formatar_brl(ref_preco)}"
        ob = draw.textbbox((0, 0), txt_old, font=f_old)
        ow, oh = ob[2] - ob[0], ob[3] - ob[1]
        oy = panel_y + 30
        draw.text((inner_px, oy), txt_old, font=f_old, fill=tema["muted_rgb"])
        draw.line([(inner_px - 6, oy + oh // 2 + 3), (inner_px + ow + 6, oy + oh // 2 + 3)], fill=(239, 68, 68), width=5)

        txt_sav = f"ECONOMIZE {_formatar_brl(eco)}"
        max_sav_txt_w = max(120, (w - pad_x - 32) - (inner_px + ow + 24) - 32)
        f_sav, sav_tw, _ = _ajustar_fonte_para_largura(draw, txt_sav, tam_max=24, max_width=max_sav_txt_w, bold=True, tam_min=16)
        ew, eh = sav_tw + 32, 44
        ex = w - pad_x - 32 - ew
        ey = panel_y + 24
        draw.rounded_rectangle([ex, ey, ex + ew, ey + eh], radius=10, fill=tema["savings_bg_rgb"], outline=tema["savings_fg_rgb"], width=2)
        _desenhar_texto_centralizado_fit(
            draw, ex, ey, ew, eh, txt_sav, tam_max=24, cor=tema["savings_fg_rgb"], bold=True, pad_x=14, tam_min=16
        )

    txt_preco_main = _formatar_brl(preco_atual)
    f_price, _, _ = _ajustar_fonte_para_largura(draw, txt_preco_main, tam_max=104, max_width=inner_w - 80, bold=True, tam_min=64)
    y_price = panel_y + (98 if eco_card_ok else 68)
    draw.text((inner_px, y_price), txt_preco_main, font=f_price, fill=tema["price_rgb"])

    # Rodapé editorial com CTA limpo e auto-fit garantido (sem vazamento em Arial ou DejaVuSans-Bold)
    y_cta = panel_y + panel_h + 36
    draw.rounded_rectangle([pad_x, y_cta, w - pad_x, y_cta + 86], radius=18, fill=tema["cta_bg_rgb"])
    _desenhar_texto_centralizado_fit(
        draw,
        pad_x,
        y_cta,
        inner_w,
        86,
        "LINKS OFICIAIS NA BIO  •  @GAMESTORE.AFILIADO",
        tam_max=30,
        cor=tema["cta_fg_rgb"],
        bold=True,
        pad_x=32,
        tam_min=18,
    )

    f_foot = _carregar_fonte(23, bold=True)
    draw.text((pad_x, h - 56), "@PROMOSGEEKTECH", font=f_foot, fill=tema["muted_rgb"])
    txt_dir = "ARRASTE PARA O PRÓXIMO →" if indice < total else "VER LINK NA BIO →"
    fb = draw.textbbox((0, 0), txt_dir, font=f_foot)
    draw.text((w - pad_x - (fb[2] - fb[0]), h - 56), txt_dir, font=f_foot, fill=tema["price_rgb"])

    canvas.save(arquivo_saida, format="JPEG", quality=93)
    logging.info(f"🎨 Slide Light Editorial 4:5 gerado: {arquivo_saida}")
    return arquivo_saida


def gerar_carrossel_radar_dia(itens_ofertas, data_label=None, output_dir=None):
    """
    Gera o Carrossel Light Editorial 4:5 (1080x1350) 'RADAR 180D • TOP 3 ACHADOS':
      - Slide 1: Capa clara com mosaico dos 3 produtos, badges de loja e maior economia
      - Slides 2..4: 1 slide detalhado Light Editorial por oferta
      - Slide 5: Fechamento CTA (Link na Bio + @promosgeektech + horários 10h/15h/20h)
    Retorna lista de caminhos JPEG gerados (ou lista vazia se menos de 2 ofertas válidas).
    """
    if not PILLOW_OK:
        return []
    itens = list(itens_ofertas or [])[:3]
    if len(itens) < 2:
        return []

    alvo_dir = output_dir or os.path.join(OUTPUT_DIR, "carrossel_radar")
    os.makedirs(alvo_dir, exist_ok=True)
    w, h = 1080, 1350

    from datetime import datetime, timedelta, timezone
    if not data_label:
        dt_brt = datetime.now(timezone(timedelta(hours=-3)))
        data_label = dt_brt.strftime("%d/%m")

    # --- SLIDE 1: CAPA LIGHT EDITORIAL ---
    capa_path = os.path.join(alvo_dir, "slide_01_capa.jpg")
    canvas = _desenhar_gradiente_vertical(w, h, (248, 250, 252), (233, 240, 250))
    draw = ImageDraw.Draw(canvas)
    for gx in range(0, w, 54):
        draw.line([(gx, 0), (gx, h)], fill=(224, 232, 242), width=1)
    for gy in range(0, h, 54):
        draw.line([(0, gy), (w, gy)], fill=(224, 232, 242), width=1)

    # Barra tricolor superior (ML Amarelo + Magalu Azul + Amazon Laranja)
    terco = w // 3
    draw.rectangle([0, 0, terco, 18], fill=(255, 230, 0))
    draw.rectangle([terco, 0, terco * 2, 18], fill=(0, 134, 255))
    draw.rectangle([terco * 2, 0, w, 18], fill=(255, 153, 0))

    pad_x = 68
    inner_w_capa = w - pad_x * 2
    # Selo superior
    f_pill = _carregar_fonte(26, bold=True)
    pill_txt = f"RADAR 180D  •  ED. {data_label}"
    pb = draw.textbbox((0, 0), pill_txt, font=f_pill)
    pw = (pb[2] - pb[0]) + 46
    draw.rounded_rectangle([pad_x, 66, pad_x + pw, 122], radius=14, fill=(11, 14, 20))
    _desenhar_texto_centralizado_fit(
        draw, pad_x, 66, pw, 56, pill_txt, tam_max=26, cor=(217, 255, 0), bold=True, pad_x=18, tam_min=18
    )

    f_sub = _carregar_fonte(26, bold=True)
    sub_r = "GAMESTORE"
    sb_r = draw.textbbox((0, 0), sub_r, font=f_sub)
    draw.text((w - pad_x - (sb_r[2] - sb_r[0]), 82), sub_r, font=f_sub, fill=(71, 85, 105))

    # Manchete grande de alto impacto (cropped safely inside 3:4 grid!)
    f_h1 = _carregar_fonte(82, bold=True)
    draw.text((pad_x, 156), "TOP 3 ACHADOS", font=f_h1, fill=(11, 14, 20))
    draw.text((pad_x, 246), "GAMER & TECH", font=f_h1, fill=(0, 82, 204))
    lead_txt = "Conferidos contra 180 dias de preço — zero metade do dobro."
    f_lead, _, _ = _ajustar_fonte_para_largura(draw, lead_txt, tam_max=32, max_width=inner_w_capa, bold=False, tam_min=20)
    draw.text((pad_x, 348), lead_txt, font=f_lead, fill=(71, 85, 105))

    # Mosaico dos 3 produtos em cards brancos lado a lado
    gap = 24
    col_w = (w - pad_x * 2 - gap * (len(itens) - 1)) // len(itens)
    card_y = 430
    card_h = 540
    maior_eco = 0.0

    for idx_i, item in enumerate(itens):
        op, img_b, preco_ant = item[0], item[1], item[2]
        tema_i = _resolver_tema_loja(op, variante="light")
        preco_a = float(op.get("preco_atual", 0.0) or 0.0)
        ref_p = float(preco_ant or 0.0)
        if ref_p <= preco_a:
            ref_p = float(op.get("preco_medio_historico") or 0.0)
        eco_capa_ok, eco_capa_val, _ = economia_eh_relevante(preco_a, ref_p)
        if eco_capa_ok:
            maior_eco = max(maior_eco, eco_capa_val)

        cx = pad_x + idx_i * (col_w + gap)
        draw.rounded_rectangle([cx + 4, card_y + 8, cx + col_w + 4, card_y + card_h + 8], radius=24, fill=(208, 218, 232))
        draw.rounded_rectangle([cx, card_y, cx + col_w, card_y + card_h], radius=24, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
        draw.rounded_rectangle([cx, card_y, cx + col_w, card_y + 14], radius=8, fill=tema_i["store_bg_rgb"])

        _colar_produto_no_palco(canvas, img_b, cx + 12, card_y + 34, col_w - 24, 300, margem=18)

        # Nome curto + Preço (quebra e auto-fit em pixels para nunca vazar no mini-card)
        f_nm = _carregar_fonte(24, bold=True)
        nm_raw = (op.get("copy_venda", {}).get("titulo") or op.get("nome_produto") or "Oferta").strip()
        linhas_nm = _quebrar_texto_por_px(draw, nm_raw, f_nm, col_w - 36, max_linhas=2)
        yn = card_y + 350
        for l_nm in linhas_nm:
            draw.text((cx + 18, yn), l_nm, font=f_nm, fill=(15, 23, 42))
            yn += 30

        txt_pr_mini = _formatar_brl(preco_a)
        f_pr, _, _ = _ajustar_fonte_para_largura(draw, txt_pr_mini, tam_max=36, max_width=col_w - 36, bold=True, tam_min=22)
        draw.text((cx + 18, card_y + 428), txt_pr_mini, font=f_pr, fill=tema_i["price_rgb"])

        # Mini pill da loja
        f_ms = _carregar_fonte(18, bold=True)
        lbl_curto = tema_i["loja"].upper()
        msb = draw.textbbox((0, 0), lbl_curto, font=f_ms)
        msw = min(col_w - 36, (msb[2] - msb[0]) + 22)
        draw.rounded_rectangle([cx + 18, card_y + card_h - 46, cx + 18 + msw, card_y + card_h - 14], radius=8, fill=tema_i["store_bg_rgb"])
        _desenhar_texto_centralizado_fit(
            draw, cx + 18, card_y + card_h - 46, msw, 32, lbl_curto, tam_max=18, cor=tema_i["store_fg_rgb"], bold=True, pad_x=8, tam_min=12
        )

    # Barra inferior de destaque + chamada de arraste (com auto-fit garantido)
    y_bar = 1028
    draw.rounded_rectangle([pad_x, y_bar, w - pad_x, y_bar + 122], radius=22, fill=(11, 14, 20))
    txt_bar = (
        f"ATÉ {_formatar_brl(maior_eco)} DE ECONOMIA REAL HOJE"
        if maior_eco >= 20
        else "OFERTAS VERIFICADAS EM 3 LOJAS OFICIAIS"
    )
    _desenhar_texto_centralizado_fit(
        draw, pad_x, y_bar + 12, inner_w_capa, 54, txt_bar, tam_max=38, cor=(217, 255, 0), bold=True, pad_x=32, tam_min=20
    )
    _desenhar_texto_centralizado_fit(
        draw, pad_x, y_bar + 68, inner_w_capa, 42, "ARRASTE PARA VER OS DETALHES  →", tam_max=26, cor=(245, 247, 250), bold=True, pad_x=32, tam_min=18
    )

    f_ft = _carregar_fonte(24, bold=True)
    draw.text((pad_x, h - 72), "MERCADO LIVRE  •  MAGALU  •  AMAZON BR", font=f_ft, fill=(71, 85, 105))
    ft_r = "@PROMOSGEEKTECH"
    frb = draw.textbbox((0, 0), ft_r, font=f_ft)
    draw.text((w - pad_x - (frb[2] - frb[0]), h - 72), ft_r, font=f_ft, fill=(0, 82, 204))
    canvas.save(capa_path, format="JPEG", quality=93)

    slides = [capa_path]

    # --- SLIDES 2..4: OFERTAS INDIVIDUAIS ---
    for idx_o, item in enumerate(itens, start=1):
        op, img_b, preco_ant = item[0], item[1], item[2]
        s_path = os.path.join(alvo_dir, f"slide_{idx_o + 1:02d}_oferta.jpg")
        gerado = gerar_card_oferta_4x5_light(
            op, img_bytes=img_b, preco_antigo=preco_ant, indice=idx_o, total=len(itens), arquivo_saida=s_path
        )
        if gerado:
            slides.append(gerado)

    # --- SLIDE FINAL: CTA + CONVERSÃO TELEGRAM ---
    cta_path = os.path.join(alvo_dir, f"slide_{len(itens) + 2:02d}_cta.jpg")
    c_end = _desenhar_gradiente_vertical(w, h, (11, 20, 42), (7, 36, 68))
    d_end = ImageDraw.Draw(c_end)
    for gx in range(0, w, 54):
        d_end.line([(gx, 0), (gx, h)], fill=(18, 36, 68), width=1)
    for gy in range(0, h, 54):
        d_end.line([(0, gy), (w, gy)], fill=(18, 36, 68), width=1)
    d_end.rectangle([0, 0, w, 16], fill=(217, 255, 0))

    f_e_tag = _carregar_fonte(28, bold=True)
    _centralizar_texto(d_end, 160, "GAMESTORE  //  RADAR 180D", f_e_tag, (56, 189, 248), largura=w)
    f_e_h1 = _carregar_fonte(76, bold=True)
    _centralizar_texto(d_end, 250, "QUER OS LINKS", f_e_h1, (255, 255, 255), largura=w)
    _centralizar_texto(d_end, 340, "ANTES DE ACABAR?", f_e_h1, (217, 255, 0), largura=w)

    # 3 cartões de benefício (quebra real por pixels)
    beneficios = [
        ("1. LINK NA BIO", "Acesse @gamestore.afiliado e clique no Link na Bio para ir direto às vitrines oficiais."),
        ("2. TELEGRAM VIP", "Entre grátis em @promosgeektech: Top 10 achados às 10h, 15h e 20h BRT."),
        ("3. ZERO METADE DO DOBRO", "Todo item é comparado com a mediana dos últimos 180 dias antes de sair."),
    ]
    yb = 500
    f_bt = _carregar_fonte(34, bold=True)
    f_bd = _carregar_fonte(26, bold=False)
    for tit_b, desc_b in beneficios:
        d_end.rounded_rectangle([pad_x, yb, w - pad_x, yb + 168], radius=22, fill=(16, 33, 62), outline=(56, 189, 248), width=2)
        d_end.text((pad_x + 34, yb + 24), tit_b, font=f_bt, fill=(217, 255, 0))
        yd = yb + 74
        for l_d in _quebrar_texto_por_px(d_end, desc_b, f_bd, inner_w_capa - 68, max_linhas=2):
            d_end.text((pad_x + 34, yd), l_d, font=f_bd, fill=(226, 232, 240))
            yd += 36
        yb += 196

    d_end.rounded_rectangle([pad_x, 1126, w - pad_x, 1230], radius=20, fill=(217, 255, 0))
    _desenhar_texto_centralizado_fit(
        d_end,
        pad_x,
        1126,
        inner_w_capa,
        104,
        "SALVE E COMPARTILHE COM QUEM MONTA PC",
        tam_max=34,
        cor=(11, 14, 20),
        bold=True,
        pad_x=32,
        tam_min=18,
    )
    c_end.save(cta_path, format="JPEG", quality=93)
    slides.append(cta_path)

    logging.info(f"🎠 Carrossel Light Editorial 4:5 gerado ({len(slides)} slides) em {alvo_dir}")
    return slides


def gerar_capas_destaques_perfil(output_dir=None):
    """
    Gera 4 capas 9:16 (1080x1920) com ícone geométrico centralizado no círculo de destaque
    do perfil do Instagram: Radar 180D, Telegram VIP, Lojas Oficiais e Horários.
    """
    if not PILLOW_OK:
        return []
    alvo_dir = output_dir or os.path.join(OUTPUT_DIR, "destaques_ig")
    os.makedirs(alvo_dir, exist_ok=True)

    especs = [
        ("destaque_01_radar_180d.jpg", "RADAR", "180D", (7, 31, 24), (15, 68, 52), (217, 255, 0)),
        ("destaque_02_telegram_vip.jpg", "TELEGRAM", "VIP", (7, 33, 76), (14, 65, 138), (56, 189, 248)),
        ("destaque_03_lojas_oficiais.jpg", "LOJAS", "OFICIAIS", (30, 22, 18), (64, 38, 18), (255, 153, 0)),
        ("destaque_04_horarios.jpg", "10H • 15H", "20H BRT", (14, 26, 56), (28, 48, 98), (255, 230, 0)),
    ]
    gerados = []
    for nome_arq, l1, l2, c_top, c_bot, c_acc in especs:
        canvas = _desenhar_gradiente_vertical(WIDTH, HEIGHT, c_top, c_bot)
        draw = ImageDraw.Draw(canvas)
        cx, cy, r_ext = WIDTH // 2, HEIGHT // 2, 340
        # Anel luminoso concêntrico centralizado (enquadramento perfeito no avatar circular de Destaque)
        draw.ellipse([cx - r_ext, cy - r_ext, cx + r_ext, cy + r_ext], outline=c_acc, width=18)
        draw.ellipse([cx - r_ext + 36, cy - r_ext + 36, cx + r_ext - 36, cy + r_ext - 36], fill=(10, 14, 24), outline=(255, 255, 255), width=4)

        f1 = _carregar_fonte(88 if len(l1) <= 8 else 72, bold=True)
        f2 = _carregar_fonte(102 if len(l2) <= 6 else 78, bold=True)
        _centralizar_texto(draw, cy - 110, l1, f1, (245, 247, 250), largura=WIDTH)
        _centralizar_texto(draw, cy + 4, l2, f2, c_acc, largura=WIDTH)

        out_p = os.path.join(alvo_dir, nome_arq)
        canvas.save(out_p, format="JPEG", quality=94)
        gerados.append(out_p)
    logging.info(f"✨ {len(gerados)} capas de Destaques do Instagram geradas em {alvo_dir}")
    return gerados
