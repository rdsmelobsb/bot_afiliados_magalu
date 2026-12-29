"""
Raio-X do Preço: um post por dia comparando o preço de hoje com o histórico próprio.

O texto sai de modelos fixos, sem IA, e só cita números coletados pelo bot.
Tipos:
  - "real":   preço bem abaixo do que era cobrado na maior parte dos dias anotados;
  - "oscila": preço que já foi e voltou ao patamar baixo mais de uma vez;
  - "normal": a loja anuncia desconto alto, mas o preço é o de sempre no período.
Seleciona e escreve; o envio fica no script principal.
"""
from collections import Counter
from datetime import datetime, timedelta
import math
import statistics
from zoneinfo import ZoneInfo

import storage_db

CANAL = "raio_x"
CHAVE_DIA = "raio_x_ultimo_dia"
CHAVE_TIPO = "raio_x_ultimo_tipo"
TIPOS = ("real", "oscila", "normal")

MIN_DIAS = 12
MIN_DIAS_NORMAL = 15
# Promoção de duas ou três semanas parece "preço de sempre"; por isso o período mínimo.
MIN_PERIODO_NORMAL = 30
MIN_PRECO = 60.0
# Acima disso é mais provável erro de cadastro ou troca de variação do que promoção.
MAX_QUEDA = 0.60
DIAS_SEM_REPETIR = 30


def _valor(bruto):
    try:
        valor = float(bruto)
    except (TypeError, ValueError):
        return 0.0
    return round(valor, 2) if math.isfinite(valor) and valor > 0 else 0.0


def _brl(valor):
    texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {texto}"


def _data(iso):
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m")


def _nome(bruto, limite=80):
    nome = " ".join(str(bruto or "").split())
    if len(nome) > limite:
        nome = nome[:limite].rsplit(" ", 1)[0].rstrip(" ,-") + "..."
    return nome


def _entradas_no_patamar_baixo(precos, piso):
    """Conta quantas vezes o preço chegou ao piso; só vale nova entrada após subir 20%."""
    entradas, em_baixa = 0, False
    for preco in precos:
        if preco <= piso * 1.03:
            entradas += not em_baixa
            em_baixa = True
        elif preco >= piso * 1.20:
            em_baixa = False
    return entradas


def analisar(preco, preco_antigo, serie, hoje):
    """
    Classifica o produto. `serie` traz (data ISO, preço mínimo do dia) dos dias anteriores, em ordem.
    Retorna None quando o histórico não sustenta nenhuma afirmação.
    """
    preco, preco_antigo = _valor(preco), _valor(preco_antigo)
    if preco < MIN_PRECO or len(serie) < MIN_DIAS:
        return None
    precos = [p for _, p in serie]
    menor, maior = min(precos), max(precos)
    mediana = statistics.median(precos)
    comum, dias_comum = Counter(precos).most_common(1)[0]
    base = {
        "preco": preco, "dias": len(serie), "inicio": serie[0][0], "fim": serie[-1][0],
        "menor": menor, "maior": maior, "comum": comum, "dias_comum": dias_comum,
    }
    if 1 - preco / maior > MAX_QUEDA or 1 - menor / maior > MAX_QUEDA:
        return None

    piso = min(menor, preco)
    vezes = _entradas_no_patamar_baixo([*precos, preco], piso)
    altos = [p for p in precos if p >= piso * 1.20]
    if vezes >= 2 and len(altos) >= 4 and (preco <= piso * 1.03 or preco >= piso * 1.20):
        return {
            **base, "tipo": "oscila", "piso": piso, "vezes": vezes,
            "dias_altos": len(altos), "alto_de": min(altos), "em_baixa": preco <= piso * 1.03,
            "forca": 1 - piso / statistics.median(altos),
        }

    queda = 1 - preco / comum
    if queda >= 0.15 and preco <= mediana * 0.85 and dias_comum >= 5 and preco <= menor * 1.03:
        return {**base, "tipo": "real", "queda": queda, "forca": queda}

    periodo = (datetime.fromisoformat(hoje) - datetime.fromisoformat(serie[0][0])).days
    anunciado = 1 - preco / preco_antigo if preco_antigo > preco else 0.0
    if (len(serie) >= MIN_DIAS_NORMAL and periodo >= MIN_PERIODO_NORMAL and anunciado >= 0.25
            and abs(preco / mediana - 1) <= 0.03 and preco_antigo > maior * 1.15
            and maior <= preco * 1.15):
        return {
            **base, "tipo": "normal", "preco_antigo": preco_antigo,
            "anunciado": anunciado, "forca": anunciado,
        }
    return None


def montar_texto(nome, analise):
    """Texto puro; não acusa a loja nem fala de período que o bot não acompanhou."""
    a = analise
    periodo = f"{a['dias']} dias, entre {_data(a['inicio'])} e {_data(a['fim'])}"
    preco = _brl(a["preco"])
    if a["tipo"] == "real":
        if a["preco"] < a["menor"]:
            fecho = "É o menor preço que já anotei desse produto."
        else:
            fecho = "Está no menor patamar que já anotei desse produto."
        linhas = [
            "🔎 RAIO-X DO PREÇO: a queda é de verdade", "", nome, "",
            f"Anotei o preço em {periodo}. Em {a['dias_comum']} deles custava {_brl(a['comum'])}.",
            f"Hoje está por {preco}: {math.floor(a['queda'] * 100)}% abaixo disso.", "", fecho,
        ]
    elif a["tipo"] == "oscila":
        linhas = [
            "🔎 RAIO-X DO PREÇO: esse sobe e desce", "", nome, "",
            f"Anotei o preço em {periodo}.",
            f"Contando com hoje, já chegou à faixa de {_brl(a['piso'])} em {a['vezes']} momentos diferentes."
            if a["em_baixa"] else
            f"Ele já chegou à faixa de {_brl(a['piso'])} em {a['vezes']} momentos diferentes.",
            f"Em outros {a['dias_altos']} dias, custava {_brl(a['alto_de'])} ou mais.", "",
            f"Hoje está por {preco}: é a parte baixa. Se você já queria, é um bom momento."
            if a["em_baixa"] else
            f"Hoje está por {preco}. Como já baixou antes, eu esperaria.",
        ]
    else:
        visto = (
            f"custava {_brl(a['menor'])} em todos" if a["menor"] == a["maior"]
            else f"ficou sempre entre {_brl(a['menor'])} e {_brl(a['maior'])}"
        )
        linhas = [
            "🔎 RAIO-X DO PREÇO: desconto grande, preço de sempre", "", nome, "",
            f"Anúncio: de {_brl(a['preco_antigo'])} por {preco}, "
            f"{math.floor(a['anunciado'] * 100)}% off.",
            f"Anotei o preço em {periodo}: {visto}.", "",
            "O preço cheio pode ter valido antes disso, mas eu não vi nesse período.",
            "Pode até ser um preço justo. Só não precisa comprar com pressa.",
        ]
    linhas += ["", "💬 Quer que eu confira o preço de qual produto?"]
    return "\n".join(linhas)


def recomenda_compra(analise):
    """Só esses casos levam link de compra."""
    return analise["tipo"] == "real" or bool(analise.get("em_baixa"))


def hoje_brt(agora=None):
    return (agora or datetime.now(ZoneInfo("America/Sao_Paulo"))).strftime("%Y-%m-%d")


def ja_publicado_hoje(conn, agora=None):
    return storage_db.obter_metadado(conn, CHAVE_DIA)[0] == hoje_brt(agora)


def _skus_postados(conn, dias, so_raio_x=False):
    limite = (datetime.now() - timedelta(days=dias)).isoformat()
    sql = "SELECT DISTINCT sku FROM historico_postados WHERE postado_em > ?"
    params = [limite]
    if so_raio_x:
        sql += " AND canal_resumo LIKE ?"
        params.append(f"{CANAL}%")
    return {row["sku"] for row in conn.execute(sql, params)}


def escolher(conn, produtos, filtro=None, data_referencia=None):
    """Escolhe o caso do dia, evitando repetir o tipo do último post."""
    hoje = data_referencia or datetime.now().strftime("%Y-%m-%d")
    desde = (datetime.fromisoformat(hoje) - timedelta(days=180)).strftime("%Y-%m-%d")
    recentes = _skus_postados(conn, 3)
    repetidos = _skus_postados(conn, DIAS_SEM_REPETIR, so_raio_x=True)
    # O canal não deve questionar um desconto que ele mesmo divulgou.
    divulgados = _skus_postados(conn, DIAS_SEM_REPETIR)

    casos = []
    for item in produtos:
        sku, loja = str(item.get("sku") or "").strip(), str(item.get("loja") or "").strip()
        if not sku or sku in recentes or sku in repetidos or (filtro and not filtro(item)):
            continue
        serie = [
            (row["data_coleta"], round(float(row["preco_min_dia"]), 2))
            for row in conn.execute(
                """SELECT data_coleta, preco_min_dia FROM historico_precos
                   WHERE sku = ? AND loja = ? AND data_coleta >= ? AND data_coleta < ?
                     AND preco_min_dia > 0 ORDER BY data_coleta""",
                (sku, loja, desde, hoje),
            )
        ]
        analise = analisar(item.get("preco_atual"), item.get("preco_antigo"), serie, hoje)
        if not analise or (analise["tipo"] == "normal" and sku in divulgados):
            continue
        casos.append((item, analise, serie))
    if not casos:
        return None

    ultimo = storage_db.obter_metadado(conn, CHAVE_TIPO)[0]
    inicio = TIPOS.index(ultimo) + 1 if ultimo in TIPOS else 0
    ordem = {tipo: (i - inicio) % len(TIPOS) for i, tipo in enumerate(TIPOS)}
    item, analise, serie = min(casos, key=lambda c: (ordem[c[1]["tipo"]], -c[1]["forca"], str(c[0]["sku"])))

    texto = montar_texto(_nome(item.get("nome_produto")), analise)
    url = str(item.get("url_afiliado") or "") if recomenda_compra(analise) else ""
    if url:
        texto += "\n\nPosso ganhar comissão se você comprar pelo link."
    return {
        "tipo": analise["tipo"],
        "analise": analise,
        "serie": [*serie, (hoje, analise["preco"])],
        "oferta": {
            "sku_selecionado": str(item["sku"]), "nome_produto": _nome(item.get("nome_produto")),
            "loja": item.get("loja"), "categoria": item.get("categoria"),
            "preco_atual": analise["preco"], "imagem_url": item.get("imagem_url"),
            "url_afiliado": url, "legenda_pronta": texto,
        },
    }


def legenda_instagram(caso, link_no_telegram):
    """Links não são clicáveis na legenda; o produto pode não estar na vitrine da bio."""
    linhas = [montar_texto(caso["oferta"]["nome_produto"], caso["analise"])]
    if link_no_telegram and recomenda_compra(caso["analise"]):
        linhas += ["", "🔗 O link está no canal do Telegram: @promosgeektech",
                   "Posso ganhar comissão se você comprar por ele."]
    return "\n".join([*linhas, "", "#RaioXDoPreco #PromocaoGamer #Gamestore"])


def marcar_publicado(conn, caso, agora=None):
    storage_db.definir_metadado(conn, CHAVE_DIA, hoje_brt(agora))
    storage_db.definir_metadado(conn, CHAVE_TIPO, caso["tipo"])
    conn.commit()
