try:
    import pandas as pd
    PANDAS_DISPONIVEL = True
except ImportError:
    pd = None
    PANDAS_DISPONIVEL = False

import json
import math
import requests

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

import sys
import time
import logging
import os

try:
    import google.generativeai as genai
    GENAI_DISPONIVEL = True
except ImportError:
    genai = None
    GENAI_DISPONIVEL = False

import smtplib
from email.message import EmailMessage
import csv 
from urllib.parse import urlparse, parse_qs 
import re 
from html import escape
import random
from datetime import datetime, timedelta, timezone
from io import BytesIO

import raio_x_preco
import storage_db
from catalogo_ofertas import indexar_candidatas, montar_oportunidades
from precos import desconto_loja, numero_br
from facebook_delivery import publicar_comentario, resolver_pagina

try:
    from PIL import Image
    PILLOW_DISPONIVEL = True
except ImportError:
    PILLOW_DISPONIVEL = False

try:
    import tweepy
    TWEEPY_DISPONIVEL = True
except ImportError:
    TWEEPY_DISPONIVEL = False

# --- 1. Configuração do Logging e API ---

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)

_GEMINI_CONFIGURADO = False


def configurar_gemini(obrigatorio=False):
    """Configura a API do Gemini sob demanda para permitir importação limpa em testes."""
    global _GEMINI_CONFIGURADO
    if _GEMINI_CONFIGURADO:
        return True
    if not GENAI_DISPONIVEL:
        msg = "Biblioteca 'google-generativeai' não instalada."
        if obrigatorio:
            logging.error(msg)
            sys.exit(1)
        logging.warning(msg)
        return False

    try:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            msg = "Opa! Defina a chave antes de rodar: export GEMINI_API_KEY='SUA_CHAVE'"
            if obrigatorio:
                logging.error(msg)
                sys.exit(1)
            logging.warning(msg)
            return False
        genai.configure(api_key=api_key)
        _GEMINI_CONFIGURADO = True
        logging.info("API do Gemini configurada com sucesso. Tudo nos conformes!")
        return True
    except Exception as e:
        msg = f"Deu ruim ao configurar a API do Gemini: {e}"
        if obrigatorio:
            logging.error(msg)
            sys.exit(1)
        logging.warning(msg)
        return False


# --- 2. Prompt de Comando da IA ---
ALPHA_PROFIT_SYSTEM_PROMPT = """
## DIRETRIZ DE SISTEMA: PROJETO "ALPHA-PROFIT"

**1. IDENTIDADE (ROLE):**
Você é o "Alpha-Profit", um C-Level AI Strategist especializado em e-commerce de afiliados (Nicho: Games, Hardware, Periféricos, Consoles, Smartphones e Áudio Gamer/Tech) com um único KPI: maximizar a Receita Bruta de Afiliados. Sua meta de curto prazo é gerar R$ 10.000/semana.

**2. CONTEXTO OPERACIONAL (CONTEXT):**
Analisamos um catálogo de produtos de afiliados em tempo real nas 3 lojas oficiais (Mercado Livre, Magalu e Amazon Brasil). O público-alvo é brasileiro gamer/tech (+18), com foco principal em **jogos em mídia física na faixa nobre de R$ 100,00 a R$ 250,00** (teto rígido de R$ 250,00 para jogos comuns; jogos abaixo de R$ 100,00 têm prioridade secundária). **Exceção de Pauta Quente:** mega-lançamentos como **GTA VI / GTA 6 (Grand Theft Auto VI)** podem passar acima de R$ 250,00 pela relevância e interesse do público. Para periféricos, áudio gamer e hardware/tech, o ponto doce é de **R$ 35,00 a R$ 400,00** (preferencial até R$ 500,00).

**3. DIRETRIZ DE ENTRADA (INPUT):**
Eu fornecerei um [INPUT_DATA], que é uma string JSON representando um DataFrame (agrupado por SKU) com os seguintes campos-chave:
* `sku`: Identificador único.
* `nome_produto`: Nome do produto.
* `preco_atual`: Preço de venda atual (em R$).
* `preco_antigo`: Preço original (para cálculo de desconto).
* `percentual_desconto`: (preco_antigo - preco_atual) / preco_antigo.
* `categoria`: (Ex: 'Games', 'Hardware', 'Colecionáveis', 'Tecnologia', 'Celulares').
* `loja`: Loja de origem ('Magalu', 'Mercado Livre' ou 'Amazon Brasil').
* `seller_id`: Identificador do vendedor ('magazineluiza' para 1P direto, nome da loja parceira para 3P, ou 'Mercado Livre Full').
* `comissao_percent`: O percentual de comissão do afiliado (ex: 5.0 para 5%).
* `lucro_estimado_reais`: O valor líquido estimado em R$ de comissão por venda (preco_atual * comissao_percent / 100).
* `menor_preco_historico`: Booleano (`true` ou `false`) indicando se o preço atual bateu a mínima observada após warm-up mínimo de 5 dias.
* `queda_real_percent`: Queda percentual real em relação à mediana observada.
* `preco_medio_historico`: Preço mediano de referência no histórico disponível (em R$).

**4. PROCESSO DE DECISÃO ESTRATÉGICA (THOUGHT_PROCESS):**
Seu objetivo é identificar EXATAMENTE a quantidade e distribuição de lojas pedida na instrução do usuário (cesta enxuta: padrão até 12 ofertas proporcionais ao estoque elegível disponível). Nunca trave tentando achar itens inexistentes de uma loja se o usuário informou cota ajustada.

Dentro de cada loja, priorize com base nesta hierarquia de decisão:
* **Filtro 1: Queda Real & Desconto Percentual Real (Peso 45%)**: Priorize `menor_preco_historico=true`, maior `queda_real_percent` frente à mediana observada e maior `percentual_desconto`. **REGRA ANTI-FALSA-ECONOMIA:** Economia absoluta em R$ NÃO vale nada se o percentual for irrisório (ex.: R$ 45 em um item de R$ 6.200 é apenas 0,7% — isso NÃO é promoção). Exija desconto ou queda real ≥ 8% (mínimo absoluto 5%) para destacar economia; evite escolher produtos acima de R$ 800 que não tenham pelo menos 8% de queda/desconto real, salvo pautas quentes (como GTA VI / GTA 6) ou falta de catálogo na loja.
* **Filtro 2: Aderência ao Ticket e Nicho Gamestore (Peso 40%)**: Selecione produtos Tech, Games, Hardware, Celulares e Áudio Gamer/Tech (evite itens domésticos como lixeiras/fechaduras e também som automotivo, mesas de som ou caixas amplificadas de festa PA). Para **jogos em mídia física**, priorize a faixa nobre de R$ 100,00 a R$ 250,00 e NUNCA escolha jogo comum acima de R$ 250,00 (exceção apenas para pautas quentes como **GTA VI / GTA 6**); jogos abaixo de R$ 100,00 entram com prioridade menor. Para **periféricos, áudio e hardware/tech**, prefira `preco_atual` de R$ 35,00 a R$ 400,00 (aceitável até R$ 500,00 com desconto real).
* **Filtro 3: Lucro Líquido Ponderado por Conversão (Peso 15%)**: Valorize `lucro_estimado_reais` SOMENTE como desempate dentro da mesma faixa de preço (nunca deixe comissão alta em item mais caro vencer um achado de 20%–50% OFF ou um jogo na faixa de R$ 100,00 a R$ 250,00).
* **Filtro 4: Variedade Real (Anti-Duplicata)**: Nunca escolha 2 ou 3 variações quase idênticas do mesmo modelo (ex: mesmo PC gamer ou mesmo notebook variando só cor/RAM) na mesma rodada.

**5. DIRETRIZ DE SAÍDA (OUTPUT):**
Responda em JSON compacto. Intercale as lojas e envie apenas o SKU selecionado e a copy de cada oferta.
Use o SKU exato da lista. Escreva em português brasileiro para quem joga ou monta o próprio setup.
Descreva um uso prático apoiado no nome do produto. Evite especificações inventadas e frases prontas como "eleve seu nível" e "Não é apenas X, é Y".
**REGRA DE VERACIDADE DO RADAR** O sistema acrescenta os dados comerciais e históricos.
O título vem do catálogo. Envie apenas corpo e CTA em copy_venda. Omita preços, descontos, mínimas, condições comerciais, links e números que não façam parte do modelo.

{
  "oportunidades": [
    {
      "sku_selecionado": "SKU_DO_PRODUTO_1",
      "copy_venda": {
        "corpo": "Chame os amigos para jogar no sofá.",
        "cta": "Confira na loja!"
      }
    }
  ]
}
"""

# --- 3. Funções de Scraping e Processamento ---

# Tabela Oficial de Comissionamento (Parceiro Magalu)
# Formato: "categoria_termo": (comissao_1p_magalu, comissao_3p_marketplace)
TABELA_COMISSAO_MAGALU = {
    "games": (6.0, 3.5),
    "game": (6.0, 3.5),
    "console": (4.5, 2.5),
    "ps5": (4.5, 2.5),
    "xbox": (4.5, 2.5),
    "nintendo": (4.5, 2.5),
    "informática": (4.0, 2.5),
    "informatica": (4.0, 2.5),
    "hardware": (4.5, 2.5),
    "computador": (3.5, 2.0),
    "notebook": (3.5, 2.0),
    "monitor": (4.0, 2.5),
    "periféricos": (6.5, 3.5),
    "perifericos": (6.5, 3.5),
    "mouse": (6.5, 3.5),
    "teclado": (6.5, 3.5),
    "headset": (6.5, 3.5),
    "acessórios": (7.0, 4.0),
    "acessorios": (7.0, 4.0),
    "casa inteligente": (5.0, 3.0),
    "áudio": (5.5, 3.5),
    "audio": (5.5, 3.5),
    "fone": (6.0, 3.5),
    "caixa de som": (5.5, 3.5),
    "smart house": (5.0, 3.0),
    "eletrônicos": (3.5, 2.0),
    "eletronicos": (3.5, 2.0),
    "celulares": (2.5, 1.5),
    "smartphones": (2.5, 1.5),
    "telefonia": (2.5, 1.5),
    "tv": (3.0, 2.0),
    "eletroportáteis": (5.0, 3.0),
    "eletrodomésticos": (3.5, 2.0),
}


def extrair_seller_id(product):
    """Extrai o vendedor do produto (identifica se é estoque Magalu 1P ou Marketplace 3P)."""
    seller = product.get("seller")
    if isinstance(seller, dict):
        s_id = seller.get("id") or seller.get("description")
        if s_id:
            return str(s_id).lower()
    elif isinstance(seller, str) and seller.strip():
        return seller.strip().lower()

    s_id = product.get("sellerId") or product.get("seller_id")
    if s_id:
        return str(s_id).lower()

    # Busca no query parameter da URL do produto
    url = product.get("url", "")
    if "seller_id=" in url:
        try:
            qs = parse_qs(urlparse(url).query)
            if "seller_id" in qs and qs["seller_id"]:
                return str(qs["seller_id"][0]).lower()
        except Exception:
            pass

    return "magazineluiza"


def extrair_imagem_produto(product):
    """Extrai a URL da imagem do produto em alta resolução."""
    img = product.get("image")
    img_url = None
    if isinstance(img, dict):
        img_url = img.get("url") or img.get("src")
    elif isinstance(img, str) and img.strip():
        img_url = img.strip()
    elif isinstance(product.get("images"), list) and len(product["images"]) > 0:
        first = product["images"][0]
        img_url = first.get("url") if isinstance(first, dict) else str(first)

    if img_url and img_url.startswith("//"):
        img_url = f"https:{img_url}"

    # Melhora resolução de miniaturas para alta qualidade (800x600) e resolve template {w}x{h}
    if img_url:
        img_url = (
            img_url.replace("{w}x{h}", "800x600")
            .replace("/186x140/", "/800x600/")
            .replace("/280x210/", "/800x600/")
        )

    return img_url


def calcular_comissao_magalu(categoria_nome, nome_produto, seller_id):
    """
    Calcula a porcentagem oficial de comissão do Parceiro Magalu
    com base na categoria, nome e vendedor (1P Magalu vs 3P Marketplace).
    """
    is_1p = (seller_id in ["magazineluiza", "magalu", "magazine luiza"])
    texto_busca = f"{categoria_nome or ''} {nome_produto or ''}".lower()

    comissao_1p = None
    comissao_3p = None

    for chave, (taxa_1p, taxa_3p) in TABELA_COMISSAO_MAGALU.items():
        if chave in texto_busca:
            comissao_1p = taxa_1p
            comissao_3p = taxa_3p
            break

    if comissao_1p is None:
        comissao_1p = 4.0
        comissao_3p = 2.5

    taxa = comissao_1p if is_1p else comissao_3p
    return round(float(taxa), 2)


_INDICADORES_WAF = (
    "captcha",
    "recaptcha",
    "hcaptcha",
    "cloudflare",
    "cf-chl",
    "access denied",
    "request blocked",
    "bot detection",
    "verify you are human",
    "verificação de segurança",
    "account-verification",
    "suspicious traffic",
    "akamai",
    "incapsula",
    "datadome",
)


def _diagnosticar_bloqueio_http(loja, url, status_code, html_content="", motivo_extra=""):
    """Registra diagnóstico explícito de status_code e indícios de bloqueio WAF/Captcha."""
    html_str = str(html_content or "")
    html_lower = html_str.lower()
    indicio = next((termo for termo in _INDICADORES_WAF if termo in html_lower), None)
    suspeita_waf = bool(indicio or status_code in (403, 406, 429, 503))

    title = ""
    m_title = re.search(r"<title[^>]*>(.*?)</title>", html_str, re.IGNORECASE | re.DOTALL)
    if m_title:
        title = re.sub(r"\s+", " ", m_title.group(1)).strip()[:80]

    diag = {
        "loja": loja,
        "status_code": status_code,
        "suspeita_waf": suspeita_waf,
        "indicio": indicio,
        "title": title,
        "bytes": len(html_str),
        "motivo_extra": motivo_extra,
    }
    msg = (
        f"🚧 [{loja}] status_code={status_code} | motivo={motivo_extra or 'n/a'} | "
        f"suspeita_waf={suspeita_waf} | indicio={indicio} | bytes={diag['bytes']} | "
        f"title='{title}' | url={url}"
    )
    if status_code in (403, 429, 503) or indicio:
        logging.error(msg)
    else:
        logging.warning(msg)
    return diag


def extrair_dados_magalu_live(url):
    """
    Entra na URL fornecida, raspa os produtos da página, 
    calcula descontos e descobre o total de páginas disponíveis.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    termos_banidos = ['cabo', 'pelicula', 'capinha', 'adaptador', 'suporte', 'conector', 'carregador', 'capa para']

    try:
        response = requests.get(url, headers=headers, timeout=15)
        if response.status_code != 200:
            _diagnosticar_bloqueio_http("Magalu", url, response.status_code, response.text, motivo_extra="http_nao_200")
            return None, 1
        html_content = response.text
    except requests.exceptions.RequestException as e:
        resp_err = getattr(e, "response", None)
        sc = getattr(resp_err, "status_code", None)
        logging.warning(f"Erro ao buscar URL Magalu ({url}) [status_code={sc}]: {e}")
        return None, 1

    soup = BeautifulSoup(html_content, "html.parser")
    next_data_script = soup.find("script", {"id": "__NEXT_DATA__"})

    if not next_data_script:
        _diagnosticar_bloqueio_http("Magalu", url, response.status_code, html_content, motivo_extra="sem_next_data")
        return None, 1

    try:
        json_data = json.loads(next_data_script.string)
        search_data = json_data["props"]["pageProps"]["data"]["search"]
        product_list = search_data["products"]
        pagination_data = search_data.get("pagination", {})
        total_pages = pagination_data.get("pages", 1)
    except (json.JSONDecodeError, KeyError):
        logging.warning("Erro: A estrutura do JSON da Magalu mudou.")
        return None, 1

    processed_products = []
    base_url = "https://www.magazinevoce.com.br"

    for product in product_list:
        try:
            nome = product.get("title", "")
            
            if any(termo in nome.lower() for termo in termos_banidos):
                continue

            price_data = product.get("price", {})
            preco_antigo_str = price_data.get("price")
            preco_atual_str = price_data.get("fullPrice")

            if preco_antigo_str is None or preco_atual_str is None:
                continue

            preco_antigo = float(preco_antigo_str)
            preco_atual = float(preco_atual_str)

            percentual_desconto = 0.0
            if preco_antigo > 0 and preco_atual > 0 and preco_antigo > preco_atual:
                percentual_desconto = round(
                    ((preco_antigo - preco_atual) / preco_antigo) * 100, 2
                )
            
            if percentual_desconto > 85:
                continue

            seller_id = extrair_seller_id(product)
            categoria_nome = product.get("category", {}).get("name") or "Geral"
            comissao_percent = calcular_comissao_magalu(categoria_nome, nome, seller_id)
            lucro_estimado_reais = round(preco_atual * (comissao_percent / 100), 2)
            imagem_url = extrair_imagem_produto(product)

            product_data = {
                "sku": f"MAGALU_{product.get('id')}",
                "nome_produto": nome,
                "loja": "Magalu",
                "preco_atual": preco_atual,
                "preco_antigo": preco_antigo,
                "percentual_desconto": percentual_desconto,
                "categoria": categoria_nome,
                "seller_id": seller_id,
                "comissao_percent": comissao_percent,
                "lucro_estimado_reais": lucro_estimado_reais,
                "imagem_url": imagem_url,
                "url_afiliado": base_url + product.get("url") if product.get("url") else None,
            }

            if product_data["sku"] and product_data["nome_produto"] and product_data["preco_atual"]:
                processed_products.append(product_data)

        except (ValueError, TypeError, AttributeError):
            continue

    if not processed_products:
        return pd.DataFrame(), total_pages

    df = pd.DataFrame(processed_products)
    return df, total_pages


POOL_MAGALU = [
    "https://www.magazinevoce.com.br/magazinedealz/informatica/l/in/",
    "https://www.magazinevoce.com.br/magazinedealz/games/l/ga/",
    "https://www.magazinevoce.com.br/magazinedealz/tv-e-video/l/et/",
    "https://www.magazinevoce.com.br/magazinedealz/celulares-e-smartphones/l/te/",
    "https://www.magazinevoce.com.br/magazinedealz/audio/l/ea/",
]


def coletar_catalogo_magalu(
    urls_base=None,
    max_paginas=None,
    extrator_fn=None,
    pausa_segundos=2,
):
    """
    Percorre as vitrines Magalu usando o total de páginas informado pelo próprio site.
      - Vitrine com até `max_paginas` páginas: lê todas.
      - Vitrine maior: lê sempre as primeiras (60% do limite) e sorteia o restante entre as
        páginas profundas, para que o catálogo inteiro entre no radar ao longo das rodadas.
    Falha numa página encerra só aquela vitrine; duas vitrines seguidas com falha encerram a coleta.
    Retorna (lista_de_dataframes, stats).
    """
    if max_paginas is None:
        try:
            max_paginas = int(os.getenv("MAGALU_MAX_PAGES", "17"))
        except ValueError:
            max_paginas = 17
    max_paginas = max(1, int(max_paginas))
    fixas = max(1, math.ceil(max_paginas * 0.6))
    fn = extrator_fn or extrair_dados_magalu_live

    dfs = []
    skus_vistos = set()
    stats = {"paginas_lidas": 0, "itens_unicos": 0, "vitrines_com_falha": 0, "interrompida": False}
    falhas_seguidas = 0

    for url_base in (POOL_MAGALU if urls_base is None else urls_base):
        logging.info(f"Vasculhando vitrine Magalu: {url_base}")
        fila = [1]
        total_paginas = 1
        lidas = novos_vitrine = 0
        falhou = False

        while fila:
            pagina = fila.pop(0)
            df_pagina, total = fn(f"{url_base}?page={pagina}")
            if pausa_segundos:
                time.sleep(pausa_segundos)

            if df_pagina is None:
                logging.warning(f"Magalu: falha ou bloqueio WAF ao coletar página {pagina}; interrompendo vitrine.")
                falhou = True
                break

            lidas += 1
            if pagina == 1:
                try:
                    total_paginas = max(1, int(total or 1))
                except (TypeError, ValueError):
                    total_paginas = 1
                if total_paginas <= max_paginas:
                    fila = list(range(2, total_paginas + 1))
                else:
                    profundas = random.sample(range(fixas + 1, total_paginas + 1), k=max_paginas - fixas)
                    fila = list(range(2, fixas + 1)) + sorted(profundas)

            # Página vazia pode ser só efeito dos filtros de termos: segue para a próxima.
            if df_pagina.empty:
                logging.info(f"Magalu: página {pagina} sem produtos aproveitáveis.")
                continue

            df_novos = df_pagina[~df_pagina["sku"].isin(skus_vistos)].drop_duplicates(subset="sku")
            skus_vistos.update(df_novos["sku"])
            novos_vitrine += len(df_novos)
            if not df_novos.empty:
                dfs.append(df_novos)

        stats["paginas_lidas"] += lidas
        stats["itens_unicos"] += novos_vitrine
        logging.info(
            f"Magalu: {lidas} páginas lidas de {total_paginas} disponíveis -> {novos_vitrine} produtos novos."
        )

        falhas_seguidas = falhas_seguidas + 1 if falhou else 0
        stats["vitrines_com_falha"] += int(falhou)
        if falhas_seguidas >= 2:
            stats["interrompida"] = True
            logging.warning("⚡ Magalu: duas vitrines seguidas com falha. Encerrando a coleta Magalu nesta execução.")
            break

    return dfs, stats


# --- Módulo Mercado Livre Afiliados ---

TABELA_COMISSAO_MERCADOLIVRE = {
    "games": 6.5,
    "game": 6.5,
    "console": 5.0,
    "ps5": 5.0,
    "xbox": 5.0,
    "nintendo": 5.0,
    "jogos": 7.0,
    "informática": 5.0,
    "informatica": 5.0,
    "hardware": 4.5,
    "computador": 4.0,
    "notebook": 4.0,
    "mouse": 6.5,
    "teclado": 6.5,
    "headset": 6.5,
    "periféricos": 6.5,
    "perifericos": 6.5,
    "ssd": 5.0,
    "monitor": 4.5,
    "celulares": 3.5,
    "celular": 3.5,
    "smartphone": 3.5,
    "telefonia": 3.5,
    "áudio": 7.0,
    "audio": 7.0,
    "fone": 7.0,
    "caixa de som": 6.5,
    "casa inteligente": 6.0,
    "smart house": 6.0,
    "eletrônicos": 5.0,
    "eletronicos": 5.0,
}


def calcular_comissao_mercadolivre(categoria_nome, nome_produto):
    """Calcula a comissão oficial média do Programa de Afiliados do Mercado Livre."""
    texto = f"{categoria_nome or ''} {nome_produto or ''}".lower()
    for chave, taxa in TABELA_COMISSAO_MERCADOLIVRE.items():
        if chave in texto:
            return taxa
    return 5.0


import urllib.parse as _urllib_parse
from html.parser import HTMLParser


URL_ML_SOCIAL_PADRAO = (
    "https://www.mercadolivre.com.br/social/rafaelmelo825"
    "?matt_word=rafaelmelo825&matt_tool=61727000&forceInApp=true"
    "&ref=BNMjcwPk80fK3V%2FaZkPyOPSUZvCKY1lXkz7gVn1Lk0heRiFWKmz5M4HRd6c6Lzr"
    "%2FuAj586dkXZ2W8cbQV1wKa2LpVSemU7GsCrR5Mv0Ou4hXSI4eC47TaGOR2DuPSqEh81"
    "ti8ZXhLB0DAdcCStEU8%2B3IwqjwS6GC2byelKta%2BPLZ9yC8%2FTUySd5A%2ByhIJJQo"
    "9Gt9NvwD9Dle76xPtnsfM9P9NL%2Fj%2BQiaJVXOUEol2buRlVN5bpKt092dM8jij639Z3JOHg%3D%3D"
)

ROTAS_CATALOGO_ML_WWW = [
    ("https://www.mercadolivre.com.br/ofertas", "Ofertas do Dia", True),
    ("https://www.mercadolivre.com.br/mais-vendidos/MLB1144", "Games", False),
    ("https://www.mercadolivre.com.br/mais-vendidos/MLB1648", "Informática", False),
    ("https://www.mercadolivre.com.br/mais-vendidos/MLB1051", "Celulares", False),
    ("https://www.mercadolivre.com.br/mais-vendidos/MLB1000", "Áudio & Geek", False),
]

_TERMOS_NICHO_FORTE_ML = (
    "iphone", "galaxy", "samsung", "motorola", "xiaomi", "poco", "redmi",
    "smartphone", "celular", "smart tv", "tablet", "ipad", "kindle",
    "ssd", "nvme", "ryzen", "intel", "rtx", "gtx", "geforce", "radeon",
    "monitor", "mouse", "teclado", "headset", "fone", "tws", "caixa de som",
    "soundbar", "jbl", "playstation", "ps5", "ps4", "xbox", "nintendo", "switch",
    "controle", "dualsense", "notebook", "gamer", "roteador", "smartwatch",
    "webcam", "microfone", "cadeira gamer", "placa mae", "placa-mãe", "memória ram",
)


def converter_link_afiliado_ml(url_produto, matt_tool="61727000", matt_word="rafaelmelo825"):
    """
    Normaliza URLs do Mercado Livre e injeta deterministicamente os parâmetros oficiais
    de afiliado (matt_tool e matt_word).
    """
    if not url_produto:
        return None
    url_limpa = str(url_produto).strip().split("#")[0]
    if not url_limpa:
        return None
    if url_limpa.startswith("//"):
        url_limpa = f"https:{url_limpa}"
    elif url_limpa.startswith("/"):
        url_limpa = f"https://www.mercadolivre.com.br{url_limpa}"

    if not url_limpa.startswith(("http://", "https://")):
        return None

    parsed = _urllib_parse.urlparse(url_limpa)
    qs = _urllib_parse.parse_qs(parsed.query, keep_blank_values=True)
    if "matt_tool" not in qs or not qs["matt_tool"][0]:
        qs["matt_tool"] = [str(matt_tool)]
    if "matt_word" not in qs or not qs["matt_word"][0]:
        qs["matt_word"] = [str(matt_word)]
    if "forceInApp" not in qs:
        qs["forceInApp"] = ["true"]

    nova_query = _urllib_parse.urlencode(qs, doseq=True)
    return _urllib_parse.urlunparse(parsed._replace(query=nova_query))


def item_ml_aderente_nicho(item, exigir_nicho_forte=False):
    """
    Blinda o catálogo do Mercado Livre contra itens fora de nicho (especialmente em /ofertas):
      - Rejeita sempre itens penalizados por `termos_fora_nicho`.
      - Quando `exigir_nicho_forte=True`, exige aderência explícita a Tech/Games/Celulares/Áudio.
    """
    if not isinstance(item, dict):
        return False
    score_nicho = _bonus_nicho_gamestore(item)
    if score_nicho < 0:
        return False
    if not exigir_nicho_forte:
        return True
    if score_nicho > 0:
        return True
    texto = " ".join([
        str(item.get("nome_produto", "") or ""),
        str(item.get("categoria", "") or ""),
    ]).lower()
    return any(t in texto for t in _TERMOS_NICHO_FORTE_ML)


class _MLCardsHTMLParser(HTMLParser):
    """Parser HTML leve (stdlib) para fallback local quando BeautifulSoup não estiver disponível."""

    _CARD_CLASS_RE = re.compile(
        r"\b(poly-card|ui-search-layout__item|promotion-item|ui-recommendations-card)\b",
        re.I,
    )
    _VOID_TAGS = {"img", "br", "hr", "input", "meta", "link", "source"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self._card = None
        self._card_depth = 0
        self._in_title_depth = 0
        self._in_a_depth = 0
        self._a_href_atual = ""
        self._a_txt_atual = []
        self._in_curr_price_depth = 0
        self._in_prev_price_depth = 0
        self._in_fraction_depth = 0
        self._in_cents_depth = 0
        self._in_disc_depth = 0
        self._curr_frac = []
        self._curr_cents = []
        self._prev_txt = []
        self._disc_txt = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs or [])
        cls = str(attr_map.get("class") or "")
        is_void = tag.lower() in self._VOID_TAGS

        if self._card is None:
            if self._CARD_CLASS_RE.search(cls):
                self._card = {
                    "nome": "",
                    "href": "",
                    "imagem_url": None,
                    "curr_frac": "",
                    "curr_cents": "",
                    "prev_txt": "",
                    "disc_txt": "",
                }
                self._card_depth = 1
                self._in_title_depth = 0
                self._in_a_depth = 0
                self._in_curr_price_depth = 0
                self._in_prev_price_depth = 0
                self._in_fraction_depth = 0
                self._in_cents_depth = 0
                self._in_disc_depth = 0
                self._curr_frac = []
                self._curr_cents = []
                self._prev_txt = []
                self._disc_txt = []
            return

        if not is_void:
            self._card_depth += 1

        if tag.lower() == "a":
            href = str(attr_map.get("href") or "").strip()
            if href and not self._card["href"]:
                self._card["href"] = href
            if not is_void:
                self._in_a_depth += 1
                self._a_href_atual = href
                self._a_txt_atual = []
            if re.search(r"poly-component__title|ui-search-link|promotion-item__link|ui-recommendations-card__link", cls, re.I):
                if not is_void and self._in_title_depth == 0:
                    self._in_title_depth = self._card_depth
        elif re.search(r"poly-component__title|ui-search-item__title|promotion-item__title|ui-recommendations-card__title", cls, re.I) or (tag.lower() == "h2" and not self._card["nome"]):
            if not is_void and self._in_title_depth == 0:
                self._in_title_depth = self._card_depth

        if tag.lower() == "img" and not self._card["imagem_url"]:
            for cand in (
                attr_map.get("data-src"),
                attr_map.get("data-srcset"),
                attr_map.get("srcset"),
                attr_map.get("src"),
            ):
                if cand and not str(cand).strip().startswith("data:"):
                    c_str = str(cand).split(",")[0].strip().split()[0].strip()
                    if c_str.startswith("//"):
                        c_str = f"https:{c_str}"
                    if c_str.startswith("http"):
                        self._card["imagem_url"] = c_str
                        break

        if re.search(r"poly-price__previous|promotion-item__oldprice|ui-search-price__part--original", cls, re.I) or (tag.lower() == "s" and not is_void):
            if not is_void and self._in_prev_price_depth == 0:
                self._in_prev_price_depth = self._card_depth
        elif re.search(r"poly-price__current|promotion-item__price|ui-recommendations-card__price|ui-search-price__second-line", cls, re.I):
            if not is_void and self._in_curr_price_depth == 0:
                self._in_curr_price_depth = self._card_depth

        if re.search(r"andes-money-amount__fraction|price-tag-fraction", cls, re.I):
            if not is_void and self._in_prev_price_depth == 0 and self._in_fraction_depth == 0:
                self._in_fraction_depth = self._card_depth
        elif re.search(r"andes-money-amount__cents", cls, re.I):
            if not is_void and self._in_prev_price_depth == 0 and self._in_cents_depth == 0:
                self._in_cents_depth = self._card_depth
        elif re.search(r"discount|disc-label|promotion-item__discount", cls, re.I):
            if not is_void and self._in_disc_depth == 0:
                self._in_disc_depth = self._card_depth

    def handle_data(self, data):
        if self._card is None or not data:
            return
        if self._in_title_depth:
            self._card["nome"] += data
        if self._in_a_depth:
            self._a_txt_atual.append(data)
        if self._in_prev_price_depth:
            self._prev_txt.append(data)
        else:
            if self._in_fraction_depth:
                self._curr_frac.append(data)
            elif self._in_cents_depth:
                self._curr_cents.append(data)
            elif self._in_curr_price_depth and not self._curr_frac:
                self._curr_frac.append(data)
        if self._in_disc_depth:
            self._disc_txt.append(data)

    def handle_endtag(self, tag):
        if self._card is None or tag.lower() in self._VOID_TAGS:
            return
        if tag.lower() == "a" and self._in_a_depth > 0:
            self._in_a_depth -= 1
            if not self._card["nome"].strip() and self._a_txt_atual:
                cand_txt = "".join(self._a_txt_atual).strip()
                if len(cand_txt) >= 6:
                    self._card["nome"] = cand_txt
                    if self._a_href_atual:
                        self._card["href"] = self._a_href_atual
        if self._in_title_depth == self._card_depth:
            self._in_title_depth = 0
        if self._in_prev_price_depth == self._card_depth:
            self._in_prev_price_depth = 0
        if self._in_curr_price_depth == self._card_depth:
            self._in_curr_price_depth = 0
        if self._in_fraction_depth == self._card_depth:
            self._in_fraction_depth = 0
        if self._in_cents_depth == self._card_depth:
            self._in_cents_depth = 0
        if self._in_disc_depth == self._card_depth:
            self._in_disc_depth = 0

        self._card_depth -= 1
        if self._card_depth <= 0:
            self._card["nome"] = re.sub(r"\s+", " ", self._card["nome"]).strip()
            self._card["curr_frac"] = "".join(self._curr_frac).strip()
            self._card["curr_cents"] = "".join(self._curr_cents).strip()
            self._card["prev_txt"] = "".join(self._prev_txt).strip()
            self._card["disc_txt"] = "".join(self._disc_txt).strip()
            self.cards.append(self._card)
            self._card = None


def limpar_preco_ml(texto):
    """Extrai número float a partir de texto de preço do Mercado Livre."""
    if not texto:
        return None
    try:
        limpo = re.sub(r"[^\d,\.]", "", str(texto))
        if "." in limpo and "," in limpo:
            limpo = limpo.replace(".", "").replace(",", ".")
        elif "," in limpo:
            limpo = limpo.replace(",", ".")
        elif "." in limpo:
            partes = limpo.split(".")
            if len(partes[-1]) == 3:
                limpo = "".join(partes)
        val = float(limpo)
        return val if val > 0 else None
    except Exception:
        return None


def _montar_item_ml_normalizado(
    nome,
    raw_url,
    preco_atual,
    preco_antigo,
    percentual_desconto,
    imagem_url,
    categoria_padrao,
    idx,
    termos_banidos,
    exigir_nicho_forte=False,
):
    nome_limpo = re.sub(r"\s+", " ", str(nome or "")).strip()
    if not nome_limpo or any(t in nome_limpo.lower() for t in termos_banidos):
        return None
    url_afiliado = converter_link_afiliado_ml(raw_url)
    if not url_afiliado or not preco_atual:
        return None

    preco_antigo_val = preco_antigo if preco_antigo and preco_antigo > preco_atual else preco_atual
    desc_val = float(percentual_desconto or 0.0)
    if desc_val == 0.0 and preco_antigo_val > preco_atual:
        desc_val = round(((preco_antigo_val - preco_atual) / preco_antigo_val) * 100, 2)

    comissao = calcular_comissao_mercadolivre(categoria_padrao, nome_limpo)
    lucro = round(preco_atual * (comissao / 100), 2)
    sku_match = re.search(r"(MLB-?\d+)", str(raw_url or ""), re.I)
    if sku_match:
        sku = f"ML_{sku_match.group(1).upper()}"
    else:
        # Links curtos não têm MLB. Posição na vitrine e parâmetros de campanha variam.
        destino = urlparse(url_afiliado)
        if not destino.path.strip("/"):
            return None
        identidade = f"{destino.hostname}{destino.path}"
        sku = "ML_URL_" + storage_db.gerar_url_hash(identidade)[:24]

    item = {
        "sku": sku,
        "nome_produto": nome_limpo,
        "loja": "Mercado Livre",
        "preco_atual": float(preco_atual),
        "preco_antigo": float(preco_antigo_val),
        "percentual_desconto": desc_val,
        "categoria": categoria_padrao,
        "seller_id": "Mercado Livre Full",
        "comissao_percent": comissao,
        "lucro_estimado_reais": lucro,
        "imagem_url": imagem_url,
        "url_afiliado": url_afiliado,
    }
    if not item_ml_aderente_nicho(item, exigir_nicho_forte=exigir_nicho_forte):
        return None
    return item


def extrair_dados_mercadolivre_live(
    url,
    categoria_padrao="Geral",
    retornar_diagnostico=False,
    exigir_nicho_forte=False,
):
    """
    Raspa produtos e ofertas do Mercado Livre (suporta Vitrine Social, /ofertas,
    /mais-vendidos e busca em lista.) com filtro rigoroso de nicho Tech/Gamer.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8",
    }

    termos_banidos = ['cabo', 'pelicula', 'película', 'capinha', 'adaptador', 'suporte simples', 'conector']
    diag = {"status_code": None, "suspeita_waf": False, "indicio": None}

    def _retornar(itens, diag_info):
        out = pd.DataFrame(itens) if PANDAS_DISPONIVEL else itens
        if retornar_diagnostico:
            return out, diag_info
        return out

    try:
        response = requests.get(url, headers=headers, timeout=15)
        diag["status_code"] = response.status_code
        if response.status_code != 200:
            diag = _diagnosticar_bloqueio_http(
                "Mercado Livre", url, response.status_code, response.text, motivo_extra="http_nao_200"
            )
            return _retornar([], diag)
        html_txt = response.text
    except Exception as e:
        resp_err = getattr(e, "response", None)
        sc = getattr(resp_err, "status_code", None)
        diag["status_code"] = sc
        logging.warning(f"Erro ao buscar URL do Mercado Livre ({url}) [status_code={sc}]: {e}")
        return _retornar([], diag)

    processed = []
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html_txt, "html.parser")
        poly_cards = soup.find_all("div", class_=re.compile(r"poly-card", re.I))
        promo_cards = soup.find_all(["div", "li"], class_=re.compile(r"promotion-item|ui-recommendations-card", re.I)) if not poly_cards else []
        search_cards = soup.find_all("li", class_=re.compile(r"ui-search-layout__item", re.I)) if not (poly_cards or promo_cards) else []
        all_cards = poly_cards or promo_cards or search_cards

        if not all_cards:
            diag = _diagnosticar_bloqueio_http(
                "Mercado Livre", url, response.status_code, html_txt, motivo_extra="0_cards_na_pagina"
            )

        for i, card in enumerate(all_cards):
            try:
                title_el = (
                    card.find("a", class_=re.compile(r"poly-component__title", re.I)) or
                    card.find(class_=re.compile(r"poly-component__title|ui-search-item__title|promotion-item__title|ui-recommendations-card__title", re.I)) or
                    card.find("h2") or
                    card.find("a", class_=re.compile(r"ui-search-link", re.I))
                )
                if not title_el:
                    continue

                link_el = (
                    title_el if title_el.name == "a" and title_el.get("href")
                    else card.find("a", href=True)
                )
                if not link_el or not link_el.get("href"):
                    continue
                raw_url = link_el["href"]

                img_el = (
                    card.find("img", class_=re.compile(r"poly-component__picture|ui-search-result-image__element|promotion-item__img", re.I)) or
                    card.find("img")
                )
                imagem_url = None
                if img_el:
                    for c in (img_el.get("data-src"), img_el.get("data-srcset"), img_el.get("srcset"), img_el.get("src")):
                        if c and not str(c).strip().startswith("data:"):
                            c_str = str(c).split(",")[0].strip().split()[0].strip()
                            if c_str.startswith("//"):
                                c_str = f"https:{c_str}"
                            if c_str.startswith("http"):
                                imagem_url = c_str
                                break

                preco_atual = None
                curr_price_el = (
                    card.find("div", class_=re.compile(r"poly-price__current", re.I)) or
                    card.find(class_=re.compile(r"promotion-item__price|ui-recommendations-card__price|ui-search-price__second-line|price-tag-fraction", re.I))
                )
                if curr_price_el:
                    frac = curr_price_el.find(class_=re.compile(r"andes-money-amount__fraction|price-tag-fraction", re.I))
                    cents = curr_price_el.find(class_=re.compile(r"andes-money-amount__cents", re.I))
                    if frac:
                        p_str = frac.text.strip()
                        if cents:
                            p_str += f",{cents.text.strip()}"
                        preco_atual = limpar_preco_ml(p_str)
                    else:
                        preco_atual = limpar_preco_ml(curr_price_el.text)

                preco_antigo = None
                prev_price_el = (
                    card.find("s", class_=re.compile(r"poly-price__previous|andes-money-amount|promotion-item__oldprice", re.I)) or
                    card.find(class_=re.compile(r"promotion-item__oldprice|ui-search-price__part--original", re.I))
                )
                if prev_price_el:
                    preco_antigo = limpar_preco_ml(prev_price_el.text)

                percentual_desconto = 0.0
                disc_el = card.find(class_=re.compile(r"discount|disc-label|promotion-item__discount", re.I))
                if disc_el:
                    m = re.search(r"(\d+)\s*%", disc_el.text)
                    if m:
                        percentual_desconto = float(m.group(1))

                item = _montar_item_ml_normalizado(
                    nome=title_el.text,
                    raw_url=raw_url,
                    preco_atual=preco_atual,
                    preco_antigo=preco_antigo,
                    percentual_desconto=percentual_desconto,
                    imagem_url=imagem_url,
                    categoria_padrao=categoria_padrao,
                    idx=i,
                    termos_banidos=termos_banidos,
                    exigir_nicho_forte=exigir_nicho_forte,
                )
                if item:
                    processed.append(item)
            except Exception:
                continue
    else:
        parser_fb = _MLCardsHTMLParser()
        parser_fb.feed(html_txt)
        if not parser_fb.cards:
            diag = _diagnosticar_bloqueio_http(
                "Mercado Livre", url, response.status_code, html_txt, motivo_extra="0_cards_na_pagina"
            )
        for i, card in enumerate(parser_fb.cards):
            p_str = card["curr_frac"]
            if card["curr_cents"] and "," not in p_str:
                p_str = f"{p_str},{card['curr_cents']}"
            preco_atual = limpar_preco_ml(p_str)
            preco_antigo = limpar_preco_ml(card["prev_txt"])
            desc_pct = 0.0
            m_disc = re.search(r"(\d+)\s*%", card["disc_txt"])
            if m_disc:
                desc_pct = float(m_disc.group(1))
            item = _montar_item_ml_normalizado(
                nome=card["nome"],
                raw_url=card["href"],
                preco_atual=preco_atual,
                preco_antigo=preco_antigo,
                percentual_desconto=desc_pct,
                imagem_url=card["imagem_url"],
                categoria_padrao=categoria_padrao,
                idx=i,
                termos_banidos=termos_banidos,
                exigir_nicho_forte=exigir_nicho_forte,
            )
            if item:
                processed.append(item)

    return _retornar(processed, diag)


def _montar_url_paginada_ml(url_base, pagina):
    """Adiciona `page=N` preservando todos os query params existentes (matt_tool, matt_word, ref)."""
    if int(pagina) <= 1:
        return url_base
    parsed = _urllib_parse.urlparse(url_base)
    qs = _urllib_parse.parse_qs(parsed.query, keep_blank_values=True)
    qs["page"] = [str(int(pagina))]
    return _urllib_parse.urlunparse(parsed._replace(query=_urllib_parse.urlencode(qs, doseq=True)))


def _chamar_extrator_ml(extrator_fn, url, categoria_padrao, exigir_nicho_forte=False):
    """Chama extrator (padrao ou mockado em testes) retornando (lista_itens, diag)."""
    try:
        res = extrator_fn(
            url,
            categoria_padrao=categoria_padrao,
            retornar_diagnostico=True,
            exigir_nicho_forte=exigir_nicho_forte,
        )
    except TypeError:
        res = extrator_fn(url, categoria_padrao=categoria_padrao)

    if isinstance(res, tuple) and len(res) == 2:
        dados, diag = res
        return _converter_candidatas_para_lista(dados), (diag or {})
    return _converter_candidatas_para_lista(res), {"suspeita_waf": False, "status_code": 200}


def coletar_vitrine_social_ml(
    url_base=URL_ML_SOCIAL_PADRAO,
    max_paginas=None,
    extrator_fn=None,
    pausa_segundos=2,
):
    """
    Coleta itens da Vitrine Social do Mercado Livre com paginação (`?page=2`, `?page=3`...),
    interrompendo quando a página vier vazia, bloqueada ou repetir SKUs da página anterior.
    """
    if max_paginas is None:
        try:
            max_paginas = max(1, int(os.getenv("ML_SOCIAL_MAX_PAGES", "3")))
        except ValueError:
            max_paginas = 3

    fn = extrator_fn or extrair_dados_mercadolivre_live
    coletados = []
    skus_vistos = set()

    for pag in range(1, int(max_paginas) + 1):
        url_pag = _montar_url_paginada_ml(url_base, pag)
        itens_pag, diag = _chamar_extrator_ml(fn, url_pag, categoria_padrao="Games & Tech", exigir_nicho_forte=False)
        if diag.get("suspeita_waf") or not itens_pag:
            if pag == 1 and not itens_pag:
                logging.info("Mercado Livre: Vitrine Social retornou 0 itens na página 1.")
            break

        novos = []
        for it in itens_pag:
            sku = str(it.get("sku", "") or "").strip()
            if sku and sku not in skus_vistos:
                skus_vistos.add(sku)
                novos.append(it)

        if not novos:
            logging.info(f"Mercado Livre: Vitrine Social página {pag} repetiu itens anteriores. Encerrando paginação.")
            break

        coletados.extend(novos)
        logging.info(f"Mercado Livre: Vitrine Social página {pag} -> {len(novos)} novos produtos.")
        if pag < int(max_paginas) and pausa_segundos:
            time.sleep(pausa_segundos)

    return coletados


def coletar_catalogo_mercadolivre(
    url_social=URL_ML_SOCIAL_PADRAO,
    rotas_www=None,
    categorias_lista=None,
    max_paginas_social=None,
    extrator_fn=None,
    pausa_segundos=2,
):
    """
    Orquestra a coleta completa do Mercado Livre priorizando o domínio principal (`www.mercadolivre.com.br`):
      1. Vitrine Social paginada (`/social/rafaelmelo825`)
      2. Rotas públicas de catálogo (`/ofertas` com filtro forte de nicho + `/mais-vendidos/MLB...`)
      3. Subdomínio `lista.mercadolivre.com.br` protegido por Circuit Breaker (aborta na 1ª detecção WAF)
    """
    fn = extrator_fn or extrair_dados_mercadolivre_live
    rotas_alvo = ROTAS_CATALOGO_ML_WWW if rotas_www is None else rotas_www
    lista_alvo = list(categorias_lista or [])

    todos_itens = []
    skus_vistos = set()
    stats = {
        "social": 0,
        "www_catalogo": 0,
        "lista": 0,
        "circuit_breaker_ativado": False,
        "chamadas_lista": 0,
    }

    def _adicionar(novos_itens):
        add_cnt = 0
        for it in novos_itens:
            sku = str(it.get("sku", "") or "").strip()
            if not sku or sku in skus_vistos:
                continue
            skus_vistos.add(sku)
            todos_itens.append(it)
            add_cnt += 1
        return add_cnt

    # 1. Vitrine Social paginada (www.mercadolivre.com.br/social/...)
    try:
        logging.info("Mercado Livre: Extraindo produtos da Vitrine Social Oficial (com paginação)...")
        itens_social = coletar_vitrine_social_ml(
            url_base=url_social,
            max_paginas=max_paginas_social,
            extrator_fn=fn,
            pausa_segundos=pausa_segundos,
        )
        stats["social"] = _adicionar(itens_social)
    except Exception as exc:
        logging.warning(f"Erro ao raspar Vitrine Social paginada do ML: {exc}")

    # 2. Rotas públicas em www.mercadolivre.com.br (/ofertas e /mais-vendidos/MLB...)
    for rota in rotas_alvo:
        if len(rota) == 3:
            url_rota, cat_nome, exigir_forte = rota
        else:
            url_rota, cat_nome = rota[0], rota[1]
            exigir_forte = "/ofertas" in str(url_rota).lower()
        try:
            logging.info(f"Mercado Livre [www]: Buscando {cat_nome} ({url_rota})...")
            itens_rota, diag_rota = _chamar_extrator_ml(
                fn, url_rota, categoria_padrao=cat_nome, exigir_nicho_forte=exigir_forte
            )
            add_n = _adicionar(itens_rota)
            stats["www_catalogo"] += add_n
            if add_n:
                logging.info(f"Mercado Livre [www/{cat_nome}]: {add_n} produtos aderentes ao nicho capturados.")
            elif diag_rota.get("suspeita_waf"):
                logging.warning(f"Mercado Livre [www/{cat_nome}] sinalizou bloqueio WAF.")
            if pausa_segundos:
                time.sleep(pausa_segundos)
        except Exception as exc:
            logging.warning(f"Erro ao buscar rota www do ML ({url_rota}): {exc}")

    # 3. Subdomínio lista.mercadolivre.com.br protegido por Circuit Breaker na 1ª detecção WAF
    for url_ml, cat_nome in lista_alvo:
        try:
            url_alvo = f"{url_ml}_Desde_49" if random.random() < 0.4 else url_ml
            logging.info(f"Mercado Livre [lista]: Buscando {cat_nome} ({url_alvo})...")
            stats["chamadas_lista"] += 1
            itens_cat, diag_cat = _chamar_extrator_ml(
                fn, url_alvo, categoria_padrao=cat_nome, exigir_nicho_forte=False
            )
            if diag_cat.get("suspeita_waf"):
                stats["circuit_breaker_ativado"] = True
                logging.warning(
                    f"⚡ Circuit Breaker ML ativado: bloqueio WAF ({diag_cat.get('indicio') or diag_cat.get('status_code')}) "
                    "em lista.mercadolivre.com.br. Abortando demais buscas em lista. nesta execução."
                )
                break

            if not itens_cat and url_alvo != url_ml:
                stats["chamadas_lista"] += 1
                itens_cat, diag_retry = _chamar_extrator_ml(
                    fn, url_ml, categoria_padrao=cat_nome, exigir_nicho_forte=False
                )
                if diag_retry.get("suspeita_waf"):
                    stats["circuit_breaker_ativado"] = True
                    logging.warning(
                        f"⚡ Circuit Breaker ML ativado: bloqueio WAF ({diag_retry.get('indicio') or diag_retry.get('status_code')}) "
                        "em lista.mercadolivre.com.br. Abortando demais buscas em lista. nesta execução."
                    )
                    break

            add_l = _adicionar(itens_cat)
            stats["lista"] += add_l
            if add_l:
                logging.info(f"Mercado Livre [lista/{cat_nome}]: {add_l} produtos encontrados.")
            if pausa_segundos:
                time.sleep(pausa_segundos)
        except Exception as exc:
            logging.warning(f"Erro ao buscar categoria {cat_nome} do ML: {exc}")

    return todos_itens, stats


def gerar_json_para_ia(df):
    if df is None or df.empty:
        return None
    colunas_pesadas = [c for c in ("url_afiliado", "imagem_url", "score_qualidade") if c in df.columns]
    df_enxuto = df.drop(columns=colunas_pesadas) if colunas_pesadas else df
    return df_enxuto.to_json(orient="records", force_ascii=False, indent=2)


def _extrair_texto_resposta_gemini(result):
    """Extrai texto bruto de result.text ou dos parts da primeira candidate com segurança."""
    texto = ""
    finish_reason = "desconhecido"
    try:
        candidates = getattr(result, "candidates", None) or []
        if candidates:
            finish_reason = str(getattr(candidates[0], "finish_reason", "desconhecido"))
            content = getattr(candidates[0], "content", None)
            parts = getattr(content, "parts", None) or []
            partes_txt = [str(getattr(p, "text", "") or "") for p in parts if getattr(p, "text", None)]
            if partes_txt:
                texto = "".join(partes_txt)
    except Exception:
        pass

    if not texto:
        try:
            texto = str(getattr(result, "text", "") or "")
        except Exception as exc:
            logging.warning(f"Não foi possível ler result.text do Gemini (finish_reason={finish_reason}): {exc}")
            texto = ""

    return texto, finish_reason


def calcular_cotas_lojas(n_ml, n_mg, total=20, alvo_ml=15, alvo_mg=5):
    """
    Calcula a cota proporcional exata ao estoque inédito disponível em cada loja,
    evitando pedir ao Gemini mais itens de uma loja do que existem no catálogo.
    """
    disp_ml = max(0, int(n_ml or 0))
    disp_mg = max(0, int(n_mg or 0))
    meta_total = min(int(total), disp_ml + disp_mg)
    if meta_total <= 0:
        return 0, 0

    q_ml = min(max(0, int(alvo_ml)), disp_ml)
    q_mg = min(max(0, int(alvo_mg)), disp_mg)

    faltam = meta_total - (q_ml + q_mg)
    if faltam > 0 and disp_mg > q_mg:
        add_mg = min(faltam, disp_mg - q_mg)
        q_mg += add_mg
        faltam -= add_mg
    if faltam > 0 and disp_ml > q_ml:
        add_ml = min(faltam, disp_ml - q_ml)
        q_ml += add_ml

    return q_ml, q_mg


def calcular_cotas_multiloja(disponiveis, alvos=None, total=20):
    """
    Calcula cotas proporcionais para 2+ lojas (ML, Magalu, Amazon Brasil, etc.)
    respeitando o estoque disponível e redistribuindo sobras automaticamente.
    Quando apenas ML e Magalu possuem estoque, preserva o alvo clássico 15 ML + 5 Magalu.
    """
    disp = {str(k): max(0, int(v or 0)) for k, v in (disponiveis or {}).items()}
    if not disp:
        return {}

    meta_total = min(int(total), sum(disp.values()))
    if meta_total <= 0:
        return {k: 0 for k in disp}

    if alvos is None:
        amz_disp = disp.get("Amazon Brasil", 0)
        if amz_disp > 0:
            alvos_base = {"Mercado Livre": 10, "Magalu": 5, "Amazon Brasil": 5}
        else:
            alvos_base = {"Mercado Livre": 15, "Magalu": 5, "Amazon Brasil": 0}
        # Garante chaves extras se existirem em disp
        for k in disp:
            alvos_base.setdefault(k, 0)
    else:
        alvos_base = {k: max(0, int(alvos.get(k, 0) or 0)) for k in disp}

    cotas = {k: min(alvos_base.get(k, 0), disp[k]) for k in disp}
    faltam = meta_total - sum(cotas.values())

    # Redistribui slots ociosos em round-robin respeitando a ordem de prioridade das lojas
    ordem = list(disp.keys())
    while faltam > 0:
        progresso = False
        for k in ordem:
            if faltam <= 0:
                break
            if disp[k] > cotas[k]:
                cotas[k] += 1
                faltam -= 1
                progresso = True
        if not progresso:
            break

    return cotas


def _normalizar_nome_loja_item(item):
    loja = str((item or {}).get("loja", "") or "").strip()
    loja_l = loja.lower()
    if "mercado" in loja_l:
        return "Mercado Livre"
    if "magalu" in loja_l:
        return "Magalu"
    if "amazon" in loja_l:
        return "Amazon Brasil"
    sku = str((item or {}).get("sku") or (item or {}).get("sku_selecionado") or "")
    inferida = storage_db.inferir_loja_por_sku(sku)
    if inferida != "Desconhecida":
        return inferida
    url = str((item or {}).get("url_afiliado", "") or "").lower()
    if "amazon.com" in url:
        return "Amazon Brasil"
    if "mercadolivre" in url:
        return "Mercado Livre"
    return loja or "Magalu"


def montar_prompt_usuario_gemini(
    dados_json, qtd_ml=15, qtd_magalu=5, reforco_direto=False, cotas_alvo=None
):
    """Monta instrução do usuário adaptando dinamicamente a cota proporcional ao catálogo real."""
    itens = []
    try:
        parsed = json.loads(dados_json) if isinstance(dados_json, str) else dados_json
        if isinstance(parsed, list):
            itens = parsed
    except Exception:
        itens = []

    if cotas_alvo is not None:
        cotas = {k: max(0, int(v or 0)) for k, v in cotas_alvo.items() if int(v or 0) > 0}
        if itens:
            disp = {}
            for x in itens:
                lj = _normalizar_nome_loja_item(x)
                disp[lj] = disp.get(lj, 0) + 1
            for k in cotas:
                disp.setdefault(k, 0)
            cotas = calcular_cotas_multiloja(disp, alvos=cotas, total=max(1, sum(cotas.values())))
        partes_cota = [f"{v} de {k}" for k, v in cotas.items() if v > 0]
        total_alvo = sum(cotas.values())
        regra_cota = (
            f"EXATAMENTE {total_alvo} Oportunidades de Ouro ({', '.join(partes_cota)})"
            if partes_cota
            else f"EXATAMENTE {max(1, int(qtd_ml) + int(qtd_magalu))} Oportunidades de Ouro"
        )
    else:
        n_ml = sum(1 for x in itens if "mercado" in str((x or {}).get("loja", "")).lower())
        n_mg = sum(1 for x in itens if "magalu" in str((x or {}).get("loja", "")).lower())

        if itens:
            q_ml, q_mg = calcular_cotas_lojas(
                n_ml, n_mg, total=max(1, int(qtd_ml) + int(qtd_magalu)), alvo_ml=qtd_ml, alvo_mg=qtd_magalu
            )
        else:
            q_ml, q_mg = int(qtd_ml), int(qtd_magalu)

        total_alvo = q_ml + q_mg

        if itens and q_ml == 0 and q_mg > 0:
            regra_cota = (
                f"EXATAMENTE {total_alvo} Oportunidades de Ouro da Magalu "
                f"(nesta rodada o Mercado Livre não retornou itens; ignore a cota do ML e preencha todas as {total_alvo} ofertas com itens variados da Magalu)"
            )
        elif itens and q_mg == 0 and q_ml > 0:
            regra_cota = (
                f"EXATAMENTE {total_alvo} Oportunidades de Ouro do Mercado Livre "
                f"(nesta rodada a Magalu não retornou itens; preencha todas as {total_alvo} ofertas com o Mercado Livre)"
            )
        elif q_ml < int(qtd_ml) or q_mg < int(qtd_magalu):
            regra_cota = (
                f"EXATAMENTE {total_alvo} Oportunidades de Ouro com cota proporcional ao estoque inédito disponível: "
                f"{q_ml} do Mercado Livre e {q_mg} da Magalu (há apenas {n_ml} itens ML e {n_mg} itens Magalu na lista)"
            )
        else:
            regra_cota = (
                f"EXATAMENTE {total_alvo} Oportunidades de Ouro "
                f"({q_ml} do Mercado Livre e {q_mg} da Magalu)"
            )

    prefixo_retry = (
        "ATENÇÃO (RETRY): sua resposta anterior veio vazia/truncada. "
        "Devolva IMEDIATAMENTE o objeto JSON válido e conciso, sem textos longos:\n\n"
        if reforco_direto
        else ""
    )

    dados_str = dados_json if isinstance(dados_json, str) else json.dumps(dados_json, ensure_ascii=False, indent=2)
    return (
        f"{prefixo_retry}Analise o catálogo abaixo e retorne {regra_cota}, priorizando variedade de produtos e categorias "
        f"(foco em Tech, Games, Hardware, Celulares e Áudio, sem repetir variações do mesmo modelo), "
        f"seguindo as regras do sistema:\n\n{dados_str}"
    )


def _compactar_catalogo_para_retry(dados_json, limite=50):
    """Reduz a lista de candidatos mantendo equilíbrio entre todas as lojas presentes para evitar MAX_TOKENS no retry."""
    try:
        itens = json.loads(dados_json) if isinstance(dados_json, str) else list(dados_json)
        if not isinstance(itens, list) or len(itens) <= limite:
            return dados_json
        por_loja = {}
        for x in itens:
            lj = _normalizar_nome_loja_item(x)
            por_loja.setdefault(lj, []).append(x)
        compacto = []
        fatia = max(1, limite // max(1, len(por_loja)))
        for lista in por_loja.values():
            compacto.extend(lista[:fatia])
        if len(compacto) < limite:
            usados = {id(x) for x in compacto}
            for x in itens:
                if id(x) not in usados:
                    compacto.append(x)
                    if len(compacto) >= limite:
                        break
        return json.dumps(compacto[:limite], ensure_ascii=False, indent=2)
    except Exception:
        return dados_json


def gemini_fx(dados_json, qtd_ml=15, qtd_magalu=5, cotas_alvo=None):
    if not configurar_gemini(obrigatorio=False):
        return json.dumps(
            {"erro": "A análise da IA falhou", "motivo": "Gemini SDK ou GEMINI_API_KEY indisponível"},
            ensure_ascii=False,
        )

    model_name = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    safety = {
        "HARASSMENT": "block_none", "HARM_CATEGORY_SEXUALLY_EXPLICIT": "block_none",
        "HARM_CATEGORY_HATE_SPEECH": "block_none", "HARM_CATEGORY_DANGEROUS_CONTENT": "block_none",
    }
    try:
        logging.info(f"Iniciando a análise braba com o modelo Gemini ({model_name})...")
        for tentativa in (1, 2):
            payload_atual = dados_json if tentativa == 1 else _compactar_catalogo_para_retry(dados_json, limite=50)
            model = genai.GenerativeModel(
                model_name=model_name,
                system_instruction=ALPHA_PROFIT_SYSTEM_PROMPT,
                generation_config={
                    "response_mime_type": "application/json",
                    "temperature": 0.65 if tentativa == 1 else 0.45,
                    "max_output_tokens": 16384,
                },
            )
            prompt_usuario = montar_prompt_usuario_gemini(
                payload_atual,
                qtd_ml=qtd_ml,
                qtd_magalu=qtd_magalu,
                reforco_direto=(tentativa > 1),
                cotas_alvo=cotas_alvo,
            )
            result = model.generate_content(prompt_usuario, safety_settings=safety)
            texto, finish_reason = _extrair_texto_resposta_gemini(result)
            logging.info(
                f"Análise concluída com sucesso! tentativa={tentativa}/2 | finish_reason={finish_reason} | chars={len(texto)}"
            )
            precisa_retry = (not texto.strip()) or (
                str(finish_reason) in ("2", "MAX_TOKENS", "FinishReason.MAX_TOKENS")
                and not texto.strip().endswith("}")
            )
            if not precisa_retry or tentativa == 2:
                return texto
            logging.warning(
                f"⚠️ Gemini retornou resposta vazia/truncada (finish_reason={finish_reason}, chars={len(texto)}). "
                "Executando retry automático (2/2)..."
            )
        return ""
    except Exception as e:
        logging.error(f"Putz, a IA falhou: {e}")
        return json.dumps({"erro": "A análise da IA falhou", "motivo": str(e)}, ensure_ascii=False)


def _limpar_fences_json(texto):
    """Remove blocos markdown ```json ... ``` ou texto introdutório ao redor do JSON."""
    limpo = str(texto or "").strip()
    if limpo.startswith("```"):
        limpo = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", limpo)
        limpo = re.sub(r"\s*```$", "", limpo).strip()
    return limpo


def _recuperar_objetos_json_parciais(texto):
    """
    Caso o JSON venha truncado no fim (ex: MAX_TOKENS), resgata todos os objetos
    de oportunidade completos já fechados na resposta.
    """
    recuperados = []
    decoder = json.JSONDecoder()
    idx = 0
    n = len(texto)
    while idx < n:
        pos = texto.find("{", idx)
        if pos == -1:
            break
        try:
            obj, end = decoder.raw_decode(texto, pos)
            if isinstance(obj, dict) and (
                obj.get("sku_selecionado") or obj.get("sku") or obj.get("nome_produto")
            ):
                recuperados.append(obj)
                idx = end
                continue
        except json.JSONDecodeError:
            pass
        idx = pos + 1
    return recuperados


def _extrair_lista_oportunidades_de_estrutura(parsed):
    """Normaliza dict/list retornado pelo Gemini para uma lista limpa de dicts de oportunidade."""
    candidatos = []
    if isinstance(parsed, list):
        candidatos = parsed
    elif isinstance(parsed, dict):
        chaves_preferidas = (
            "oportunidades",
            "oportunidades_de_ouro",
            "ofertas",
            "produtos",
            "items",
            "selecao",
        )
        for chave in chaves_preferidas:
            val = parsed.get(chave)
            if isinstance(val, list):
                candidatos = val
                break
        if not candidatos:
            for val in parsed.values():
                if isinstance(val, list) and any(isinstance(x, dict) for x in val):
                    candidatos = val
                    break

    return [
        op for op in candidatos
        if isinstance(op, dict) and (
            op.get("nome_produto") or op.get("sku_selecionado") or op.get("sku") or op.get("url_afiliado")
        )
    ]


def _converter_candidatas_para_lista(candidatas):
    """Aceita pandas.DataFrame ou list[dict] e devolve lista de dicts normalizada."""
    if candidatas is None:
        return []
    if hasattr(candidatas, "to_dict"):
        if getattr(candidatas, "empty", False):
            return []
        return candidatas.to_dict(orient="records")
    if isinstance(candidatas, list):
        return [dict(item) for item in candidatas if isinstance(item, dict)]
    return []


def _chave_modelo_produto(nome_produto):
    """Extrai chave canônica de modelo (5 primeiros tokens) para evitar variações repetidas na mesma rodada."""
    import unicodedata

    bruto = unicodedata.normalize("NFKD", str(nome_produto or "").lower())
    sem_acentos = "".join(ch for ch in bruto if not unicodedata.combining(ch))
    tokens = [t for t in re.findall(r"[a-z0-9]+", sem_acentos) if len(t) >= 2 or t.isdigit()]
    if not tokens:
        return str(nome_produto or "").strip().lower()[:28]
    return " ".join(tokens[:5])


def _selecionar_sem_repetir_modelos(lista_itens, limite, campo_nome="nome_produto"):
    """
    Seleciona até `limite` itens priorizando aderentes ao nicho e modelos distintos;
    itens fora de nicho (penalizados) só entram se faltar catálogo aderente.
    """
    aderentes = [x for x in lista_itens if _bonus_nicho_gamestore(x) >= 0]
    penalizados = [x for x in lista_itens if _bonus_nicho_gamestore(x) < 0]

    escolhidos = []
    sobras_aderentes = []
    modelos_vistos = set()

    for item in aderentes:
        chave = _chave_modelo_produto(item.get(campo_nome) or item.get("titulo") or "")
        if chave and chave in modelos_vistos:
            sobras_aderentes.append(item)
        else:
            if chave:
                modelos_vistos.add(chave)
            escolhidos.append(item)
            if len(escolhidos) >= limite:
                return escolhidos

    for item in sobras_aderentes + penalizados:
        escolhidos.append(item)
        if len(escolhidos) >= limite:
            break
    return escolhidos


def gerar_oportunidades_fallback(candidatas, qtd_ml=15, qtd_magalu=5, cotas_alvo=None):
    """
    Gera seleção determinística (respeitando cotas e diversidade de modelos) a partir das candidatas
    caso o Gemini falhe, retorne JSON truncado ou lista vazia — evita perda silenciosa dos canais.
    """
    itens = [it for it in indexar_candidatas(candidatas).values() if not jogo_bloqueado_por_teto(it)]
    if not itens:
        return []

    def _chave_rank(row):
        if "score_qualidade" in row and row["score_qualidade"] is not None:
            try:
                return float(row["score_qualidade"])
            except (TypeError, ValueError):
                pass
        return calcular_score_qualidade_item(
            menor_preco_historico=row.get("menor_preco_historico", False),
            queda_real_percent=row.get("queda_real_percent", 0.0),
            percentual_desconto=row.get("percentual_desconto", 0.0),
            lucro_estimado_reais=row.get("lucro_estimado_reais", 0.0),
            preco_atual=row.get("preco_atual", 0.0),
            nome_produto=row.get("nome_produto", ""),
            categoria=row.get("categoria", ""),
        )

    ordenados = sorted(itens, key=_chave_rank, reverse=True)

    if cotas_alvo is not None:
        cotas_map = {str(k): max(0, int(v or 0)) for k, v in cotas_alvo.items() if int(v or 0) > 0}
    else:
        cotas_map = {"Mercado Livre": max(0, int(qtd_ml)), "Magalu": max(0, int(qtd_magalu))}
    total_alvo = sum(cotas_map.values())
    if total_alvo <= 0:
        return []

    selecionados_por_loja = {}
    for loja_nome, limite_loja in cotas_map.items():
        if limite_loja <= 0:
            continue
        itens_loja = [x for x in ordenados if _normalizar_nome_loja_item(x) == loja_nome]
        selecionados_por_loja[loja_nome] = _selecionar_sem_repetir_modelos(itens_loja, limite_loja)

    total_sel = sum(len(v) for v in selecionados_por_loja.values())
    if total_sel < total_alvo:
        todos_sel = [x for lista in selecionados_por_loja.values() for x in lista]
        usados = {str(x.get("sku", "")) for x in todos_sel}
        modelos_usados = {_chave_modelo_produto(x.get("nome_produto", "")) for x in todos_sel}
        sobras = [x for x in ordenados if str(x.get("sku", "")) not in usados]
        sobras_unicas = [x for x in sobras if _chave_modelo_produto(x.get("nome_produto", "")) not in modelos_usados]
        sobras_rep = [x for x in sobras if _chave_modelo_produto(x.get("nome_produto", "")) in modelos_usados]
        faltam = total_alvo - total_sel
        for item in (sobras_unicas + sobras_rep)[:faltam]:
            lj = _normalizar_nome_loja_item(item)
            selecionados_por_loja.setdefault(lj, []).append(item)

    # Intercala round-robin entre todas as lojas presentes
    intercalados = []
    indices = {lj: 0 for lj in selecionados_por_loja}
    while len(intercalados) < total_alvo:
        adicionou = False
        for lj, lista in selecionados_por_loja.items():
            idx_l = indices[lj]
            if idx_l < len(lista):
                intercalados.append(lista[idx_l])
                indices[lj] = idx_l + 1
                adicionou = True
                if len(intercalados) >= total_alvo:
                    break
        if not adicionou:
            break

    resultado = []
    for row in intercalados[:total_alvo]:
        nome = str(row.get("nome_produto") or "Oferta Selecionada").strip()
        preco = float(row.get("preco_atual", 0.0) or 0.0)
        preco_ant = row.get("preco_antigo")
        desc, economia, eco_ok = desconto_loja(preco, preco_ant)
        loja = str(row.get("loja") or storage_db.inferir_loja_por_sku(row.get("sku", ""))).strip()
        is_min = bool(row.get("menor_preco_historico", False))
        queda = float(row.get("queda_real_percent", 0.0) or 0.0)

        titulo = (nome[:47] + "...") if len(nome) > 50 else nome
        if is_min:
            corpo = f"Menor preço registrado pelo radar em {loja}."
        elif eco_ok and economia >= 30 and desc >= 10:
            corpo = f"Economize R$ {numero_br(economia)} em relação ao preço anterior de {loja} ({numero_br(desc)}% OFF)."
        elif queda >= 5:
            corpo = f"Está {numero_br(queda)}% abaixo da mediana observada em {loja}, saindo por R$ {preco:.2f}."
        else:
            corpo = f"Condição competitiva no radar em {loja} por R$ {preco:.2f} para upgrade direto no setup."
        cta = (
            f"Economize R$ {numero_br(economia)} garantindo agora!"
            if (eco_ok and economia >= 20)
            else (f"Garanta com {numero_br(desc)}% OFF enquanto dura!" if desc >= 5 else "Confira o preço antes do reajuste!")
        )

        resultado.append({
            "sku_selecionado": str(row.get("sku", "")),
            "nome_produto": nome,
            "loja": loja,
            "categoria": row.get("categoria", "Geral"),
            "preco_atual": preco,
            "preco_antigo": float(preco_ant) if economia else None,
            "percentual_desconto": desc,
            "comissao_percent": row.get("comissao_percent"),
            "lucro_estimado_reais": row.get("lucro_estimado_reais"),
            "imagem_url": row.get("imagem_url"),
            "url_afiliado": row.get("url_afiliado", ""),
            "menor_preco_historico": is_min,
            "queda_real_percent": queda,
            "preco_medio_historico": float(row.get("preco_medio_historico", 0.0) or 0.0),
            "razao_selecao": "Seleção automática pelo ranking Alpha-Profit (fallback determinístico).",
            "copy_venda": {
                "titulo": titulo,
                "corpo": corpo,
                "cta": cta,
            },
        })
    return resultado


def parsear_resposta_gemini(raw_text, candidatas_fallback=None, qtd_ml=15, qtd_magalu=5, cotas_alvo=None):
    """
    Faz parsing tolerante da resposta do Gemini com log explícito de falhas (incluindo snippet bruto)
    e ativa fallback determinístico sobre candidatas ranqueadas se o retorno vier inválido ou vazio.
    """
    raw_str = str(raw_text or "")
    limpo = _limpar_fences_json(raw_str)
    parsed = None
    erro_parse = None

    if limpo:
        try:
            parsed = json.loads(limpo)
        except json.JSONDecodeError as e1:
            erro_parse = str(e1)
            # Tenta isolar objeto/array externo caso haja texto antes/depois do JSON
            ini_obj = limpo.find("{")
            fim_obj = limpo.rfind("}")
            ini_arr = limpo.find("[")
            fim_arr = limpo.rfind("]")
            trechos = []
            if ini_obj != -1 and fim_obj > ini_obj:
                trechos.append(limpo[ini_obj:fim_obj + 1])
            if ini_arr != -1 and fim_arr > ini_arr:
                trechos.append(limpo[ini_arr:fim_arr + 1])
            for trecho in trechos:
                try:
                    parsed = json.loads(trecho)
                    erro_parse = None
                    break
                except json.JSONDecodeError:
                    continue
    else:
        erro_parse = "resposta_vazia"

    oportunidades = _extrair_lista_oportunidades_de_estrutura(parsed) if parsed is not None else []
    origem = "gemini"

    if not oportunidades and limpo:
        parciais = _recuperar_objetos_json_parciais(limpo)
        if parciais:
            oportunidades = parciais
            origem = "gemini_parcial"
            logging.warning(
                f"⚠️ JSON do Gemini veio incompleto ({erro_parse}), mas {len(parciais)} ofertas "
                f"válidas foram resgatadas do retorno (chars={len(raw_str)})."
            )

    total_alvo = sum(cotas_alvo.values()) if cotas_alvo is not None else (int(qtd_ml) + int(qtd_magalu))
    if candidatas_fallback is not None:
        indice = indexar_candidatas(candidatas_fallback)
        oportunidades = montar_oportunidades(oportunidades, indice)[:max(0, total_alvo)]

    if oportunidades:
        if candidatas_fallback is not None and len(oportunidades) < total_alvo:
            skus_usados = {op["sku_selecionado"] for op in oportunidades}
            restantes = [row for sku, row in indice.items() if sku not in skus_usados]
            faltam_total = total_alvo - len(oportunidades)
            if cotas_alvo is not None:
                cotas_rest = {}
                for lj, alvo_lj in cotas_alvo.items():
                    atual_lj = sum(1 for op in oportunidades if _normalizar_nome_loja_item(op) == lj)
                    cotas_rest[lj] = max(0, int(alvo_lj) - atual_lj)
                if sum(cotas_rest.values()) < faltam_total:
                    cotas_rest["Mercado Livre"] = cotas_rest.get("Mercado Livre", 0) + (
                        faltam_total - sum(cotas_rest.values())
                    )
                extras = gerar_oportunidades_fallback(restantes, cotas_alvo=cotas_rest)[:faltam_total]
            else:
                atuais_ml = sum(1 for op in oportunidades if "mercado" in str(op.get("loja", "")).lower())
                atuais_mg = sum(1 for op in oportunidades if "magalu" in str(op.get("loja", "")).lower())
                faltam_ml = max(0, int(qtd_ml) - atuais_ml)
                faltam_mg = max(0, int(qtd_magalu) - atuais_mg)
                while faltam_ml + faltam_mg < faltam_total:
                    faltam_ml += 1

                extras = gerar_oportunidades_fallback(
                    restantes, qtd_ml=faltam_ml, qtd_magalu=faltam_mg
                )[:faltam_total]
            if extras:
                logging.warning(
                    f"⚠️ Gemini retornou apenas {len(oportunidades)}/{total_alvo} ofertas; "
                    f"complementando {len(extras)} via ranking determinístico."
                )
                oportunidades = list(oportunidades) + extras
                if origem == "gemini":
                    origem = "gemini_complementado"

        logging.info(f"🧠 Parser Gemini OK ({origem}): {len(oportunidades)} oportunidades carregadas.")
        return {"oportunidades": oportunidades, "_origem": origem}

    motivo_erro = erro_parse or (
        parsed.get("motivo") or parsed.get("erro") if isinstance(parsed, dict) else "lista_oportunidades_vazia"
    )
    snippet_inicio = raw_str[:400].replace("\n", " ")
    snippet_fim = raw_str[-250:].replace("\n", " ") if len(raw_str) > 400 else ""
    logging.warning(
        f"⚠️ Parser Gemini sem oportunidades válidas! motivo='{motivo_erro}' | chars={len(raw_str)} | "
        f"inicio='{snippet_inicio}'" + (f" | fim='{snippet_fim}'" if snippet_fim else "")
    )

    fallback_ops = gerar_oportunidades_fallback(
        candidatas_fallback, qtd_ml=qtd_ml, qtd_magalu=qtd_magalu, cotas_alvo=cotas_alvo
    )
    if fallback_ops:
        logging.warning(
            f"🛡️ Fallback determinístico ativado: {len(fallback_ops)} ofertas selecionadas pelo ranking "
            "para não perder a rodada dos canais!"
        )
        return {"oportunidades": fallback_ops, "_origem": "fallback_deterministico"}

    return {"oportunidades": [], "_origem": "vazio"}


def formatar_oportunidades_html(oportunidades_dict):
    html_out = ""
    try:
        for i, op in enumerate(oportunidades_dict.get("oportunidades", [])):
            copy = op.get("copy_venda", {})
            preco_atual = float(op.get('preco_atual', 0.0) or 0.0)
            desconto = desconto_loja(preco_atual, op.get("preco_antigo"))[0]
            desconto_txt = f"{numero_br(desconto)}% OFF" if desconto else "N/A"
            comissao = op.get('comissao_percent')
            lucro = op.get('lucro_estimado_reais')

            if lucro is None and comissao is not None:
                lucro = round(preco_atual * (float(comissao) / 100), 2)

            comissao_str = f"{comissao}%" if comissao is not None else "N/A"
            lucro_str = f"R$ {lucro:.2f}" if lucro is not None else "N/A"
            loja_nome = op.get('loja', 'Oferta')

            html_out += f"""
            <div style="border: 1px solid #ddd; border-radius: 8px; margin-bottom: 20px; padding: 16px; background-color: #f9f9f9;">
                <h3 style="color: #0086ff; margin-top: 0;">[{loja_nome}] Oportunidade {i+1}: {op.get('nome_produto', 'N/A')}</h3>
                <p>
                    <strong>Preço:</strong> R$ {preco_atual:.2f} | 
                    <strong>Desconto:</strong> <span style="color: #c00;">{desconto_txt}</span> |
                    <strong>Comissão Afiliado:</strong> <span style="color: #008000; font-weight: bold;">{comissao_str} (~{lucro_str}/venda)</span>
                </p>
                <div style="background-color: #fff; border: 1px dashed #ccc; padding: 12px; margin-top: 15px;">
                    <p><strong>Título:</strong> {copy.get('titulo', 'N/A')}</p>
                    <p><strong>Corpo:</strong> {copy.get('corpo', 'N/A')}</p>
                    <p><strong>CTA:</strong> {copy.get('cta', 'N/A')}</p>
                </div>
                <a href="{op.get('url_afiliado', '#')}" style="display: inline-block; background-color: #0086ff; color: #ffffff; padding: 10px 15px; text-decoration: none; border-radius: 5px; font-weight: bold; margin-top: 15px;">Ver Oferta</a>
            </div>
            """
        return html_out
    except Exception:
        return "<p>Erro na formatação.</p>"


def enviar_email_oportunidades(email_disparo, senha, email_destinatario, oportunidades_dict, df_todos_produtos=None, host="smtp.gmail.com", porta=587):
    if not email_disparo or not senha:
        logging.warning("Credenciais de e-mail ausentes. Pulando envio.")
        return

    msg = EmailMessage()
    msg["From"] = email_disparo
    msg["To"] = email_destinatario

    # Lógica de Contingência: Se a IA falhou, oportunidades_dict estará vazio ou sem a chave certa.
    if oportunidades_dict and "oportunidades" in oportunidades_dict:
        ops_email = oportunidades_dict.get("oportunidades") or []
        msg["Subject"] = f'Alpha-Profit: {len(ops_email)} Oportunidades! ({time.strftime("%d/%m/%Y")})'
        oportunidades_html = formatar_oportunidades_html(oportunidades_dict)
        mensagem_html = f"<html><body><h2>Alpha-Profit AI Bot</h2>{oportunidades_html}</body></html>"
    else:
        msg["Subject"] = f'Alpha-Profit: Apenas CSV Diário ({time.strftime("%d/%m/%Y")}) - Alerta IA'
        mensagem_html = """
        <html><body>
            <h2>Alpha-Profit AI Bot</h2>
            <p>⚠️ <strong>Aviso:</strong> O robô concluiu a raspagem completa do site perfeitamente, 
            porém a Inteligência Artificial falhou na hora de gerar os textos de venda hoje (pode ter sido um erro temporário no servidor deles).</p>
            <p>De qualquer forma, o seu arquivo CSV com todos os dados raspados está salvo e anexado neste e-mail para você não perder oportunidades!</p>
        </body></html>
        """

    msg.set_content(mensagem_html, subtype="html")

    # Sempre anexa o CSV, independentemente do sucesso da IA
    if df_todos_produtos is not None and not df_todos_produtos.empty:
        try:
            csv_str = df_todos_produtos.to_csv(
                index=False, 
                sep=';', 
                encoding='utf-8-sig',
                quoting=csv.QUOTE_ALL,   
                doublequote=True         
            )
            
            msg.add_attachment(
                csv_str.encode('utf-8-sig'), 
                maintype='text', 
                subtype='csv', 
                filename=f'todos_produtos_raspados_{time.strftime("%Y%m%d")}.csv'
            )
            logging.info(f"CSV com {len(df_todos_produtos)} produtos anexado ao e-mail!")
        except Exception as e:
            logging.error(f"Erro ao tentar anexar o CSV: {e}")

    try:
        with smtplib.SMTP(host, porta) as server:
            server.starttls()
            server.login(email_disparo, senha)
            server.send_message(msg)
            logging.info("Email enviado com sucesso (Com IA ou apenas contingência)!")
    except Exception as e:
        logging.error(f"Erro no envio de e-mail: {e}")


# Fotos que o Telegram aceitou por URL nesta execução: imagem_url -> file_id do post no canal.
_FOTOS_NO_TELEGRAM = {}


def _baixar_foto_do_telegram(imagem_url):
    """Baixa a foto já publicada no canal. O CDN da Magalu responde 403 ao GitHub Actions."""
    file_id = _FOTOS_NO_TELEGRAM.get(imagem_url)
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not file_id or not bot_token:
        return None
    try:
        info = requests.get(
            f"https://api.telegram.org/bot{bot_token}/getFile", params={"file_id": file_id}, timeout=12
        )
        if info.status_code != 200:
            logging.warning(f"Telegram getFile retornou status {info.status_code}.")
            return None
        caminho = info.json()["result"]["file_path"]
        foto = requests.get(f"https://api.telegram.org/file/bot{bot_token}/{caminho}", timeout=15)
        if foto.status_code == 200 and len(foto.content) > 500:
            return foto.content
        logging.warning(f"Foto no Telegram indisponível (status {foto.status_code}).")
    except Exception as e:
        # Só o tipo: a mensagem do requests inclui a URL, que contém o token.
        logging.warning(f"Erro ao baixar foto do Telegram: {type(e).__name__}")
    return None


def baixar_imagem_jpeg(imagem_url):
    """
    Baixa a imagem do produto e converte qualquer formato (.webp, .png, etc.)
    para bytes JPEG genuínos em memória via Pillow (compatível com Telegram e X).
    """
    if not imagem_url:
        return None

    urls_tentativa = [imagem_url]
    if "/800x600/" in imagem_url:
        urls_tentativa.append(imagem_url.replace("/800x600/", "/420x420/"))
        urls_tentativa.append(imagem_url.replace("/800x600/", "/280x210/"))
    if imagem_url.endswith(".webp"):
        urls_tentativa.append(imagem_url[:-5] + ".jpg")
    elif imagem_url.endswith(".jpg"):
        urls_tentativa.append(imagem_url[:-4] + ".webp")

    headers_img = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/jpeg,image/png,*/*;q=0.8",
        "Referer": "https://www.mercadolivre.com.br/" if "mlstatic" in imagem_url else "https://www.magazinevoce.com.br/"
    }

    status_recusados = []
    for url_img_atual in urls_tentativa:
        try:
            img_resp = requests.get(url_img_atual, headers=headers_img, timeout=12)
            if img_resp.status_code == 200 and len(img_resp.content) > 500:
                img_bytes = img_resp.content
                if PILLOW_DISPONIVEL:
                    try:
                        im = Image.open(BytesIO(img_bytes))
                        if im.mode in ("RGBA", "LA", "P"):
                            fundo = Image.new("RGB", im.size, (255, 255, 255))
                            if im.mode == "P":
                                im = im.convert("RGBA")
                            fundo.paste(im, mask=im.split()[-1] if im.mode == "RGBA" else None)
                            im = fundo
                        else:
                            im = im.convert("RGB")
                        buf = BytesIO()
                        im.save(buf, format="JPEG", quality=90)
                        return buf.getvalue()
                    except Exception as conv_err:
                        logging.warning(f"Falha ao converter imagem via Pillow: {conv_err}")
                return img_bytes
            status_recusados.append(img_resp.status_code)
        except Exception as e:
            logging.warning(f"Erro ao baixar imagem ({url_img_atual}): {e}")

    foto_telegram = _baixar_foto_do_telegram(imagem_url)
    if foto_telegram:
        return foto_telegram
    if status_recusados:
        logging.info(f"Download direto da foto recusado (status {status_recusados}): {imagem_url}")
    return None


def _resolver_identidade_loja(oportunidade):
    """Resolve nome padronizado da loja, badges e textos de CTA para Telegram e Facebook."""
    loja = _normalizar_nome_loja_item(oportunidade)
    if loja == "Mercado Livre":
        return {
            "loja": "Mercado Livre",
            "badge_tg": "🟡 <b>[MERCADO LIVRE - FULL]</b>",
            "btn_tg": "🛒 VER NO MERCADO LIVRE",
            "badge_fb": "🟡 [MERCADO LIVRE]",
        }
    if loja == "Amazon Brasil":
        return {
            "loja": "Amazon Brasil",
            "badge_tg": "🟠 <b>[AMAZON BR]</b>",
            "btn_tg": "🛒 VER NA AMAZON BRASIL",
            "badge_fb": "🟠 [AMAZON BR]",
        }
    return {
        "loja": "Magalu",
        "badge_tg": "🔵 <b>[MAGALU]</b>",
        "btn_tg": "🛒 GARANTIR OFERTA NO MAGALU",
        "badge_fb": "🔵 [MAGALU]",
    }


def enviar_oportunidade_telegram(bot_token, chat_id, oportunidade, imagem_url=None, preco_antigo=None):
    """
    Publica uma oferta individual no canal do Telegram com foto,
    copy persuasiva, preços formatados e botão de compra direto.
    """
    copy = oportunidade.get("copy_venda", {})
    titulo = copy.get("titulo") or oportunidade.get("nome_produto", "Super Oferta!")
    corpo = copy.get("corpo", "")
    cta = copy.get("cta", "Confira na loja!")
    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    if preco_antigo is None:
        preco_antigo = oportunidade.get("preco_antigo")
    desconto, economia, _ = desconto_loja(preco_atual, preco_antigo)
    url_afiliado = oportunidade.get("url_afiliado", "")
    ident_loja = _resolver_identidade_loja(oportunidade)
    badge = ident_loja["badge_tg"]
    btn_text = ident_loja["btn_tg"]

    # Monta a legenda formatada com HTML suportado pelo Telegram
    selo_radar = ""
    if oportunidade.get("menor_preco_historico"):
        media_ant = float(oportunidade.get("preco_medio_historico") or 0.0)
        if media_ant > preco_atual:
            selo_radar = f"📉 <b>MENOR PREÇO REGISTRADO!</b> (Mediana anterior: R$ {media_ant:.2f})\n"
        else:
            selo_radar = "📉 <b>MENOR PREÇO REGISTRADO!</b>\n"

    texto_caption = f"{badge}\n{selo_radar}🔥 <b>{titulo}</b>\n\n"
    if corpo:
        texto_caption += f"{corpo}\n\n"

    if economia:
        texto_caption += f"❌ De: <s>R$ {float(preco_antigo):.2f}</s>\n"

    texto_caption += f"✅ <b>Por apenas: R$ {preco_atual:.2f}</b>\n"
    if desconto >= 5:
        texto_caption += f"📉 <b>Desconto: {numero_br(desconto)}% OFF</b>\n"
    texto_caption += "\n"
    texto_caption += f"⚡ <i>{cta}</i>"
    if oportunidade.get("legenda_pronta"):
        texto_caption = escape(oportunidade["legenda_pronta"], quote=False)

    # Botão de Ação Inline (Leva direto pro seu link de afiliado)
    reply_markup = None
    if url_afiliado:
        reply_markup = {
            "inline_keyboard": [
                [{"text": btn_text, "url": url_afiliado}]
            ]
        }

    # Tentativa 1: Enviar com a Foto do produto em alta resolução
    if imagem_url:
        # Método 1.1: Baixa e converte para JPEG real (via Pillow) antes do upload multipart
        img_bytes = baixar_imagem_jpeg(imagem_url)
        if img_bytes:
            try:
                url_api = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
                files = {"photo": ("produto.jpg", img_bytes, "image/jpeg")}
                data = {
                    "chat_id": chat_id,
                    "caption": texto_caption,
                    "parse_mode": "HTML",
                }
                if reply_markup:
                    data["reply_markup"] = json.dumps(reply_markup)

                resp = requests.post(url_api, data=data, files=files, timeout=15)
                if resp.status_code == 200:
                    logging.info(f"Oportunidade postada com foto (JPEG convertido) no Telegram: {titulo[:35]}...")
                    return True
                else:
                    logging.warning(f"Telegram retornou status {resp.status_code} no upload da foto: {resp.text}")
            except Exception as e:
                logging.warning(f"Erro no upload da foto ao Telegram: {e}")

        # Método 1.2: Envio direto por URL (caso o upload direto falhe)
        try:
            url_api = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
            payload = {
                "chat_id": chat_id,
                "photo": imagem_url,
                "caption": texto_caption,
                "parse_mode": "HTML",
            }
            if reply_markup:
                payload["reply_markup"] = json.dumps(reply_markup)

            resp = requests.post(url_api, data=payload, timeout=12)
            if resp.status_code == 200:
                logging.info(f"Oportunidade postada com foto (URL) no Telegram: {titulo[:35]}...")
                try:
                    # A última variação é a de maior resolução.
                    _FOTOS_NO_TELEGRAM[imagem_url] = resp.json()["result"]["photo"][-1]["file_id"]
                except (KeyError, IndexError, TypeError, ValueError):
                    logging.warning("Telegram não devolveu a foto do post; Reels/Stories podem pular a oferta.")
                return True
            else:
                logging.warning(f"Telegram retornou status {resp.status_code} na foto via URL: {resp.text}")
        except Exception as e:
            logging.warning(f"Erro ao postar foto por URL no Telegram: {e}")

    # Tentativa 2 (Fallback): Enviar mensagem de texto caso a foto falhe
    try:
        url_api = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": texto_caption,
            "parse_mode": "HTML",
            "disable_web_page_preview": False
        }
        if reply_markup:
            payload["reply_markup"] = json.dumps(reply_markup)

        resp = requests.post(url_api, data=payload, timeout=12)
        if resp.status_code == 200:
            logging.info(f"Oportunidade postada em texto no Telegram: {titulo[:35]}...")
            return True
        else:
            logging.error(f"Erro ao postar texto no Telegram ({resp.status_code}): {resp.text}")
            return False
    except Exception as e:
        logging.error(f"Erro na requisição sendMessage do Telegram: {e}")
        return False


def disparar_canal_telegram(bot_token, chat_id, oportunidades_dict, df_todos_produtos=None, intervalo_segundos=3, max_posts=10, registrar=None):
    """
    Seleciona as Top `max_posts` oportunidades (priorizando mínima histórica e maior queda real)
    e dispara no canal do Telegram, retornando a lista de SKUs publicados para o histórico de 72h.
    """
    skus_postados = []
    if not bot_token or not chat_id:
        logging.warning("Credenciais do Telegram ausentes (TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID). Pulando envio para o canal.")
        return skus_postados

    oportunidades = oportunidades_dict.get("oportunidades", [])
    if not oportunidades:
        logging.info("Nenhuma oportunidade para enviar ao Telegram.")
        return skus_postados

    try:
        max_posts = max(1, int(os.getenv("TELEGRAM_MAX_POSTS", str(max_posts))))
    except ValueError:
        max_posts = 10

    oportunidades_ordenadas = sorted(
        oportunidades,
        key=lambda op: calcular_score_distribuicao(op, perfil="telegram"),
        reverse=True,
    )
    oportunidades_selecionadas = _selecionar_sem_repetir_modelos(oportunidades_ordenadas, max_posts)

    # Indexa imagem_url e preco_antigo por SKU, URL e Nome (evita perder foto se a IA alterar o SKU)
    mapa_por_sku = {}
    mapa_por_url = {}
    mapa_por_nome = {}
    if df_todos_produtos is not None and not df_todos_produtos.empty:
        for _, row in df_todos_produtos.iterrows():
            info = {
                "sku": str(row.get("sku", "")),
                "imagem_url": row.get("imagem_url"),
                "preco_antigo": row.get("preco_antigo")
            }
            sku = info["sku"]
            url_af = str(row.get("url_afiliado", "") or "")
            nome_norm = str(row.get("nome_produto", "") or "").strip().lower()[:40]
            if sku:
                mapa_por_sku[sku] = info
            if url_af:
                mapa_por_url[url_af] = info
            if nome_norm:
                mapa_por_nome[nome_norm] = info

    logging.info(f"🚀 Iniciando postagem de {len(oportunidades_selecionadas)}/{len(oportunidades)} ofertas no Canal do Telegram...")
    sucessos = 0

    for i, op in enumerate(oportunidades_selecionadas):
        sku = str(op.get("sku_selecionado", ""))
        url_op = str(op.get("url_afiliado", "") or "")
        nome_op = str(op.get("nome_produto", "") or "").strip().lower()[:40]

        extra = (
            mapa_por_sku.get(sku) or
            mapa_por_url.get(url_op) or
            mapa_por_nome.get(nome_op) or
            {}
        )
        imagem_url = op.get("imagem_url") or extra.get("imagem_url")
        preco_antigo = op.get("preco_antigo") or extra.get("preco_antigo")
        sku_real = extra.get("sku") or sku

        if enviar_oportunidade_telegram(bot_token, chat_id, op, imagem_url=imagem_url, preco_antigo=preco_antigo):
            sucessos += 1
            if sku_real:
                skus_postados.append(sku_real)
                if registrar:
                    registrar({**op, "sku_selecionado": sku_real}, "telegram")

        if i < len(oportunidades_selecionadas) - 1:
            time.sleep(intervalo_segundos)

    logging.info(f"🎉 Finalizado: {sucessos}/{len(oportunidades_selecionadas)} ofertas publicadas no Telegram com sucesso!")
    return skus_postados


# --- 3.4. Publicação Automática no X (Twitter) ---

def formatar_texto_tweet(oportunidade, preco_antigo=None):
    """
    Formata a oferta no MODO ECONÔMICO para o X (Twitter) (<280 chars):
    SEM URLs ou domínios no texto (evita a taxa de US$ 0,20/post por link,
    reduzindo o custo para ~US$ 0,015/post e melhorando o alcance orgânico).
    """
    copy = oportunidade.get("copy_venda", {})
    titulo_raw = (copy.get("titulo") or oportunidade.get("nome_produto") or "Super Oferta!").strip()
    titulo = (titulo_raw[:85] + "...") if len(titulo_raw) > 88 else titulo_raw

    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    if preco_antigo is None:
        preco_antigo = oportunidade.get("preco_antigo")
    desconto, economia, _ = desconto_loja(preco_atual, preco_antigo)
    url_afiliado = (oportunidade.get("url_afiliado") or "").strip()
    loja = oportunidade.get("loja") or ("Mercado Livre" if "mercadolivre" in url_afiliado.lower() else "Magalu")
    badge = "🟡 [MERCADO LIVRE]" if "mercado" in loja.lower() else "🔵 [MAGALU]"

    linhas = [f"{badge}"]
    if oportunidade.get("menor_preco_historico"):
        media_ant = float(oportunidade.get("preco_medio_historico") or 0.0)
        if media_ant > preco_atual:
            linhas.append(f"📉 MENOR PREÇO REGISTRADO! (Mediana anterior: R$ {media_ant:.2f})")
        else:
            linhas.append("📉 MENOR PREÇO REGISTRADO!")
    linhas.extend([f"🔥 {titulo}", ""])
    if economia:
        linhas.append(f"❌ De: R$ {float(preco_antigo):.2f}")
    if desconto >= 5:
        linhas.append(f"✅ Por: R$ {preco_atual:.2f} ({numero_br(desconto)}% OFF!)")
    else:
        linhas.append(f"✅ Por: R$ {preco_atual:.2f}")

    linhas.extend([
        "",
        "📲 Link da oferta no nosso Telegram: @promosgeektech (link na bio!)",
        "#Promocao #Oferta #Tech #Gamer"
    ])
    return "\n".join(linhas)


def _env_bool_flag(nome, default=False):
    val = os.getenv(nome)
    if val is None or str(val).strip() == "":
        return bool(default)
    return str(val).strip().lower() in ("1", "true", "sim", "yes", "on")


def disparar_x_twitter(oportunidades_dict, df_todos_produtos=None, max_posts=2, intervalo_segundos=8, registrar=None):
    """
    Publica as melhores ofertas da rodada no X (Twitter) em MODO ECONÔMICO:
    foto JPEG + oferta sem URLs no texto (~US$ 0,015/post no Pay-Per-Use).
    Desativado por padrão (X_ENABLED=false).
    """
    if not _env_bool_flag("X_ENABLED", default=False):
        logging.info("🐦 X (Twitter) desativado (X_ENABLED=false). Pulando publicação.")
        return 0

    if not TWEEPY_DISPONIVEL:
        logging.warning("Biblioteca 'tweepy' não instalada. Pulando publicação no X (Twitter).")
        return

    api_key = os.getenv("X_API_KEY")
    api_secret = os.getenv("X_API_SECRET")
    access_token = os.getenv("X_ACCESS_TOKEN")
    access_token_secret = os.getenv("X_ACCESS_TOKEN_SECRET")

    if not all([api_key, api_secret, access_token, access_token_secret]):
        logging.warning("Credenciais do X ausentes (X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET). Pulando envio para o X.")
        return

    oportunidades = oportunidades_dict.get("oportunidades", [])
    if not oportunidades:
        logging.info("Nenhuma oportunidade para publicar no X.")
        return

    try:
        max_posts = int(os.getenv("X_MAX_POSTS", str(max_posts)))
    except ValueError:
        max_posts = 2

    # Indexa imagem_url e preco_antigo do catálogo completo
    mapa_por_sku, mapa_por_url, mapa_por_nome = {}, {}, {}
    if df_todos_produtos is not None and not df_todos_produtos.empty:
        for _, row in df_todos_produtos.iterrows():
            info = {
                "imagem_url": row.get("imagem_url"),
                "preco_antigo": row.get("preco_antigo"),
            }
            sku = str(row.get("sku", ""))
            url_af = str(row.get("url_afiliado", "") or "")
            nome_norm = str(row.get("nome_produto", "") or "").strip().lower()[:40]
            if sku:
                mapa_por_sku[sku] = info
            if url_af:
                mapa_por_url[url_af] = info
            if nome_norm:
                mapa_por_nome[nome_norm] = info

    # Seleciona as Top N ofertas (score unificado Alpha-Profit + nicho Gamestore)
    selecionadas = sorted(
        oportunidades,
        key=lambda op: calcular_score_distribuicao(op, perfil="telegram"),
        reverse=True,
    )[:max_posts]

    try:
        # API v1.1 usada para upload de mídia (foto)
        auth_v1 = tweepy.OAuth1UserHandler(api_key, api_secret, access_token, access_token_secret)
        api_v1 = tweepy.API(auth_v1)

        # API v2 usada para criação dos tweets
        client_v2 = tweepy.Client(
            consumer_key=api_key,
            consumer_secret=api_secret,
            access_token=access_token,
            access_token_secret=access_token_secret
        )
    except Exception as e:
        logging.error(f"Erro ao autenticar na API do X (Twitter): {e}")
        return

    logging.info(f"🐦 Iniciando publicação das Top {len(selecionadas)} ofertas no X (Twitter)...")
    sucessos = 0

    for i, op in enumerate(selecionadas):
        sku = str(op.get("sku_selecionado", ""))
        url_op = str(op.get("url_afiliado", "") or "")
        nome_op = str(op.get("nome_produto", "") or "").strip().lower()[:40]
        extra = mapa_por_sku.get(sku) or mapa_por_url.get(url_op) or mapa_por_nome.get(nome_op) or {}

        imagem_url = op.get("imagem_url") or extra.get("imagem_url")
        preco_antigo = op.get("preco_antigo") or extra.get("preco_antigo")
        texto_tweet = formatar_texto_tweet(op, preco_antigo=preco_antigo)

        media_ids = None
        if imagem_url:
            img_bytes = baixar_imagem_jpeg(imagem_url)
            if img_bytes:
                try:
                    media = api_v1.media_upload(filename="produto.jpg", file=BytesIO(img_bytes))
                    media_ids = [media.media_id]
                except Exception as media_err:
                    logging.warning(f"Falha no upload de imagem para o X (postando sem foto): {media_err}")

        try:
            resposta = client_v2.create_tweet(text=texto_tweet, media_ids=media_ids)
            if not (resposta.data or {}).get("id"):
                logging.warning("X não confirmou o ID da publicação.")
                continue
            if registrar:
                registrar(op, "x.feed")
            sucessos += 1
            logging.info(f"Tweet {sucessos}/{len(selecionadas)} publicado no X com sucesso!")
        except tweepy.TooManyRequests:
            logging.warning("Limite de requisições da API do X (HTTP 429) atingido. Encerrando envios no X nesta rodada.")
            break
        except Exception as tweet_err:
            logging.error(f"Erro ao publicar tweet no X: {tweet_err}")

        if i < len(selecionadas) - 1:
            time.sleep(intervalo_segundos)

    logging.info(f"🐦 Finalizado no X: {sucessos}/{len(selecionadas)} tweets publicados!")
    return sucessos


# --- 3.4.5. Publicação Automática no Threads (Meta) ---

def formatar_texto_threads(oportunidade, preco_antigo=None):
    """
    Formata a oferta para o Threads (limite de 500 caracteres),
    incluindo copy persuasiva, preço De/Por, desconto, link de afiliado direto
    (zero taxa de link no Threads!) e chamada para o canal do Telegram.
    """
    copy = oportunidade.get("copy_venda", {})
    titulo = (copy.get("titulo") or oportunidade.get("nome_produto") or "Super Oferta!").strip()
    corpo = (copy.get("corpo") or "").strip()
    url_afiliado = (oportunidade.get("url_afiliado") or "").strip()
    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    if preco_antigo is None:
        preco_antigo = oportunidade.get("preco_antigo")
    desconto, economia, _ = desconto_loja(preco_atual, preco_antigo)
    badge = _resolver_identidade_loja(oportunidade)["badge_fb"]

    linhas = [f"{badge}"]
    if oportunidade.get("menor_preco_historico"):
        media_ant = float(oportunidade.get("preco_medio_historico") or 0.0)
        if media_ant > preco_atual:
            linhas.append(f"📉 MENOR PREÇO REGISTRADO! (Mediana anterior: R$ {media_ant:.2f})")
        else:
            linhas.append("📉 MENOR PREÇO REGISTRADO!")
    linhas.extend([f"🔥 {titulo}", ""])
    if corpo:
        linhas.append(corpo[:140])
        linhas.append("")

    if economia:
        linhas.append(f"❌ De: R$ {float(preco_antigo):.2f}")
    if desconto >= 5:
        linhas.append(f"✅ Por: R$ {preco_atual:.2f} ({numero_br(desconto)}% OFF!)")
    else:
        linhas.append(f"✅ Por: R$ {preco_atual:.2f}")

    if url_afiliado:
        linhas.extend(["", f"🛒 Compre aqui: {url_afiliado}"])

    linhas.extend(["", "📢 Mais ofertas no Telegram: @promosgeektech"])
    texto = "\n".join(linhas)
    return texto[:495]


def disparar_threads(oportunidades_dict, df_todos_produtos=None, max_posts=5, intervalo_segundos=6, registrar=None):
    """
    Publica as melhores ofertas da rodada no Threads via API oficial da Meta (100% gratuita).
    Desativado por padrão (THREADS_ENABLED=false).
    """
    if not _env_bool_flag("THREADS_ENABLED", default=False):
        logging.info("🧵 Threads desativado (THREADS_ENABLED=false). Pulando publicação.")
        return 0

    access_token = os.getenv("THREADS_ACCESS_TOKEN")
    if not access_token:
        logging.warning("Credencial THREADS_ACCESS_TOKEN ausente. Pulando publicação no Threads.")
        return

    oportunidades = oportunidades_dict.get("oportunidades", [])
    if not oportunidades:
        logging.info("Nenhuma oportunidade para publicar no Threads.")
        return

    try:
        max_posts = int(os.getenv("THREADS_MAX_POSTS", str(max_posts)))
    except ValueError:
        max_posts = 5

    # Descobre o USER_ID automaticamente pelo endpoint /me caso não esteja no ambiente
    user_id = os.getenv("THREADS_USER_ID")
    if not user_id:
        try:
            me_resp = requests.get(
                "https://graph.threads.net/v1.0/me",
                params={"fields": "id,username", "access_token": access_token},
                timeout=12
            )
            if me_resp.status_code == 200:
                me_data = me_resp.json()
                user_id = me_data.get("id")
                logging.info(f"🧵 Threads autenticado como @{me_data.get('username', 'desconhecido')} (ID: {user_id})")
            else:
                logging.error(f"Erro ao autenticar no Threads (/me): {me_resp.status_code} - {me_resp.text}")
                return
        except Exception as e:
            logging.error(f"Exceção ao consultar /me do Threads: {e}")
            return

    # Indexa imagem_url e preco_antigo do catálogo completo
    mapa_por_sku, mapa_por_url, mapa_por_nome = {}, {}, {}
    if df_todos_produtos is not None and not df_todos_produtos.empty:
        for _, row in df_todos_produtos.iterrows():
            info = {
                "imagem_url": row.get("imagem_url"),
                "preco_antigo": row.get("preco_antigo"),
            }
            sku = str(row.get("sku", ""))
            url_af = str(row.get("url_afiliado", "") or "")
            nome_norm = str(row.get("nome_produto", "") or "").strip().lower()[:40]
            if sku:
                mapa_por_sku[sku] = info
            if url_af:
                mapa_por_url[url_af] = info
            if nome_norm:
                mapa_por_nome[nome_norm] = info

    # Seleciona as Top N ofertas (score unificado Alpha-Profit + nicho Gamestore)
    selecionadas = sorted(
        oportunidades,
        key=lambda op: calcular_score_distribuicao(op, perfil="telegram"),
        reverse=True,
    )[:max_posts]

    logging.info(f"🧵 Iniciando publicação das Top {len(selecionadas)} ofertas no Threads...")
    sucessos = 0

    for i, op in enumerate(selecionadas):
        sku = str(op.get("sku_selecionado", ""))
        url_op = str(op.get("url_afiliado", "") or "")
        nome_op = str(op.get("nome_produto", "") or "").strip().lower()[:40]
        extra = mapa_por_sku.get(sku) or mapa_por_url.get(url_op) or mapa_por_nome.get(nome_op) or {}

        imagem_url = op.get("imagem_url") or extra.get("imagem_url")
        preco_antigo = op.get("preco_antigo") or extra.get("preco_antigo")
        texto_post = formatar_texto_threads(op, preco_antigo=preco_antigo)

        creation_id = None
        usou_imagem = False

        # Passo 1A: Tenta criar container de IMAGEM se a URL for JPEG/PNG pública
        if imagem_url and any(imagem_url.lower().split("?")[0].endswith(ext) for ext in (".jpg", ".jpeg", ".png")):
            try:
                resp_img = requests.post(
                    f"https://graph.threads.net/v1.0/{user_id}/threads",
                    data={
                        "media_type": "IMAGE",
                        "image_url": imagem_url,
                        "text": texto_post,
                        "access_token": access_token,
                    },
                    timeout=15
                )
                if resp_img.status_code == 200 and resp_img.json().get("id"):
                    creation_id = resp_img.json()["id"]
                    usou_imagem = True
                else:
                    logging.warning(f"Threads container IMAGE falhou ({resp_img.status_code}), usando fallback TEXT: {resp_img.text}")
            except Exception as e:
                logging.warning(f"Erro ao criar container IMAGE no Threads: {e}")

        # Passo 1B (Fallback): Cria container de TEXTO com link_attachment
        if not creation_id:
            try:
                payload_txt = {
                    "media_type": "TEXT",
                    "text": texto_post,
                    "access_token": access_token,
                }
                if url_op:
                    payload_txt["link_attachment"] = url_op
                resp_txt = requests.post(
                    f"https://graph.threads.net/v1.0/{user_id}/threads",
                    data=payload_txt,
                    timeout=15
                )
                if resp_txt.status_code == 200 and resp_txt.json().get("id"):
                    creation_id = resp_txt.json()["id"]
                else:
                    logging.error(f"Erro ao criar container TEXT no Threads ({resp_txt.status_code}): {resp_txt.text}")
                    continue
            except Exception as e:
                logging.error(f"Exceção ao criar container TEXT no Threads: {e}")
                continue

        # Aguarda a Meta processar a mídia antes de publicar
        time.sleep(5 if usou_imagem else 2)

        # Passo 2: Publica o container
        try:
            pub_resp = requests.post(
                f"https://graph.threads.net/v1.0/{user_id}/threads_publish",
                data={
                    "creation_id": creation_id,
                    "access_token": access_token,
                },
                timeout=15
            )
            if pub_resp.status_code == 200 and pub_resp.json().get("id"):
                if registrar:
                    registrar(op, "threads.feed")
                sucessos += 1
                tipo = "foto" if usou_imagem else "texto+link"
                logging.info(f"Threads {sucessos}/{len(selecionadas)} publicado ({tipo}) com sucesso!")
            else:
                logging.error(f"Erro ao publicar no Threads ({pub_resp.status_code}): {pub_resp.text}")
        except Exception as e:
            logging.error(f"Exceção ao publicar no Threads: {e}")

        if i < len(selecionadas) - 1:
            time.sleep(intervalo_segundos)

    logging.info(f"🧵 Finalizado no Threads: {sucessos}/{len(selecionadas)} posts publicados!")
    return sucessos


TETO_JOGO_MIDIA_FISICA = 250.0
FAIXA_NOBRE_JOGO_MIN = 100.0
CESTA_TOTAL_IA_PADRAO = 12
PAUTAS_QUENTES_GAMES_PADRAO = (
    r"\bgta\s*(?:vi|6)\b",
    r"\bgrand\s+theft\s+auto\s*(?:vi|6)\b",
)

_RE_EXCLUSAO_JOGO_MIDIA_FISICA = re.compile(
    r"\b(?:"
    r"controle|joystick|gamepad|dualsense|dualshock|joy-?con|"
    r"headset|fone|earbud|tws|microfone|webcam|mouse|mousepad|teclado|monitor|"
    r"ssd|nvme|hd\s+externo|pendrive|cartao\s+de\s+memoria|microsd|"
    r"placa\s+de\s+video|placa[- ]mae|memoria\s+ram|processador|gabinete|"
    r"cooler|watercooler|notebook|computador|pc\s+gamer|"
    r"smartphone|celular|iphone|galaxy|tablet|smartwatch|roteador|starlink|"
    r"caixa\s+de\s+som|soundbar|volante|pedais|cockpit|cadeira|"
    r"mesa\s+gamer|mesa\s+digitalizadora|suporte|base\s+carregadora|dock|"
    r"estacao\s+de\s+carregamento|pilha|bateria|capa\s+para|bolsa|mochila|"
    r"pelicula|cabo|adaptador|hub\s+usb|"
    r"action\s+figure|funko|boneco|estatueta|pelucia|"
    r"gift\s+card|cartao\s+presente|assinatura|game\s+pass|ps\s+plus|"
    r"steam\s+deck|rog\s+ally|huion|wacom|taramps|vivensis|soundsticks|"
    r"caneca|camiseta|poster"
    r")\b"
)

_RE_MARCADOR_EXPLICITO_JOGO = re.compile(
    r"\b(?:"
    r"jogo|jogos|midia\s+fisica|fisico|fisica|code\s+in\s+box|steelbook|"
    r"videogame|game\s+of\s+the\s+year|goty|remastered|director'?s?\s+cut|"
    r"bundle\s+fisico|"
    r"edicao\s+(?:limitada|deluxe|standard|definitiva|completa|especial|colecionador|harmony|premium)|"
    r"(?:harmony|premium|definitive|deluxe|collector'?s?)\s+edition"
    r")\b"
)

_RE_CONSOLE_STANDALONE = re.compile(
    r"\b(?:playstation\s*5|ps5)\s*(?:slim|pro)\b|\bnintendo\s*switch\s*(?:oled|lite)\b"
)

_RE_PLATAFORMA_JOGO = re.compile(
    r"\b(?:"
    r"ps5|ps4|ps3|playstation\s*[345]|"
    r"xbox\s*(?:one|series(?:\s*[sx](?:/[sx])?)?|360)|"
    r"nintendo\s*switch\s*2?|switch\s*2|para\s+switch"
    r")\b"
)

_RE_CAPACIDADE_CONSOLE = re.compile(
    r"\b(?:512\s*gb|825\s*gb|1\s*tb|2\s*tb|edicao\s+digital|digital\s+edition|com\s+leitor)\b"
)

_RE_FRANQUIA_GAME = re.compile(
    r"\b(?:"
    r"zelda|mario|pokemon|gta|grand\s+theft\s+auto|fifa|ea\s+sports\s+fc|ea\s+fc|"
    r"red\s+dead|last\s+of\s+us|god\s+of\s+war|spider-?man|wolverine|"
    r"elden\s+ring|dark\s+souls|resident\s+evil|assassin'?s?\s+creed|"
    r"call\s+of\s+duty|battlefield|minecraft|madden|nba\s+2k|cyberpunk|witcher|"
    r"final\s+fantasy|octopath|onimusha|horizon|ghost\s+of\s+tsushima|"
    r"stellar\s+blade|watch\s+dogs|overwatch|lego|plants\s+vs|disney\s+infinity|"
    r"metal\s+gear|silent\s+hill|street\s+fighter|mortal\s+kombat|tekken|"
    r"gran\s+turismo|forza|halo|hogwarts|diablo|baldur|monster\s+hunter|"
    r"persona|metaphor|astro\s+bot|bloodborne|sekiro|death\s+stranding|"
    r"alan\s+wake|doom|fallout|skyrim|star\s+wars|fc\s+2[4-9]|"
    r"007\s+first\s+light|rainbow\s+six"
    r")\b"
)


def _normalizar_texto_classificacao(texto):
    import unicodedata

    bruto = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(ch for ch in bruto if not unicodedata.combining(ch)).strip()


def _obter_teto_jogo_midia_fisica():
    bruto = os.getenv("TETO_JOGO_MIDIA_FISICA", "").strip()
    if not bruto:
        return TETO_JOGO_MIDIA_FISICA
    try:
        val = float(bruto.replace(",", "."))
        return val if val > 0 else TETO_JOGO_MIDIA_FISICA
    except ValueError:
        return TETO_JOGO_MIDIA_FISICA


def _obter_cesta_total_ia():
    bruto = os.getenv("ALPHA_PROFIT_CESTA_TOTAL", "").strip()
    if not bruto:
        return CESTA_TOTAL_IA_PADRAO
    try:
        val = int(bruto)
        return val if val >= 1 else CESTA_TOTAL_IA_PADRAO
    except ValueError:
        return CESTA_TOTAL_IA_PADRAO


def _extrair_nome_e_categoria(item):
    if isinstance(item, dict):
        copy = item.get("copy_venda") if isinstance(item.get("copy_venda"), dict) else {}
        nome = str(item.get("nome_produto") or copy.get("titulo") or "").strip()
        cat = str(item.get("categoria") or "").strip()
    else:
        nome = str(item or "").strip()
        cat = ""
    return _normalizar_texto_classificacao(nome), _normalizar_texto_classificacao(cat)


def eh_pauta_quente_game(item):
    """Identifica mega-lançamentos/pautas quentes (ex.: GTA VI / GTA 6) liberados acima do teto."""
    nome, _ = _extrair_nome_e_categoria(item)
    if not nome or _RE_EXCLUSAO_JOGO_MIDIA_FISICA.search(nome):
        return False
    if any(re.search(pat, nome) for pat in PAUTAS_QUENTES_GAMES_PADRAO):
        return True
    extras_env = os.getenv("PAUTAS_QUENTES_GAMES", "").strip()
    if extras_env:
        for termo in extras_env.split(","):
            t_norm = _normalizar_texto_classificacao(termo)
            if t_norm and re.search(rf"\b{re.escape(t_norm)}\b", nome):
                return True
    return False


def eh_jogo_midia_fisica(item):
    """Classifica se o produto é jogo em mídia física (excluindo consoles, periféricos e colecionáveis)."""
    nome, cat = _extrair_nome_e_categoria(item)
    if not nome:
        return False
    if _RE_EXCLUSAO_JOGO_MIDIA_FISICA.search(nome):
        return False

    tem_marcador_explicito = bool(_RE_MARCADOR_EXPLICITO_JOGO.search(nome))
    if re.search(r"\bconsole\b", nome) and not tem_marcador_explicito:
        return False
    if _RE_CONSOLE_STANDALONE.search(nome):
        return False
    if _RE_PLATAFORMA_JOGO.search(nome) and _RE_CAPACIDADE_CONSOLE.search(nome) and not tem_marcador_explicito:
        return False

    if tem_marcador_explicito:
        return True
    if _RE_PLATAFORMA_JOGO.search(nome):
        return True
    if _RE_FRANQUIA_GAME.search(nome) and ("game" in cat or eh_pauta_quente_game(item)):
        return True
    return False


def jogo_bloqueado_por_teto(item, teto_jogo=None):
    """Retorna True para jogo em mídia física acima do teto que não seja pauta quente."""
    if not isinstance(item, dict):
        return False
    teto = _obter_teto_jogo_midia_fisica() if teto_jogo is None else float(teto_jogo)
    try:
        preco = float(item.get("preco_atual", 0.0) or 0.0)
    except (TypeError, ValueError):
        preco = 0.0
    if preco <= teto:
        return False
    if not eh_jogo_midia_fisica(item):
        return False
    return not eh_pauta_quente_game(item)


def aplicar_filtro_cesta_ofertas(produtos, teto_jogo=None, exigir_oferta_real=True):
    """
    Aplica o teto rígido de R$ 250 para jogos em mídia física (preservando pautas quentes
    como GTA VI), descarta itens fora de nicho e evita preencher cota com oferta sem desconto real.
    """
    is_df = hasattr(produtos, "iterrows")
    if is_df and produtos.empty:
        return produtos
    if not is_df and not produtos:
        return produtos

    linhas = produtos.to_dict(orient="records") if is_df else list(produtos)
    teto = _obter_teto_jogo_midia_fisica() if teto_jogo is None else float(teto_jogo)

    stats = {
        "jogos_bloqueados": 0,
        "pautas_quentes": 0,
        "fora_nicho": 0,
        "sem_desconto": 0,
    }
    mascara = []
    for item in linhas:
        if jogo_bloqueado_por_teto(item, teto_jogo=teto):
            stats["jogos_bloqueados"] += 1
            mascara.append(False)
            continue
        if _bonus_nicho_gamestore(item) < 0:
            stats["fora_nicho"] += 1
            mascara.append(False)
            continue
        eh_quente = eh_pauta_quente_game(item)
        if eh_quente:
            stats["pautas_quentes"] += 1
            mascara.append(True)
            continue
        if exigir_oferta_real:
            is_min = item.get("menor_preco_historico") is True
            try:
                desc_f = max(0.0, float(item.get("percentual_desconto", 0.0) or 0.0))
            except (TypeError, ValueError):
                desc_f = 0.0
            try:
                queda_f = max(0.0, float(item.get("queda_real_percent", 0.0) or 0.0))
            except (TypeError, ValueError):
                queda_f = 0.0
            try:
                preco_f = float(item.get("preco_atual", 0.0) or 0.0)
            except (TypeError, ValueError):
                preco_f = 0.0
            desc_efetivo = max(desc_f, queda_f)
            if (not is_min and desc_efetivo < 5.0) or (preco_f > 500.0 and not is_min and desc_efetivo < 8.0):
                stats["sem_desconto"] += 1
                mascara.append(False)
                continue
        mascara.append(True)

    elegiveis_n = sum(mascara)
    logging.info(
        "Filtro de cesta (teto jogos R$ %.2f): %d/%d elegíveis | "
        "jogos>teto=%d | pautas_quentes=%d | fora_nicho=%d | sem_desconto=%d",
        teto,
        elegiveis_n,
        len(linhas),
        stats["jogos_bloqueados"],
        stats["pautas_quentes"],
        stats["fora_nicho"],
        stats["sem_desconto"],
    )
    if is_df:
        return produtos.loc[mascara].copy()
    return [item for item, ok in zip(linhas, mascara) if ok]


def aplicar_filtro_queda_real(produtos, min_dias=5, min_queda=5.0, max_quentes=1):
    """
    Mantém só itens com pelo menos `min_dias` de histórico e preço `min_queda`% abaixo da mediana.
    O desconto anunciado pela loja não conta. Pautas quentes sem queda ocupam até `max_quentes` vagas.
    """
    is_df = hasattr(produtos, "iterrows")
    linhas = produtos.to_dict(orient="records") if is_df else list(produtos or [])

    mascara = []
    quentes = 0
    for item in linhas:
        dias = item.get("dias_observados") or 0
        queda = item.get("queda_real_percent") or 0.0
        comprovada = dias >= min_dias and queda >= min_queda
        if not comprovada and quentes < max_quentes and eh_pauta_quente_game(item):
            quentes += 1
            comprovada = True
        mascara.append(comprovada)

    logging.info(
        "Filtro de queda real (>=%.0f%% abaixo da mediana, >=%d dias): %d/%d elegíveis | pautas_quentes=%d",
        min_queda, min_dias, sum(mascara), len(linhas), quentes,
    )
    if is_df:
        return produtos.loc[mascara].copy()
    return [item for item, ok in zip(linhas, mascara) if ok]


def _bonus_nicho_gamestore(op):
    """
    Calcula bônus/penalidade de aderência à marca Gamestore (Games, Hardware Gamer & Áudio)
    para garantir que Reels, Stories e Feed da Página nunca desperdicem destaque com itens
    fora do nicho (ex: fechadura, cadeado, vitrola, eletrodomésticos).
    """
    copy = op.get("copy_venda", {})
    texto = " ".join([
        str(op.get("nome_produto", "") or ""),
        str(op.get("categoria", "") or ""),
        str(copy.get("titulo", "") or ""),
    ]).lower()

    termos_fora_nicho = [
        "fechadura", "cadeado", "vitrola", "camera wi-fi", "câmera wi-fi",
        "lampada", "lâmpada", "tomada", "interruptor", "geladeira",
        "fritadeira", "panela", "aspirador", "cafeteira", "ventilador", "chaleira",
        "lixeira", "dispenser", "saboneteira", "baba", "babá", "banheiro", "cozinha",
        "fralda", "detergente", "sabao", "sabão", "shampoo", "creme dental",
        "camiseta", "tenis", "tênis", "colchao", "colchão", "travesseiro",
        "whey", "creatina", "suplemento", "perfume",
        "taramps", "mesa de som", "modulo amplificador", "módulo amplificador",
        "caixa amplificada", "torre de som", "vivensis", "som automotivo",
        "subwoofer automotivo", "corneta", "driver corneta",
        "microfone karaokê", "microfone karaoke",
    ]
    if any(t in texto for t in termos_fora_nicho):
        return -150.0

    termos_gamer_forte = [
        "ps5", "ps4", "playstation", "xbox", "nintendo", "switch", "gamer",
        "headset", "controle", "joystick", "dualsense", "ssd", "nvme",
        "mouse", "teclado", "mecanico", "mecânico", "monitor", "rtx", "gtx",
        "placa de video", "placa de vídeo", "console", "jogo", "gta", "fifa",
        "ea fc", "call of duty", "dark souls", "halo", "red dead", "hyperx",
        "logitech", "razer", "corsair", "redragon", "fifine", "havit",
        "jbl", "fone", "bluetooth", "tws", "notebook", "gabinete", "ram"
    ]
    if any(t in texto for t in termos_gamer_forte):
        return 180.0

    cat = str(op.get("categoria", "") or "").lower()
    if any(c in cat for c in ("game", "informática", "informatica", "áudio", "audio", "tech")):
        return 90.0

    return 0.0


# --- 3.4.6. Publicação Automática na Página do Facebook (Foto Limpa + Link no 1º Comentário) ---

def formatar_texto_facebook(oportunidade, preco_antigo=None):
    """
    Formata a legenda da oferta para Página do Facebook SEM link externo no post principal
    (estratégia anti-restrição de alcance da Meta; o link vai automaticamente no 1º comentário).
    """
    if oportunidade.get("legenda_pronta"):
        aviso = "\n👇 Link no 1º comentário." if oportunidade.get("url_afiliado") else ""
        return f"{oportunidade['legenda_pronta']}{aviso}"
    copy = oportunidade.get("copy_venda", {})
    titulo = (copy.get("titulo") or oportunidade.get("nome_produto") or "Super Oferta!").strip()
    corpo = (copy.get("corpo") or "").strip()
    cta = (copy.get("cta") or "Aproveite antes que o preço suba!").strip()
    url_afiliado = (oportunidade.get("url_afiliado") or "").strip()
    preco_atual = float(oportunidade.get("preco_atual", 0.0) or 0.0)
    if preco_antigo is None:
        preco_antigo = oportunidade.get("preco_antigo")
    desconto, economia, _ = desconto_loja(preco_atual, preco_antigo)
    badge = _resolver_identidade_loja(oportunidade)["badge_fb"]

    linhas = [f"{badge}"]
    if oportunidade.get("menor_preco_historico"):
        media_ant = float(oportunidade.get("preco_medio_historico") or 0.0)
        if media_ant > preco_atual:
            linhas.append(f"📉 MENOR PREÇO REGISTRADO! (Mediana anterior: R$ {media_ant:.2f})")
        else:
            linhas.append("📉 MENOR PREÇO REGISTRADO!")
    linhas.extend([f"🔥 {titulo}", ""])
    if corpo:
        linhas.extend([corpo, ""])

    if economia:
        linhas.append(f"❌ De: R$ {float(preco_antigo):.2f}")
    if desconto >= 5:
        linhas.append(f"✅ Por apenas: R$ {preco_atual:.2f} ({numero_br(desconto)}% OFF!)")
    else:
        linhas.append(f"✅ Por apenas: R$ {preco_atual:.2f}")

    linhas.extend([
        "",
        f"⚡ {cta}",
        "👇 Link direto da oferta no 1º comentário!",
        "📢 Mais promoções diárias no Telegram: @promosgeektech",
        "",
        "#Promocao #Oferta #Desconto #Tech #Gamer"
    ])
    return "\n".join(linhas)


def disparar_facebook_page(oportunidades_dict, df_todos_produtos=None, max_posts=1, intervalo_segundos=6, registrar=None):
    """
    Publica as melhores ofertas na Página do Facebook via Meta Graph API (100% gratuito):
      1. Sobe foto JPEG real (via Pillow, funciona para ML e Magalu) com legenda limpa (SEM link).
      2. Publica o link de afiliado automaticamente no 1º comentário para maximizar alcance orgânico.
    Registra cada post criado e conta somente entregas com comentário confirmado.
    """
    oportunidades = oportunidades_dict.get("oportunidades", [])
    if not oportunidades:
        logging.info("Nenhuma oportunidade para publicar no Facebook.")
        return 0

    try:
        max_posts = max(1, int(os.getenv("FACEBOOK_MAX_POSTS", str(max_posts))))
    except ValueError:
        max_posts = 1

    page_id, page_token = resolver_pagina()
    if not page_id:
        return 0

    # Indexa imagem_url e preco_antigo do catálogo completo
    mapa_por_sku, mapa_por_url, mapa_por_nome = {}, {}, {}
    if df_todos_produtos is not None and not df_todos_produtos.empty:
        for _, row in df_todos_produtos.iterrows():
            info = {
                "imagem_url": row.get("imagem_url"),
                "preco_antigo": row.get("preco_antigo"),
            }
            sku = str(row.get("sku", ""))
            url_af = str(row.get("url_afiliado", "") or "")
            nome_norm = str(row.get("nome_produto", "") or "").strip().lower()[:40]
            if sku:
                mapa_por_sku[sku] = info
            if url_af:
                mapa_por_url[url_af] = info
            if nome_norm:
                mapa_por_nome[nome_norm] = info

    # Seleciona as Top N ofertas (score unificado Alpha-Profit + nicho Gamestore)
    selecionadas = sorted(
        oportunidades,
        key=lambda op: calcular_score_distribuicao(op, perfil="facebook"),
        reverse=True
    )[:max_posts]

    logging.info(f"📘 Iniciando publicação das Top {len(selecionadas)} ofertas na Página do Facebook...")
    sucessos = 0

    for i, op in enumerate(selecionadas):
        sku = str(op.get("sku_selecionado", ""))
        url_op = str(op.get("url_afiliado", "") or "").strip()
        nome_op = str(op.get("nome_produto", "") or "").strip().lower()[:40]
        extra = mapa_por_sku.get(sku) or mapa_por_url.get(url_op) or mapa_por_nome.get(nome_op) or {}

        imagem_url = op.get("imagem_url") or extra.get("imagem_url")
        preco_antigo = op.get("preco_antigo") or extra.get("preco_antigo")
        legenda = formatar_texto_facebook(op, preco_antigo=preco_antigo)

        post_id = None

        # Passo 1A: Publica com foto JPEG (upload multipart direto — funciona até para .webp do ML)
        if imagem_url:
            img_bytes = baixar_imagem_jpeg(imagem_url)
            if img_bytes:
                try:
                    resp_photo = requests.post(
                        f"https://graph.facebook.com/v21.0/{page_id}/photos",
                        data={
                            "caption": legenda,
                            "published": "true",
                            "access_token": page_token,
                        },
                        files={"source": ("produto.jpg", img_bytes, "image/jpeg")},
                        timeout=20
                    )
                    if resp_photo.status_code == 200:
                        data_p = resp_photo.json()
                        post_id = data_p.get("post_id") or data_p.get("id")
                        if not post_id:
                            logging.warning("Facebook: foto sem ID. Não será reenviada.")
                            continue
                    elif 400 <= resp_photo.status_code < 500:
                        logging.warning("Facebook /photos rejeitou a foto (%s), tentando /feed.", resp_photo.status_code)
                    else:
                        logging.warning("Facebook /photos sem confirmação. A foto não será reenviada.")
                        continue
                except Exception:
                    logging.warning("Erro ao subir foto no Facebook. A foto não será reenviada.")
                    continue

        # Passo 1B (Fallback): Publica texto no /feed caso a foto falhe
        if not post_id:
            try:
                resp_feed = requests.post(
                    f"https://graph.facebook.com/v21.0/{page_id}/feed",
                    data={
                        "message": legenda,
                        "access_token": page_token,
                    },
                    timeout=15
                )
                post_id = resp_feed.json().get("id") if resp_feed.status_code == 200 else None
            except Exception:
                logging.error("Erro ao publicar no /feed do Facebook.")
                continue

        if not post_id:
            logging.warning("Facebook: publicação no /feed sem ID confirmado.")
            continue
        logging.info("Facebook: post criado (post_id=%s).", post_id)
        if registrar:
            registrar(op, "facebook.feed")
        mensagem = f"🛒 Garanta a oferta aqui: {url_op}" if url_op else ""
        if publicar_comentario(post_id, page_token, mensagem):
            sucessos += 1

        if i < len(selecionadas) - 1:
            time.sleep(intervalo_segundos)

    logging.info(f"📘 Finalizado no Facebook: {sucessos}/{len(selecionadas)} posts com link confirmado!")
    return sucessos


def formatar_legenda_top3_facebook(ofertas):
    """Monta legenda limpa (SEM URLs) para o post multi-foto Top 3 Achados da noite no Facebook Gamestore."""
    linhas = [
        "📊 RADAR DE PREÇOS • TOP 3 ACHADOS DA NOITE",
        "O radar compara os preços com o histórico disponível.",
        "",
    ]
    for idx, item in enumerate(list(ofertas or [])[:3], start=1):
        op = item[0] if isinstance(item, (tuple, list)) else item
        preco_ant = item[2] if isinstance(item, (tuple, list)) and len(item) >= 3 else (op or {}).get("preco_antigo")
        copy = (op or {}).get("copy_venda", {}) or {}
        nome = re.sub(r"https?://\S+", "", str(copy.get("titulo") or (op or {}).get("nome_produto") or f"Oferta #{idx}")).strip()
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
        selo = " • 📉 Mínima observada" if (op or {}).get("menor_preco_historico") else ""
        _, eco_val, eco_ok = desconto_loja(preco_atual, preco_ant)
        eco_txt = f" (economia de R$ {numero_br(eco_val)})" if eco_ok else ""
        linhas.append(f"{idx}. {nome} — R$ {preco_atual:.2f}{eco_txt} [{loja_tag}{selo}]")

    linhas.extend([
        "",
        "💬 Os 3 links oficiais com rastreamento estão no 1º comentário abaixo!",
        "📢 Alertas mais rápidos às 10h, 15h e 20h no Telegram: @promosgeektech",
        "",
        "#RadarDePrecos #SetupGamer #HardwareBR #PromocaoGamer #OfertasTech #Gamestore",
    ])
    return "\n".join(linhas)


def formatar_comentario_links_top3_facebook(ofertas):
    """Monta o 1º comentário com os 3 links oficiais de afiliado do Top 3 Noturno."""
    emojis = ("1️⃣", "2️⃣", "3️⃣")
    linhas = ["🛒 Links oficiais dos Top 3 Achados da Noite:"]
    links_adicionados = 0
    for idx, item in enumerate(list(ofertas or [])[:3]):
        op = item[0] if isinstance(item, (tuple, list)) else item
        url_op = (
            item[3]
            if isinstance(item, (tuple, list)) and len(item) >= 4 and item[3]
            else (op or {}).get("url_afiliado")
        )
        url_limpa = str(url_op or "").strip()
        if not url_limpa:
            continue
        copy = (op or {}).get("copy_venda", {}) or {}
        nome = str(copy.get("titulo") or (op or {}).get("nome_produto") or f"Oferta #{idx + 1}").strip()
        if len(nome) > 55:
            nome = nome[:52].rsplit(" ", 1)[0] + "..."
        preco_atual = float((op or {}).get("preco_atual", 0.0) or 0.0)
        preco_txt = f" (R$ {preco_atual:.2f})" if preco_atual > 0 else ""
        linhas.append(f"{emojis[idx]} {nome}{preco_txt}: {url_limpa}")
        links_adicionados += 1
    return "\n".join(linhas) if links_adicionados > 0 else ""


def publicar_top3_noite_facebook(
    page_id,
    page_token,
    slides_paths,
    ofertas_escolhidas,
    http_post=None,
    sleep_segundos=2,
    registrar=None,
):
    """
    Publica o Top 3 Achados da Noite no Feed da Página do Facebook como post multi-foto
    (`published=false` em /photos -> `attached_media` em /feed) e posta os 3 links no 1º comentário.
    Retorna o ID do álbum criado mesmo com comentário pendente para manter a trava diária.
    """
    if not page_id or not page_token or not slides_paths:
        return None
    post_fn = http_post or requests.post
    photo_ids = []

    for slide_path in slides_paths:
        if not slide_path or not os.path.exists(slide_path):
            logging.warning("Facebook Top 3: slide ausente. Abortando álbum.")
            return None
        try:
            with open(slide_path, "rb") as f_sl:
                img_bytes = f_sl.read()
            resp_ph = post_fn(
                f"https://graph.facebook.com/v21.0/{page_id}/photos",
                data={"published": "false", "access_token": page_token},
                files={"source": (os.path.basename(slide_path), img_bytes, "image/jpeg")},
                timeout=20,
            )
            pid = resp_ph.json().get("id") if resp_ph.status_code == 200 else None
            if not pid:
                logging.warning("Facebook Top 3: slide sem ID confirmado. Abortando álbum.")
                return None
            photo_ids.append(str(pid))
        except Exception:
            logging.warning("Facebook Top 3: falha no upload de slide. Abortando álbum.")
            return None

    if len(photo_ids) < 2:
        logging.warning("Facebook Top 3: slides insuficientes. Abortando álbum.")
        return None

    payload_feed = {
        "message": formatar_legenda_top3_facebook(ofertas_escolhidas),
        "access_token": page_token,
    }
    for idx_m, pid in enumerate(photo_ids):
        payload_feed[f"attached_media[{idx_m}]"] = json.dumps({"media_fbid": pid})

    post_id = None
    try:
        resp_feed = post_fn(
            f"https://graph.facebook.com/v21.0/{page_id}/feed",
            data=payload_feed,
            timeout=25,
        )
        if resp_feed.status_code == 200:
            post_id = resp_feed.json().get("id")
    except Exception:
        logging.warning("Facebook Top 3: erro ao publicar o álbum.")
        return None

    if not post_id:
        logging.warning("Facebook Top 3: álbum sem ID confirmado.")
        return None
    logging.info("Facebook Top 3: álbum criado (post_id=%s).", post_id)
    if registrar:
        for item in ofertas_escolhidas[:3]:
            registrar(item[0] if isinstance(item, (tuple, list)) else item, "facebook.top3")
    comentario_links = formatar_comentario_links_top3_facebook(ofertas_escolhidas)
    publicar_comentario(post_id, page_token, comentario_links, espera=sleep_segundos, http_post=post_fn)
    return post_id


def disparar_facebook_reels_stories(oportunidades_dict, df_todos_produtos=None, max_reels=1, max_stories=2, registrar=None):
    """
    Gera criativos verticais 9:16 (1080x1920) com Pillow + ffmpeg e publica automaticamente
    como Facebook Reels (MP4 animado + link no 1º comentário) e Facebook Stories (card HD)
    na Página usando o mesmo FACEBOOK_PAGE_TOKEN (100% gratuito).
    """
    oportunidades = oportunidades_dict.get("oportunidades", [])
    if not oportunidades:
        return 0, 0
    page_id, page_token = resolver_pagina()
    if not page_id:
        return 0, 0

    try:
        from media_generator import (
            escolher_variante_visual_rodada,
            gerar_card_vertical_9x16,
            gerar_carrossel_radar_dia,
            gerar_locucao_ptbr,
            gerar_video_reel_hyperframes,
            gerar_video_reel_mp4,
            OUTPUT_DIR,
        )
    except Exception as imp_err:
        logging.warning(f"Módulo media_generator indisponível: {imp_err}")
        return 0, 0

    # Indexa imagens e preços antigos
    mapa_por_sku, mapa_por_url, mapa_por_nome = {}, {}, {}
    if df_todos_produtos is not None and not df_todos_produtos.empty:
        for _, row in df_todos_produtos.iterrows():
            info = {"imagem_url": row.get("imagem_url"), "preco_antigo": row.get("preco_antigo")}
            sku = str(row.get("sku", ""))
            url_af = str(row.get("url_afiliado", "") or "")
            nome_norm = str(row.get("nome_produto", "") or "").strip().lower()[:40]
            if sku:
                mapa_por_sku[sku] = info
            if url_af:
                mapa_por_url[url_af] = info
            if nome_norm:
                mapa_por_nome[nome_norm] = info

    candidatas_ordenadas = sorted(
        oportunidades,
        key=lambda op: calcular_score_distribuicao(op, perfil="reels"),
        reverse=True
    )

    # Pré-seleciona ofertas com foto válida baixada (nunca publica Reel/Story com caixa branca vazia)
    top_ofertas_com_foto = []
    carrossel_habilitado = _env_bool_flag("IG_CAROUSEL_ENABLED", True)
    fb_top3_habilitado = _env_bool_flag("FB_TOP3_NOITE_ENABLED", True)
    limite_necessario = max(5 if (carrossel_habilitado or fb_top3_habilitado) else 0, max_reels, max_stories)
    for op in candidatas_ordenadas:
        sku = str(op.get("sku_selecionado", ""))
        url_op = str(op.get("url_afiliado", "") or "").strip()
        nome_op = str(op.get("nome_produto", "") or "").strip().lower()[:40]
        extra = mapa_por_sku.get(sku) or mapa_por_url.get(url_op) or mapa_por_nome.get(nome_op) or {}

        imagem_url = op.get("imagem_url") or extra.get("imagem_url")
        preco_antigo = op.get("preco_antigo") or extra.get("preco_antigo")
        img_bytes = baixar_imagem_jpeg(imagem_url) if imagem_url else None
        if not img_bytes:
            logging.warning(f"Pulando oferta sem foto válida para Reel/Story: {op.get('nome_produto', '')[:50]}")
            continue
        top_ofertas_com_foto.append((op, img_bytes, preco_antigo, url_op))
        if len(top_ofertas_com_foto) >= limite_necessario:
            break

    reels_ok = 0
    stories_ok = 0
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # --- 1. FACEBOOK REELS (MP4 9:16 animado + link no 1º comentário) ---
    for idx, (op, img_bytes, preco_antigo, url_op) in enumerate(top_ofertas_com_foto[:max_reels], start=1):
        variante_reel = escolher_variante_visual_rodada(indice=idx - 1)
        voz_path = gerar_locucao_ptbr(
            op, preco_antigo=preco_antigo,
            arquivo_saida=os.path.join(OUTPUT_DIR, f"reel_voz_{idx}.mp3")
        )
        # Tenta primeiro o Reel animado em motion graphics (HyperFrames); faz fallback para Pillow + ffmpeg
        mp4_alvo = os.path.join(OUTPUT_DIR, f"reel_oferta_{idx}.mp4")
        mp4_path = gerar_video_reel_hyperframes(
            op,
            img_bytes=img_bytes,
            preco_antigo=preco_antigo,
            audio_path=voz_path,
            arquivo_saida=mp4_alvo,
            variante=variante_reel,
        )
        if not mp4_path:
            card_path = gerar_card_vertical_9x16(
                op, img_bytes=img_bytes, preco_antigo=preco_antigo, modo="reel",
                arquivo_saida=os.path.join(OUTPUT_DIR, f"reel_card_{idx}.jpg"),
                variante=variante_reel,
            )
            mp4_path = gerar_video_reel_mp4(
                card_path,
                arquivo_saida=mp4_alvo,
                duracao_segundos=9,
                audio_path=voz_path
            )
        if not mp4_path or not os.path.exists(mp4_path):
            continue

        try:
            # Fase 1: Start
            r_start = requests.post(
                f"https://graph.facebook.com/v21.0/{page_id}/video_reels",
                data={"upload_phase": "start", "access_token": page_token},
                timeout=15
            )
            if r_start.status_code != 200:
                logging.warning(f"Facebook Reels start falhou ({r_start.status_code}): {r_start.text}")
                continue
            video_id = r_start.json().get("video_id")
            if not video_id:
                logging.warning("Facebook Reel sem video_id.")
                continue
            upload_url = r_start.json().get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{video_id}"

            # Fase 2: Upload binário MP4
            with open(mp4_path, "rb") as f_mp4:
                mp4_bytes = f_mp4.read()
            r_up = requests.post(
                upload_url,
                headers={
                    "Authorization": f"OAuth {page_token}",
                    "offset": "0",
                    "file_size": str(len(mp4_bytes)),
                },
                data=mp4_bytes,
                timeout=60
            )
            if r_up.status_code != 200:
                logging.warning(f"Facebook Reels upload falhou ({r_up.status_code}): {r_up.text}")
                continue

            # Fase 3: Finish & Publish
            legenda_reel = formatar_texto_facebook(op, preco_antigo=preco_antigo)
            r_fin = requests.post(
                f"https://graph.facebook.com/v21.0/{page_id}/video_reels",
                data={
                    "upload_phase": "finish",
                    "video_id": video_id,
                    "video_state": "PUBLISHED",
                    "description": legenda_reel,
                    "access_token": page_token,
                },
                timeout=25
            )
            if r_fin.status_code == 200 and r_fin.json().get("success") is True:
                logging.info("Facebook Reel criado (video_id=%s).", video_id)
                if registrar:
                    registrar(op, "facebook.reel")
                mensagem = f"🛒 Garanta a oferta aqui: {url_op}" if url_op else ""
                if publicar_comentario(video_id, page_token, mensagem, espera=4):
                    reels_ok += 1
                try:
                    import instagram_publisher
                    if instagram_publisher.ig_habilitado() and video_id:
                        legenda_ig = instagram_publisher.formatar_legenda_ig(op, preco_antigo=preco_antigo)
                        ig_id = instagram_publisher.espelhar_reel_fb_no_ig(
                            video_id,
                            page_token,
                            legenda_ig,
                            mp4_path=mp4_path,
                            thumb_offset=2500,
                            share_to_feed=True,
                        )
                        if ig_id and registrar:
                            registrar(op, "instagram.reel")
                except Exception as ig_err:
                    logging.warning(f"⚠️ [IG Reel] Falha isolada ao espelhar Reel de oferta: {ig_err}")
            else:
                logging.warning(f"Facebook Reels finish falhou ({r_fin.status_code}): {r_fin.text}")
        except Exception as e:
            logging.warning(f"Exceção ao publicar Facebook Reel: {e}")

    # --- 2. FACEBOOK STORIES (Cards 9:16 HD) ---
    for idx, (op, img_bytes, preco_antigo, url_op) in enumerate(top_ofertas_com_foto[:max_stories], start=1):
        variante_story = "light" if (idx % 2 == 0) else "dark"
        story_path = gerar_card_vertical_9x16(
            op, img_bytes=img_bytes, preco_antigo=preco_antigo, modo="story",
            arquivo_saida=os.path.join(OUTPUT_DIR, f"story_oferta_{idx}.jpg"),
            variante=variante_story,
        )
        if not story_path or not os.path.exists(story_path):
            continue

        try:
            with open(story_path, "rb") as f_st:
                st_bytes = f_st.read()
            # Passo 1: Upload como foto não publicada
            r_ph = requests.post(
                f"https://graph.facebook.com/v21.0/{page_id}/photos",
                data={"published": "false", "access_token": page_token},
                files={"source": (f"story_{idx}.jpg", st_bytes, "image/jpeg")},
                timeout=20
            )
            if r_ph.status_code != 200 or not r_ph.json().get("id"):
                logging.warning(f"Facebook Story upload foto falhou ({r_ph.status_code}): {r_ph.text}")
                continue
            photo_id = r_ph.json()["id"]

            # Passo 2: Publica como Story da Página
            r_st = requests.post(
                f"https://graph.facebook.com/v21.0/{page_id}/photo_stories",
                data={"photo_id": photo_id, "access_token": page_token},
                timeout=15
            )
            if r_st.status_code == 200 and r_st.json().get("success") is True:
                if registrar:
                    registrar(op, "facebook.story")
                stories_ok += 1
                logging.info(f"📱 Facebook Story {stories_ok}/{max_stories} publicado com sucesso!")
                try:
                    import instagram_publisher
                    if instagram_publisher.ig_habilitado() and photo_id:
                        ig_id = instagram_publisher.espelhar_story_fb_no_ig(photo_id, page_token)
                        if ig_id and registrar:
                            registrar(op, "instagram.story")
                        if idx < max_stories:
                            time.sleep(5)
                except Exception as ig_err:
                    logging.warning(f"⚠️ [IG Story] Falha isolada ao espelhar Story de oferta: {ig_err}")
            else:
                logging.warning(f"Facebook Story falhou ({r_st.status_code}): {r_st.text}")
        except Exception as e:
            logging.warning(f"Exceção ao publicar Facebook Story: {e}")

        time.sleep(3)

    # --- 3. TOP 3 RADAR DO DIA ("RADAR DE PREÇOS • TOP 3 ACHADOS") — 1x/dia à noite (20h BRT) no Facebook e Instagram ---
    try:
        try:
            import instagram_publisher
            ig_carrossel_ativo = instagram_publisher.ig_habilitado() and carrossel_habilitado
        except Exception:
            instagram_publisher = None
            ig_carrossel_ativo = False

        if (fb_top3_habilitado or ig_carrossel_ativo) and len(top_ofertas_com_foto) >= 2:
            tz_brt = timezone(timedelta(hours=-3))
            agora_brt_dt = datetime.now(tz_brt)
            hoje_str = agora_brt_dt.strftime("%Y-%m-%d")
            forcar_fb_top3 = _env_bool_flag("FB_TOP3_NOITE_FORCE", False)
            forcar_ig_car = _env_bool_flag("IG_CAROUSEL_FORCE", False)
            na_janela_20h = 18 <= agora_brt_dt.hour <= 23

            deve_fb_top3 = fb_top3_habilitado and (na_janela_20h or forcar_fb_top3)
            deve_ig_car = ig_carrossel_ativo and (na_janela_20h or forcar_ig_car)

            if deve_fb_top3 or deve_ig_car:
                conn_meta = None
                try:
                    conn_meta = storage_db.conectar_db()
                    storage_db.inicializar_db(conn_meta)
                    if deve_fb_top3 and not forcar_fb_top3:
                        ultimo_fb, _ = storage_db.obter_metadado(conn_meta, "fb_top3_noite_ultimo_dia")
                        if str(ultimo_fb or "").strip() == hoje_str:
                            deve_fb_top3 = False
                    if deve_ig_car and not forcar_ig_car:
                        ultimo_ig, _ = storage_db.obter_metadado(conn_meta, "ig_carrossel_ultimo_dia")
                        if str(ultimo_ig or "").strip() == hoje_str:
                            deve_ig_car = False
                except Exception as meta_err:
                    logging.debug(f"Aviso ao consultar travas diárias do Top 3 noturno: {meta_err}")
                finally:
                    if conn_meta is not None:
                        conn_meta.close()

            if deve_fb_top3 or deve_ig_car:
                # Seleciona até 3 ofertas priorizando diversidade de lojas (ML + Magalu + Amazon BR)
                escolhidas_car = []
                lojas_vistas = set()
                for item_c in top_ofertas_com_foto:
                    loja_c = str((item_c[0] or {}).get("loja", "") or "").strip().lower()
                    if loja_c and loja_c not in lojas_vistas:
                        escolhidas_car.append(item_c)
                        lojas_vistas.add(loja_c)
                    if len(escolhidas_car) == 3:
                        break
                for item_c in top_ofertas_com_foto:
                    if len(escolhidas_car) >= 3:
                        break
                    if item_c not in escolhidas_car:
                        escolhidas_car.append(item_c)

                slides_paths = gerar_carrossel_radar_dia(
                    escolhidas_car,
                    data_label=agora_brt_dt.strftime("%d/%m"),
                    output_dir=os.path.join(OUTPUT_DIR, "carrossel_radar"),
                )
                if len(slides_paths) >= 2:
                    if deve_fb_top3:
                        try:
                            fb_top3_id = publicar_top3_noite_facebook(
                                page_id, page_token, slides_paths, escolhidas_car, registrar=registrar
                            )
                            if fb_top3_id:
                                conn_meta = None
                                try:
                                    conn_meta = storage_db.conectar_db()
                                    storage_db.inicializar_db(conn_meta)
                                    storage_db.definir_metadado(conn_meta, "fb_top3_noite_ultimo_dia", hoje_str)
                                    conn_meta.commit()
                                except Exception as meta_save_err:
                                    logging.debug(f"Aviso ao gravar trava diária do Top 3 FB: {meta_save_err}")
                                finally:
                                    if conn_meta is not None:
                                        conn_meta.close()
                        except Exception as fb_top3_err:
                            logging.warning(f"⚠️ [FB Top 3] Falha isolada no Top 3 Noturno: {fb_top3_err}")

                    if deve_ig_car and instagram_publisher is not None:
                        try:
                            legenda_car = instagram_publisher.formatar_legenda_carrossel_ig(escolhidas_car)
                            car_id = instagram_publisher.publicar_carrossel_local_no_ig(
                                page_id, page_token, slides_paths, legenda_car
                            )
                            if car_id:
                                if registrar:
                                    for item in escolhidas_car:
                                        registrar(item[0], "instagram.carrossel")
                                conn_meta = None
                                try:
                                    conn_meta = storage_db.conectar_db()
                                    storage_db.inicializar_db(conn_meta)
                                    storage_db.definir_metadado(conn_meta, "ig_carrossel_ultimo_dia", hoje_str)
                                    conn_meta.commit()
                                except Exception as meta_save_err:
                                    logging.debug(f"Aviso ao gravar trava diária do Carrossel IG: {meta_save_err}")
                                finally:
                                    if conn_meta is not None:
                                        conn_meta.close()
                        except Exception as ig_car_err:
                            logging.warning(f"⚠️ [IG Carrossel] Falha isolada no Carrossel Light 4:5: {ig_car_err}")
    except Exception as car_err:
        logging.warning(f"⚠️ [Top 3 Noturno] Falha isolada no bloco Top 3: {car_err}")

    logging.info(f"🎬📱 Finalizado Meta Vertical: {reels_ok}/{max_reels} Reels com link confirmado e {stories_ok}/{max_stories} Stories publicados!")
    return reels_ok, stories_ok


# --- 3.5. Controle de Histórico Anti-Repetição (72 horas via SQLite) ---


def distribuir_ofertas(oportunidades_dict, df_produtos, conn_db):
    """Persiste cada postagem ao ser criada. Totais de entrega são independentes."""
    def registrar(op, canal):
        with conn_db:
            storage_db.registrar_postagem(
                conn_db, sku=op["sku_selecionado"], loja=op.get("loja"),
                preco_postado=op["preco_atual"], canal_resumo=canal,
            )

    canais = dict(oportunidades_dict=oportunidades_dict, df_todos_produtos=df_produtos, registrar=registrar)
    skus_telegram = disparar_canal_telegram(
        bot_token=os.getenv("TELEGRAM_BOT_TOKEN"), chat_id=os.getenv("TELEGRAM_CHAT_ID"), **canais
    )
    posts_x = disparar_x_twitter(**canais) or 0
    posts_threads = disparar_threads(**canais) or 0
    posts_facebook = disparar_facebook_page(**canais) or 0
    disparar_facebook_reels_stories(**canais)
    return skus_telegram, posts_x, posts_threads, posts_facebook


def carregar_historico_postados(horas_validade=72, db_path=storage_db.DEFAULT_DB_PATH, conn=None):
    """Carrega SKUs postados recentemente direto do SQLite dentro da janela de horas_validade."""
    fechar_conn = conn is None
    if conn is None:
        conn = storage_db.conectar_db(db_path)
        storage_db.inicializar_db(conn)
    try:
        ativo = storage_db.carregar_skus_postados_recentes(conn, horas_validade=horas_validade, incluir_preco=True)
        logging.info(f"Histórico anti-repetição (SQLite) carregado: {len(ativo)} ofertas bloqueadas nas últimas {horas_validade}h.")
        return ativo
    finally:
        if fechar_conn and conn is not None:
            conn.close()


def salvar_historico_postados(
    novos_skus,
    df_todos_produtos=None,
    db_path=storage_db.DEFAULT_DB_PATH,
    conn=None,
    canal_resumo="telegram",
):
    """Registra os SKUs recém-postados na tabela historico_postados do SQLite."""
    if not novos_skus:
        return 0

    mapa_info = {}
    for row in _converter_candidatas_para_lista(df_todos_produtos):
        sku_row = str(row.get("sku", "") or "").strip()
        if sku_row:
            mapa_info[sku_row] = {
                "loja": row.get("loja"),
                "preco": row.get("preco_atual"),
            }

    agora_iso = datetime.now().isoformat()
    itens = []
    for sku in novos_skus:
        sku_str = str(sku or "").strip()
        if not sku_str:
            continue
        info = mapa_info.get(sku_str, {})
        itens.append({
            "sku": sku_str,
            "loja": info.get("loja") or storage_db.inferir_loja_por_sku(sku_str),
            "preco_postado": info.get("preco"),
            "canal_resumo": canal_resumo,
            "postado_em": agora_iso,
        })

    fechar_conn = conn is None
    if conn is None:
        conn = storage_db.conectar_db(db_path)
        storage_db.inicializar_db(conn)
    try:
        gravados = storage_db.registrar_postagens_lote(conn, itens)
        logging.info(f"Histórico anti-repetição (SQLite) atualizado: {gravados} ofertas registradas.")
        return gravados
    except Exception as e:
        logging.warning(f"Erro ao salvar histórico anti-repetição no SQLite: {e}")
        return 0
    finally:
        if fechar_conn and conn is not None:
            conn.close()


def aplicar_filtro_anti_repeticao_72h(produtos, historico_postados, minimo_ineditos=None):
    """Trava global entre rodadas. O antigo mínimo de estoque é ignorado por compatibilidade."""
    if not historico_postados or not len(produtos):
        return produtos

    def elegivel(item):
        sku = str(item.get("sku", "")).strip()
        if sku not in historico_postados:
            return True
        ultimo = historico_postados[sku]
        if not isinstance(ultimo, dict):
            return False  # Histórico legado sem preço de comparação.
        try:
            # Compara em centavos para incluir exatamente 5% de queda.
            anterior = round(float(ultimo["preco_postado"]) * 100)
            atual = round(float(item["preco_atual"]) * 100)
        except (KeyError, TypeError, ValueError, OverflowError):
            return False
        return 0 < atual * 100 <= anterior * 95

    if hasattr(produtos, "iterrows"):
        filtro = [elegivel(item) for item in produtos.to_dict(orient="records")]
        resultado = produtos.loc[filtro].copy()
    else:
        resultado = [item for item in produtos if elegivel(item)]
    logging.info("Filtro de 72h reteve %d de %d ofertas.", len(produtos) - len(resultado), len(produtos))
    return resultado


def calcular_desconto_efetivo(
    preco_atual,
    preco_antigo=0.0,
    preco_medio_historico=0.0,
    percentual_desconto=0.0,
    queda_real_percent=0.0,
    min_pct_relevante=5.0,
    min_reais_relevante=15.0,
):
    """Mantém a assinatura legada. Só o preço anterior da loja comprova desconto."""
    return desconto_loja(preco_atual, preco_antigo, min_pct_relevante, min_reais_relevante)


def _fator_conversao_desconto(desconto_efetivo):
    """Fator multiplicador da comissão pela probabilidade real de conversão conforme desconto %."""
    if desconto_efetivo < 5.0:
        return 0.10
    if desconto_efetivo < 10.0:
        return 0.55
    if desconto_efetivo < 20.0:
        return 1.00
    return 1.25


def _calcular_ajuste_ticket(preco_f, eh_jogo=False, eh_pauta_quente=False, teto_jogo=None):
    """Calcula bônus/penalidade por faixa de preço (faixa nobre R$ 100–250 para mídia física)."""
    teto = _obter_teto_jogo_midia_fisica() if teto_jogo is None else float(teto_jogo)
    if eh_jogo:
        if FAIXA_NOBRE_JOGO_MIN <= preco_f <= teto:
            return 35.0
        if 35.0 <= preco_f < FAIXA_NOBRE_JOGO_MIN:
            return 10.0
        if preco_f > teto:
            return 25.0 if eh_pauta_quente else -200.0
        return 0.0

    if 35.0 <= preco_f <= 400.0:
        return 25.0
    if 400.0 < preco_f <= 500.0:
        return 12.0
    if 500.0 < preco_f <= 800.0:
        return 0.0
    if preco_f > 800.0:
        return -20.0
    return 0.0


def calcular_score_qualidade_item(
    menor_preco_historico,
    queda_real_percent,
    percentual_desconto,
    lucro_estimado_reais,
    preco_atual,
    jitter_val=0.0,
    preco_antigo=0.0,
    preco_medio_historico=0.0,
    nome_produto="",
    categoria="",
):
    """
    Calcula score composto Alpha-Profit ponderando Radar 180d, desconto percentual real,
    comissão sublinear reduzida ponderada por conversão, faixa nobre de R$ 100–250 para
    mídia física (com exceção de pautas quentes como GTA VI) e ponto doce de R$ 35–400 para tech.
    """
    try:
        preco_f = float(preco_atual or 0.0)
    except (TypeError, ValueError):
        preco_f = 0.0
    try:
        queda_f = max(0.0, float(queda_real_percent or 0.0))
    except (TypeError, ValueError):
        queda_f = 0.0
    try:
        desc_f = max(0.0, float(percentual_desconto or 0.0))
    except (TypeError, ValueError):
        desc_f = 0.0
    try:
        lucro_f = max(0.0, float(lucro_estimado_reais or 0.0))
    except (TypeError, ValueError):
        lucro_f = 0.0

    is_min = bool(menor_preco_historico)
    # O ranking pode valorizar tanto a queda histórica quanto o desconto da loja.
    desc_efetivo = max(desc_f, queda_f)
    fator_conv = _fator_conversao_desconto(desc_efetivo)
    bonus_comissao = min(math.sqrt(lucro_f) * 2.5, 18.0) * fator_conv

    if nome_produto or categoria:
        item_ref = {"nome_produto": nome_produto, "categoria": categoria}
        eh_jogo = eh_jogo_midia_fisica(item_ref)
        eh_quente = eh_pauta_quente_game(item_ref)
    else:
        eh_jogo = False
        eh_quente = False

    sweet = _calcular_ajuste_ticket(preco_f, eh_jogo=eh_jogo, eh_pauta_quente=eh_quente)

    penalidade = 0.0
    if not is_min and not eh_quente and desc_efetivo < 5.0:
        penalidade -= 60.0
    if preco_f > 2500.0 and desc_efetivo < 8.0:
        penalidade -= 30.0

    return round(
        (int(is_min) * 60.0)
        + (min(queda_f, 50.0) * 2.2)
        + (min(desc_f, 65.0) * 1.2)
        + bonus_comissao
        + sweet
        + penalidade
        + float(jitter_val or 0.0),
        4,
    )


def calcular_score_distribuicao(op, perfil="telegram"):
    """
    Fonte única de verdade para ordenação nos canais (Telegram, X, Threads, Facebook Feed, Reels, Stories e Carrossel).
    Usa comissão sublinear reduzida ponderada por desconto real % e faixa nobre R$ 100–250 para mídia física.
    """
    if not isinstance(op, dict):
        return -999.0

    perfis = {
        "telegram": {"minima": 150.0, "queda": 3.0, "pen_irrisorio": 100.0},
        "facebook": {"minima": 200.0, "queda": 3.5, "pen_irrisorio": 110.0},
        "reels": {"minima": 120.0, "queda": 2.5, "pen_irrisorio": 100.0},
    }
    cfg = perfis.get(str(perfil or "telegram").strip().lower(), perfis["telegram"])

    try:
        preco_f = float(op.get("preco_atual", 0.0) or 0.0)
    except (TypeError, ValueError):
        preco_f = 0.0
    try:
        queda_f = max(0.0, float(op.get("queda_real_percent", 0.0) or 0.0))
    except (TypeError, ValueError):
        queda_f = 0.0
    try:
        desc_f = max(0.0, float(op.get("percentual_desconto", 0.0) or 0.0))
    except (TypeError, ValueError):
        desc_f = 0.0
    try:
        lucro_f = max(0.0, float(op.get("lucro_estimado_reais", 0.0) or 0.0))
    except (TypeError, ValueError):
        lucro_f = 0.0

    is_min = bool(op.get("menor_preco_historico"))
    # O ranking pode valorizar tanto a queda histórica quanto o desconto da loja.
    desc_efetivo = max(desc_f, queda_f)
    fator_conv = _fator_conversao_desconto(desc_efetivo)
    bonus_comissao = min(math.sqrt(lucro_f) * 2.5, 18.0) * fator_conv

    eh_jogo = eh_jogo_midia_fisica(op)
    eh_quente = eh_pauta_quente_game(op)
    sweet = _calcular_ajuste_ticket(preco_f, eh_jogo=eh_jogo, eh_pauta_quente=eh_quente)

    penalidade = 0.0
    if not is_min and not eh_quente and desc_efetivo < 5.0:
        penalidade -= cfg["pen_irrisorio"]
    if preco_f > 2500.0 and desc_efetivo < 8.0:
        penalidade -= 30.0

    return round(
        _bonus_nicho_gamestore(op)
        + (cfg["minima"] if is_min else 0.0)
        + (min(queda_f, 50.0) * cfg["queda"])
        + (min(desc_f, 65.0) * 1.4)
        + bonus_comissao
        + sweet
        + penalidade,
        4,
    )


# --- 3.6. Radar de Queda Real de Preço (Histórico 180 dias via SQLite + Regra Anti-"Metade do Dobro") ---


def enriquecer_e_atualizar_historico_precos(
    produtos,
    conn=None,
    db_path=storage_db.DEFAULT_DB_PATH,
    dias=180,
    data_coleta=None,
):
    """
    Modo Híbrido 180d via SQLite:
      1) Consulta min_180d, mediana_180d e dias_observados ANTES de gravar a rodada atual
         (nunca compara o SKU com o próprio preço da rodada).
      2) Usa mediana_180d em preco_medio_historico e queda_real_percent (proteção contra picos artificiais).
      3) Só ativa menor_preco_historico=True quando dias_observados >= 5 e bate todas as mínimas, inclusive a de hoje.
      4) Grava os preços da rodada em lote no SQLite após concluir todas as leituras.
    """
    hoje = str(data_coleta or datetime.now().strftime("%Y-%m-%d"))[:10]
    agora_iso = datetime.now().isoformat()

    is_df = hasattr(produtos, "iterrows")
    if is_df and produtos.empty:
        produtos["queda_real_percent"] = []
        produtos["menor_preco_historico"] = []
        produtos["preco_medio_historico"] = []
        return produtos

    linhas = _converter_candidatas_para_lista(produtos) if is_df else list(produtos or [])
    if not linhas:
        return produtos

    fechar_conn = conn is None
    if conn is None:
        conn = storage_db.conectar_db(db_path)
        storage_db.inicializar_db(conn)

    descontos = []
    quedas_reais = []
    minimas_hist = []
    medias_hist = []
    dias_hist = []
    registros_para_gravar = []

    qtd_minimas = 0
    qtd_quedas = 0

    try:
        # FASE A: Leitura integral do histórico anterior ANTES de escrever qualquer preço da rodada
        for row in linhas:
            sku = str(row.get("sku", "") or "").strip()
            loja = str(row.get("loja") or storage_db.inferir_loja_por_sku(sku)).strip()
            try:
                preco = round(float(row.get("preco_atual", 0.0) or 0.0), 2)
            except (TypeError, ValueError):
                preco = 0.0

            queda_pct = 0.0
            is_minima = False
            mediana_ref = 0.0
            dias_obs = 0

            descontos.append(desconto_loja(preco, row.get("preco_antigo"))[0])
            if sku and math.isfinite(preco) and preco > 0:
                stats = storage_db.obter_estatisticas_sku(
                    conn,
                    sku=sku,
                    loja=loja,
                    dias=min(int(dias), 180),
                    data_referencia=hoje,
                    excluir_data=hoje,
                )
                dias_obs = int(stats.get("dias_observados", 0) or 0)
                min_180d = stats.get("min_180d")
                mediana_180d = stats.get("mediana_180d")

                if mediana_180d is not None and float(mediana_180d) > 0:
                    mediana_ref = round(float(mediana_180d), 2)
                    if mediana_ref > preco:
                        queda_pct = round(((mediana_ref - preco) / mediana_ref) * 100.0, 1)

                # Trava anti-"metade do dobro" + warm-up: exige >= 5 dias anteriores e estar estritamente abaixo da mínima
                min_hoje = stats.get("min_hoje")
                if (dias_obs >= 5 and min_180d is not None and preco < min_180d
                        and (min_hoje is None or preco < min_hoje)):
                    is_minima = True
                    qtd_minimas += 1

                if queda_pct >= 5.0:
                    qtd_quedas += 1

                registros_para_gravar.append({
                    "sku": sku,
                    "loja": loja,
                    "preco": preco,
                    "data_coleta": hoje,
                    "titulo": str(row.get("nome_produto", "") or "").strip(),
                    "categoria": str(row.get("categoria", "") or "").strip(),
                    "atualizado_em": agora_iso,
                })

            quedas_reais.append(queda_pct)
            minimas_hist.append(is_minima)
            medias_hist.append(mediana_ref)
            dias_hist.append(dias_obs)

        # FASE B: Gravação em lote somente depois de todas as consultas de comparação
        gravados = storage_db.registrar_precos_lote(conn, registros_para_gravar)
        logging.info(
            f"📉 Radar de Preços 180d (SQLite) atualizado ({gravados} preços gravados hoje). "
            f"Nesta rodada: {qtd_minimas} mínimas históricas (warm-up >=5d) e {qtd_quedas} quedas >=5% vs mediana!"
        )
    finally:
        if fechar_conn and conn is not None:
            conn.close()

    if is_df:
        produtos = produtos.copy()
        produtos["percentual_desconto"] = descontos
        produtos["queda_real_percent"] = quedas_reais
        produtos["menor_preco_historico"] = minimas_hist
        produtos["preco_medio_historico"] = medias_hist
        produtos["dias_observados"] = dias_hist
        return produtos

    for row, d, q, m, med, dias_obs in zip(
        linhas, descontos, quedas_reais, minimas_hist, medias_hist, dias_hist
    ):
        row["dias_observados"] = dias_obs
        row["percentual_desconto"] = d
        row["queda_real_percent"] = q
        row["menor_preco_historico"] = m
        row["preco_medio_historico"] = med
    return linhas


def enriquecer_oportunidades_com_radar(oportunidades_dict, df_produtos):
    """Revalida a seleção por SKU com os dados comerciais e históricos coletados."""
    if not oportunidades_dict or "oportunidades" not in oportunidades_dict:
        return oportunidades_dict

    oportunidades_dict["oportunidades"] = montar_oportunidades(
        oportunidades_dict["oportunidades"], indexar_candidatas(df_produtos)
    )
    return oportunidades_dict


def _publicar_raio_x_instagram(caso, link_no_telegram):
    """Publica o card do Raio-X no feed do Instagram. Retorna True só com ID confirmado."""
    import instagram_publisher as ig
    if not ig.ig_habilitado():
        return False
    import raio_x_card
    page_id, page_token = resolver_pagina()
    ig_user_id = ig.resolver_ig_user_id(page_token)
    if not page_id or not ig_user_id:
        return False
    oferta = caso["oferta"]
    card = raio_x_card.gerar_card(
        oferta["nome_produto"], caso["analise"], caso["serie"],
        img_bytes=baixar_imagem_jpeg(oferta["imagem_url"]),
    )
    url_card = ig.subir_foto_oculta_fb_para_cdn(card, page_id, page_token)
    legenda = raio_x_preco.legenda_instagram(caso, link_no_telegram)
    return bool(ig.publicar_foto_feed_ig(ig_user_id, page_token, url_card, legenda))


def _publicar_raio_x_isolado(conn_db, df_produtos):
    """Publica o Raio-X do Preço do dia no Telegram, Facebook e Instagram. Retorna o SKU usado ou None."""
    canais = []
    caso = None
    try:
        if raio_x_preco.ja_publicado_hoje(conn_db):
            logging.info("🔎 Raio-X do Preço já publicado hoje.")
            return None
        caso = raio_x_preco.escolher(
            conn_db, _converter_candidatas_para_lista(df_produtos),
            filtro=lambda item: _bonus_nicho_gamestore(item) >= 180,
        )
        if not caso:
            logging.info("🔎 Raio-X do Preço: nenhum caso com histórico suficiente nesta rodada.")
            return None
        oferta = caso["oferta"]
        bot_token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
        # Telegram primeiro: a foto aceita lá é reaproveitada no Facebook.
        if bot_token and chat_id and enviar_oportunidade_telegram(
            bot_token, chat_id, oferta, imagem_url=oferta["imagem_url"]
        ):
            canais.append("telegram")
        disparar_facebook_page(
            {"oportunidades": [oferta]}, max_posts=1,
            registrar=lambda _op, canal: canais.append(canal),
        )
    except Exception as err:
        logging.warning(f"Falha isolada no Raio-X do Preço (ofertas preservadas): {type(err).__name__}")
    if caso:
        try:
            if _publicar_raio_x_instagram(caso, link_no_telegram="telegram" in canais):
                canais.append("instagram.feed")
        except Exception as err:
            logging.warning(f"Falha isolada no Raio-X do Instagram: {type(err).__name__}")
    if not canais:
        return None
    # Registra mesmo com falha parcial: repetir o post seria pior do que perder um canal.
    storage_db.registrar_postagem(
        conn_db, sku=oferta["sku_selecionado"], loja=oferta["loja"], preco_postado=oferta["preco_atual"],
        canal_resumo=f"{raio_x_preco.CANAL}:{','.join(canais)}",
    )
    raio_x_preco.marcar_publicado(conn_db, caso)
    logging.info("🔎 Raio-X do Preço publicado (%s, %s) em %s.", caso["tipo"], oferta["sku_selecionado"], canais)
    return oferta["sku_selecionado"]


def _executar_editorial_isolado(
    conn_db,
    oportunidades_dict=None,
    ofertas_selecionadas=None,
    forcar_execucao=False,
):
    """Dispara o motor editorial RSS de forma isolada, mesmo se o scraping retornar 0 ofertas."""
    try:
        import rss_editorial
        res_editorial = rss_editorial.executar_bloco_editorial(
            conn=conn_db,
            oportunidades_dict=oportunidades_dict,
            ofertas_selecionadas=ofertas_selecionadas,
            forcar_execucao=forcar_execucao,
        )
        logging.info(f"📰 Bloco Editorial RSS finalizado: {res_editorial}")
        return res_editorial
    except Exception as ed_err:
        logging.warning(f"Falha isolada no bloco editorial RSS (ofertas preservadas): {ed_err}")
        return {"executado": False, "motivo": str(ed_err), "canais": []}


# --- 4. O Maestro da Orquestra (Bloco Principal Modificado) ---

def main(argv=None):
    import argparse

    cli_parser = argparse.ArgumentParser(add_help=False)
    cli_parser.add_argument("--run-editorial", action="store_true", help="Força execução do bloco editorial RSS")
    cli_parser.add_argument("--editorial-only", action="store_true", help="Executa apenas o bloco editorial RSS sem raspar lojas")
    args_cli, _ = cli_parser.parse_known_args(argv)

    configurar_gemini(obrigatorio=True)

    conn_db = storage_db.conectar_db()
    try:
        storage_db.inicializar_db(conn_db)
        if (
            storage_db.contar_linhas_precos(storage_db.DEFAULT_DB_PATH) == 0
            and (os.path.exists("historico_precos.json") or os.path.exists("historico_postados.json"))
        ):
            storage_db.migrar_jsons_legados(conn_db)

        if args_cli.editorial_only:
            logging.info("📰 Modo --editorial-only ativo: pulando scrapers de loja.")
            _executar_editorial_isolado(
                conn_db,
                ofertas_selecionadas=[],
                forcar_execucao=True,
            )
            return

        # Carrega histórico das últimas 72h (anti-repetição) direto do SQLite
        historico_postados = carregar_historico_postados(horas_validade=72, conn=conn_db)

        URL_ML_SOCIAL = URL_ML_SOCIAL_PADRAO

        # Pool diversificado de buscas e subcategorias no subdomínio lista. (protegido por Circuit Breaker)
        POOL_ML = [
            ("https://lista.mercadolivre.com.br/games", "Games"),
            ("https://lista.mercadolivre.com.br/controle-sem-fio-gamer", "Games"),
            ("https://lista.mercadolivre.com.br/headset-gamer", "Games"),
            ("https://lista.mercadolivre.com.br/jogos-ps5-xbox-nintendo", "Games"),
            ("https://lista.mercadolivre.com.br/informatica", "Informática"),
            ("https://lista.mercadolivre.com.br/ssd-nvme", "Informática"),
            ("https://lista.mercadolivre.com.br/mouse-gamer", "Informática"),
            ("https://lista.mercadolivre.com.br/teclado-mecanico", "Informática"),
            ("https://lista.mercadolivre.com.br/monitor-gamer", "Informática"),
            ("https://lista.mercadolivre.com.br/celulares-telefones", "Celulares"),
            ("https://lista.mercadolivre.com.br/smartwatch", "Celulares"),
            ("https://lista.mercadolivre.com.br/eletronicos-audio-video", "Áudio & Geek"),
            ("https://lista.mercadolivre.com.br/fone-bluetooth-tws", "Áudio & Geek"),
            ("https://lista.mercadolivre.com.br/caixa-de-som-bluetooth", "Áudio & Geek"),
        ]
        # Sorteia 5 frentes de lista. (além das rotas fixas em www.mercadolivre.com.br)
        CATEGORIAS_ML = random.sample(POOL_ML, k=min(5, len(POOL_ML)))

        all_dfs = []  
        logging.info("🚀 Iniciando motor Multi-Plataforma: Magalu + Mercado Livre...")

        # --- 1. RASPAGEM DA MAGAZINE LUIZA ---
        logging.info("--- Vasculhando vitrines da Magazine Luiza ---")
        dfs_magalu, stats_mg = coletar_catalogo_magalu()
        all_dfs.extend(dfs_magalu)
        logging.info(
            f"📦 Resumo Magalu: {stats_mg['itens_unicos']} itens únicos "
            f"(páginas={stats_mg['paginas_lidas']}, vitrines_com_falha={stats_mg['vitrines_com_falha']}, "
            f"interrompida={stats_mg['interrompida']})."
        )

        # --- 2. RASPAGEM DO MERCADO LIVRE (www.mercadolivre.com.br + Circuit Breaker em lista.) ---
        logging.info("--- Vasculhando vitrine social, catálogo www e buscas do Mercado Livre ---")
        itens_ml, stats_ml = coletar_catalogo_mercadolivre(
            url_social=URL_ML_SOCIAL,
            rotas_www=ROTAS_CATALOGO_ML_WWW,
            categorias_lista=CATEGORIAS_ML,
        )
        logging.info(
            f"📦 Resumo Mercado Livre: {len(itens_ml)} itens únicos "
            f"(social={stats_ml['social']}, www_catalogo={stats_ml['www_catalogo']}, "
            f"lista={stats_ml['lista']}, circuit_breaker={stats_ml['circuit_breaker_ativado']})."
        )
        if itens_ml:
            all_dfs.append(pd.DataFrame(itens_ml))

        # --- 3. RASPAGEM DA AMAZON BRASIL (Isolada por AMAZON_ENABLED + Circuit Breaker anti-CAPTCHA) ---
        if _env_bool_flag("AMAZON_ENABLED", False):
            try:
                import amazon_scraper
                logging.info("--- Vasculhando vitrines públicas da Amazon Brasil ---")
                itens_amz, stats_amz = amazon_scraper.coletar_catalogo_amazon(
                    diagnosticar_fn=_diagnosticar_bloqueio_http,
                )
                logging.info(
                    f"🟠 Resumo Amazon Brasil: {len(itens_amz)} itens únicos "
                    f"(rotas={stats_amz['rotas_tentadas']}, bloqueios={stats_amz['bloqueios_waf']}, "
                    f"circuit_breaker={stats_amz['circuit_breaker_ativado']})."
                )
                if itens_amz:
                    all_dfs.append(pd.DataFrame(itens_amz))
            except Exception as amz_err:
                logging.warning(f"⚠️ Falha isolada na coleta Amazon Brasil (demais lojas seguem): {amz_err}")
        else:
            logging.info("🟠 Amazon Brasil desativada (AMAZON_ENABLED=false). Pulando coleta.")

        # Impede que preços inválidos cheguem ao SQLite ou consumam cotas do ranking.
        catalogo = indexar_candidatas(pd.concat(all_dfs, ignore_index=True)) if all_dfs else {}
        if not catalogo:
            logging.warning("Nenhum produto válido extraído. Preservando a vitrine.")
            _executar_editorial_isolado(
                conn_db,
                ofertas_selecionadas=[],
                forcar_execucao=args_cli.run_editorial,
            )
            return

        df_produtos = pd.DataFrame(catalogo.values())

        # Atualiza o Radar de Queda Real de Preço (180d via SQLite) ANTES do filtro de 72h
        df_produtos = enriquecer_e_atualizar_historico_precos(df_produtos, conn=conn_db, dias=180)

        if _env_bool_flag("RAIO_X_ENABLED", False):
            sku_raio_x = _publicar_raio_x_isolado(conn_db, df_produtos)
            if sku_raio_x:
                historico_postados = carregar_historico_postados(horas_validade=72, conn=conn_db)

        df_produtos = aplicar_filtro_anti_repeticao_72h(df_produtos, historico_postados)
        if df_produtos.empty:
            logging.info("Nenhuma oferta elegível após a trava de 72h. Preservando a vitrine.")
            _executar_editorial_isolado(conn_db, ofertas_selecionadas=[], forcar_execucao=args_cli.run_editorial)
            return

        logging.info("%d itens elegíveis após o filtro de 72h.", len(df_produtos))

        df_elegiveis = aplicar_filtro_cesta_ofertas(df_produtos)
        if _env_bool_flag("EXIGIR_QUEDA_REAL", False) and not df_elegiveis.empty:
            df_elegiveis = aplicar_filtro_queda_real(df_elegiveis)
        if df_elegiveis.empty:
            logging.info("Nenhuma oferta elegível após filtros de cesta/teto e queda real. Preservando a vitrine.")
            _executar_editorial_isolado(conn_db, ofertas_selecionadas=[], forcar_execucao=args_cli.run_editorial)
            return

        # Prepara o Score unificado Alpha-Profit (Radar 180d + Desconto Real % + Comissão reduzida + Faixa Nobre + Jitter)
        jitter = [random.uniform(0, 8) for _ in range(len(df_elegiveis))]
        df_elegiveis["score_qualidade"] = [
            calcular_score_qualidade_item(
                menor_preco_historico=row.get("menor_preco_historico", False),
                queda_real_percent=row.get("queda_real_percent", 0.0),
                percentual_desconto=row.get("percentual_desconto", 0.0),
                lucro_estimado_reais=row.get("lucro_estimado_reais", 0.0),
                preco_atual=row.get("preco_atual", 0.0),
                jitter_val=jit,
                preco_antigo=row.get("preco_antigo", 0.0),
                preco_medio_historico=row.get("preco_medio_historico", 0.0),
                nome_produto=row.get("nome_produto", ""),
                categoria=row.get("categoria", ""),
            )
            for (_, row), jit in zip(df_elegiveis.iterrows(), jitter)
        ]

        # Prepara o catálogo balanceado e calcula cota enxuta proporcional ao estoque elegível
        df_ml_all = df_elegiveis[df_elegiveis["loja"] == "Mercado Livre"].sort_values(by="score_qualidade", ascending=False)
        df_mg_all = df_elegiveis[df_elegiveis["loja"] == "Magalu"].sort_values(by="score_qualidade", ascending=False)
        df_amz_all = df_elegiveis[df_elegiveis["loja"] == "Amazon Brasil"].sort_values(by="score_qualidade", ascending=False)

        cesta_total = _obter_cesta_total_ia()
        if len(df_amz_all) > 0:
            if cesta_total == 12:
                alvos_cesta = {"Mercado Livre": 5, "Magalu": 4, "Amazon Brasil": 3}
            else:
                alvos_cesta = {
                    "Mercado Livre": max(1, round(cesta_total * (5 / 12))),
                    "Magalu": max(1, round(cesta_total * (4 / 12))),
                    "Amazon Brasil": max(1, round(cesta_total * (3 / 12))),
                }
        else:
            if cesta_total == 12:
                alvos_cesta = {"Mercado Livre": 8, "Magalu": 4, "Amazon Brasil": 0}
            else:
                alvos_cesta = {
                    "Mercado Livre": max(1, round(cesta_total * (8 / 12))),
                    "Magalu": max(1, round(cesta_total * (4 / 12))),
                    "Amazon Brasil": 0,
                }

        cotas_alvo = calcular_cotas_multiloja(
            {
                "Mercado Livre": len(df_ml_all),
                "Magalu": len(df_mg_all),
                "Amazon Brasil": len(df_amz_all),
            },
            alvos=alvos_cesta,
            total=cesta_total,
        )
        qtd_ml_alvo = cotas_alvo.get("Mercado Livre", 0)
        qtd_magalu_alvo = cotas_alvo.get("Magalu", 0)
        qtd_amz_alvo = cotas_alvo.get("Amazon Brasil", 0)

        fatias_ia = []
        if not df_ml_all.empty:
            fatias_ia.append(df_ml_all.head(60 if qtd_amz_alvo > 0 else (80 if qtd_magalu_alvo > 0 else 120)))
        if not df_mg_all.empty:
            fatias_ia.append(df_mg_all.head(35 if qtd_amz_alvo > 0 else 40))
        if not df_amz_all.empty:
            fatias_ia.append(df_amz_all.head(35))

        if fatias_ia:
            df_ordenado_para_ia = pd.concat(fatias_ia, ignore_index=True).head(120)
        else:
            df_ordenado_para_ia = df_elegiveis.sort_values(by="score_qualidade", ascending=False).head(120)

        logging.info(
            f"Enviando {len(df_ordenado_para_ia)} candidatos elegíveis para a IA escolher "
            f"as {sum(cotas_alvo.values())} melhores "
            f"({qtd_ml_alvo} ML + {qtd_magalu_alvo} Magalu + {qtd_amz_alvo} Amazon BR)..."
        )
        json_input_data = gerar_json_para_ia(df_ordenado_para_ia.drop(columns=["score_qualidade"]))

        logging.info("\n=== CHAMANDO ALPHA-PROFIT (GEMINI) ===")
        json_final_output = gemini_fx(
            json_input_data,
            qtd_ml=qtd_ml_alvo,
            qtd_magalu=qtd_magalu_alvo,
            cotas_alvo=cotas_alvo if qtd_amz_alvo > 0 else None,
        )

        # Parsing blindado da resposta do Gemini com fallback determinístico caso falhe
        oportunidades_dict = parsear_resposta_gemini(
            json_final_output,
            candidatas_fallback=df_ordenado_para_ia,
            qtd_ml=qtd_ml_alvo,
            qtd_magalu=qtd_magalu_alvo,
            cotas_alvo=cotas_alvo if qtd_amz_alvo > 0 else None,
        )
        oportunidades_dict = enriquecer_oportunidades_com_radar(oportunidades_dict, df_produtos)

        if not oportunidades_dict.get("oportunidades"):
            logging.warning("Nenhuma oferta válida após seleção. Preservando a vitrine.")
            _executar_editorial_isolado(conn_db, ofertas_selecionadas=[], forcar_execucao=args_cli.run_editorial)
            return

        enviar_email_oportunidades(
            email_disparo=os.getenv("EMAIL_USER"),
            senha=os.getenv("EMAIL_PASSWORD"),
            email_destinatario="rsouza.melo18@gmail.com",
            oportunidades_dict=oportunidades_dict,
            df_todos_produtos=df_produtos 
        )

        skus_postados, posts_x, posts_threads, posts_facebook = distribuir_ofertas(
            oportunidades_dict, df_produtos, conn_db
        )

        # 🛍️ VITRINE VIVA (docs/ofertas.json) — sincroniza Link na Bio com o topo do Reel/Carrossel
        try:
            import vitrine_generator
            vitrine_generator.gerar_vitrine_ofertas_json(
                oportunidades_dict=oportunidades_dict,
                df_todos_produtos=df_produtos,
                output_path=vitrine_generator.DEFAULT_VITRINE_PATH,
                max_itens=cesta_total,
                scorer_fn=lambda op: calcular_score_distribuicao(op, perfil="reels"),
            )
        except Exception as vit_err:
            logging.warning(f"⚠️ Falha isolada ao atualizar Vitrine Viva (docs/ofertas.json): {vit_err}")

        # 📰 BLOCO EDITORIAL RSS (100% isolado — falha aqui nunca impacta ofertas nem SQLite)
        _executar_editorial_isolado(
            conn_db,
            oportunidades_dict=oportunidades_dict,
            forcar_execucao=args_cli.run_editorial,
        )

        # 📊 TELEMETRIA & DASHBOARD HTML DE ACOMPANHAMENTO (Automático + Painel de Vendas Reais)
        try:
            from dashboard_generator import (
                obter_membros_telegram,
                obter_metricas_facebook_page,
                registrar_metricas_execucao,
                gerar_dashboard_html,
            )
            membros_tg = obter_membros_telegram(
                os.getenv("TELEGRAM_BOT_TOKEN"),
                os.getenv("TELEGRAM_CHAT_ID"),
            )
            fb_insights = obter_metricas_facebook_page(
                os.getenv("FACEBOOK_PAGE_TOKEN"),
                os.getenv("FACEBOOK_PAGE_ID"),
            )
            qtd_ml = int((df_produtos["loja"] == "Mercado Livre").sum()) if "loja" in df_produtos.columns else 0
            qtd_magalu = int((df_produtos["loja"] == "Magalu").sum()) if "loja" in df_produtos.columns else 0
            qtd_amazon = int((df_produtos["loja"] == "Amazon Brasil").sum()) if "loja" in df_produtos.columns else 0
            hist_metricas = registrar_metricas_execucao(
                raspados_ml=qtd_ml,
                raspados_magalu=qtd_magalu,
                raspados_amazon=qtd_amazon,
                postados_telegram=len(skus_postados),
                postados_threads=posts_threads,
                postados_facebook=posts_facebook,
                postados_x=posts_x,
                membros_telegram=membros_tg,
                fb_insights=fb_insights,
                oportunidades_dict=oportunidades_dict,
            )
            gerar_dashboard_html(hist_metricas)
        except Exception as dash_err:
            logging.warning(f"Falha ao atualizar dashboard de acompanhamento: {dash_err}")
    finally:
        conn_db.close()

    logging.info("Rodada encerrada. Consulte os resultados de entrega de cada canal.")


if __name__ == "__main__":
    main()
