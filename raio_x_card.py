"""Card 4:5 (1080x1350) do Raio-X do Preço para o feed do Instagram: o histórico anotado em gráfico."""
from datetime import date
import math
import os

from PIL import Image, ImageDraw, ImageFont

from media_generator import OUTPUT_DIR, _colar_produto_no_palco, _formatar_brl

W, H, PAD = 1080, 1350, 64
MIN_TEXTO = 34  # Cerca de 12 px na tela do celular, onde o card aparece com uns 390 px de largura.
K = 2  # Desenha no dobro do tamanho e reduz no fim, para linhas e curvas sem serrilhado.
FONTE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts", "Archivo.ttf")
CLARO = (250, 250, 245)
# fundo, destaque, texto secundário (contraste >= 4,5:1 sobre o fundo), área do gráfico
CORES = {
    "real": ((6, 60, 45), (190, 245, 70), (170, 205, 190), (190, 245, 70)),
    "oscila": ((38, 28, 110), (255, 200, 60), (190, 186, 230), (150, 120, 255)),
    "normal": ((94, 16, 40), (255, 150, 120), (232, 184, 194), (255, 150, 120)),
}


def _fonte(tamanho, peso=500, largura=100):
    fonte = ImageFont.truetype(FONTE, round(tamanho * K))
    fonte.set_variation_by_axes([peso, largura])
    return fonte


def _misturar(cor_a, cor_b, parte_b):
    return tuple(round(a + (b - a) * parte_b) for a, b in zip(cor_a, cor_b))


def _texto(draw, x, y, texto, fonte, cor, ancora="ls"):
    draw.text((x * K, y * K), texto, font=fonte, fill=cor, anchor=ancora)


def _caber(texto, tamanho, largura_max, peso, largura=100):
    """Maior fonte, até `tamanho`, em que o texto cabe na largura."""
    fonte = _fonte(tamanho, peso, largura)
    medida = fonte.getlength(texto) / K
    return fonte if medida <= largura_max else _fonte(tamanho * largura_max / medida * 0.99, peso, largura)


def _quebrar(texto, fonte, largura_max, max_linhas):
    """Quebra por palavra, sem separar "R$" do valor; corta com reticências se passar do limite."""
    linhas = [""]
    for palavra in " ".join(str(texto).split()).replace("R$ ", "R$\u00a0").split(" "):
        tentativa = f"{linhas[-1]} {palavra}".strip(" ")
        if linhas[-1] and fonte.getlength(tentativa) > largura_max * K:
            linhas.append(palavra)
        else:
            linhas[-1] = tentativa
    if len(linhas) > max_linhas:
        ultima = linhas[max_linhas - 1]
        while ultima and fonte.getlength(ultima + "…") > largura_max * K:
            ultima = ultima[:-1]
        linhas = [*linhas[:max_linhas - 1], ultima.rstrip(" ,.-…") + "…"]
    return linhas


def _mensagens(a):
    """(número de destaque, manchete, resumo)."""
    hoje = _formatar_brl(a["preco"])
    if a["tipo"] == "real":
        todos = a["dias_comum"] == a["dias"]
        dias = f"Nos {a['dias']} dias" if todos else f"Em {a['dias_comum']} dos {a['dias']} dias"
        return (
            f"−{math.floor(a['queda'] * 100)}%", "A queda é de verdade",
            f"{dias} que anotei custava {_formatar_brl(a['comum'])}.",
        )
    if a["tipo"] == "oscila":
        if a["em_baixa"]:
            return hoje, "Sobe e desce. Hoje está na baixa", f"É a {a['vezes']}ª vez que vejo o preço nessa faixa."
        return hoje, "Sobe e desce. Eu esperaria", (
            f"Já vi na faixa de {_formatar_brl(a['piso'])} em {a['vezes']} momentos."
        )
    return (
        f"{math.floor(a['anunciado'] * 100)}% off?", "Desconto grande, preço de sempre",
        f"Em {a['dias']} dias, não vi {_formatar_brl(a['preco_antigo'])} em nenhum.",
    )


def _etiqueta(draw, x, y, texto, fundo, cor, lado):
    """Etiqueta do preço de hoje; `lado` diz se fica acima ou abaixo do ponto."""
    fonte = _fonte(40, 800)
    largura, altura = fonte.getlength(texto) / K + 44, 68
    x1 = min(x + 34, W - PAD)
    topo = y - 34 - altura if lado == "acima" else y + 34
    draw.rounded_rectangle([(x1 - largura) * K, topo * K, x1 * K, (topo + altura) * K], radius=18 * K, fill=fundo)
    draw.text(((x1 - largura / 2) * K, (topo + altura / 2) * K), texto, font=fonte, fill=cor, anchor="mm")


def _grafico(canvas, a, serie, topo, base, cores):
    """Ocupa a largura toda. A escala começa em zero para não exagerar variações pequenas."""
    fundo, destaque, suave, area = cores
    draw = ImageDraw.Draw(canvas)
    dias = [date.fromisoformat(d) for d, _ in serie]
    precos = [p for _, p in serie]
    referencia = a["preco_antigo"] if a["tipo"] == "normal" else None
    teto = max([*precos, referencia or 0])
    inicio, total = dias[0], max((dias[-1] - dias[0]).days, 1)
    fim_x = W - PAD - 26

    def px(d):
        return PAD + 14 + (fim_x - PAD - 14) * (d - inicio).days / total

    def py(v):
        return base - (base - topo) * v / teto

    pontos = [(px(d), py(p)) for d, p in zip(dias, precos)]
    # Em degraus: o preço muda de uma vez, não aos poucos.
    degraus = [(PAD, pontos[0][1]), pontos[0]]
    for (_, y_ant), (x, y) in zip(pontos, pontos[1:]):
        degraus += [(x, y_ant), (x, y)]

    # Área em degradê, do destaque ao fundo.
    contorno = [*degraus, (fim_x, base), (PAD, base)]
    mascara = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mascara).polygon([(x * K, y * K) for x, y in contorno], fill=255)
    y_min = min(y for _, y in pontos)
    tinta = Image.new("RGB", canvas.size, fundo)
    pincel = ImageDraw.Draw(tinta)
    for y in range(int(y_min * K), int(base * K) + 1):
        forca = 0.60 * (1 - (y / K - y_min) / max(base - y_min, 1)) + 0.06
        pincel.line([(0, y), (W * K, y)], fill=_misturar(fundo, area, forca))
    canvas.paste(tinta, (0, 0), mascara)

    if referencia:
        y = py(referencia)
        for x in range(PAD, W - PAD - 16, 30):
            draw.line([(x * K, y * K), ((x + 17) * K, y * K)], fill=CLARO, width=4 * K)
        _texto(draw, PAD, y - 18, f"Preço cheio do anúncio: {_formatar_brl(referencia)}", _fonte(36, 700), CLARO)

    draw.line([(x * K, y * K) for x, y in degraus], fill=destaque, width=10 * K, joint="curve")
    for x, y in pontos[:-1]:
        draw.ellipse([(x - 7) * K, (y - 7) * K, (x + 7) * K, (y + 7) * K], fill=fundo)

    baixo = precos[-1] <= min(precos) * 1.1 and base - pontos[-1][1] > 130
    maior = max(precos[:-1])
    x = min(max(pontos[precos.index(maior)][0], PAD), W - PAD - 420)
    # Com a etiqueta de hoje no alto, um rótulo à direita ficaria por baixo dela.
    if not referencia and maior > precos[-1] * 1.1 and (baixo or x < W / 2 - 60):
        _texto(draw, PAD if x < PAD + 20 else x, py(maior) - 24, f"Já custou {_formatar_brl(maior)}", _fonte(36, 700), CLARO)

    x, y = pontos[-1]
    for raio, cor in ((26, fundo), (18, CLARO)):
        draw.ellipse([(x - raio) * K, (y - raio) * K, (x + raio) * K, (y + raio) * K], fill=cor)
    rotulo = "Hoje" if a["tipo"] == "oscila" else f"Hoje {_formatar_brl(a['preco'])}"
    if not baixo:
        # Sobe o bastante para não cobrir a linha dos dias anteriores.
        y = min(py_ for px_, py_ in degraus if px_ >= x - 320)
    _etiqueta(draw, x, y, rotulo, CLARO, fundo, "abaixo" if baixo else "acima")

    fonte = _fonte(MIN_TEXTO, 600)
    _texto(draw, PAD, base + 48, dias[0].strftime("%d/%m"), fonte, suave)
    _texto(draw, W - PAD, base + 48, dias[-1].strftime("%d/%m"), fonte, suave, "rs")
    _texto(draw, W / 2, base + 48, "cada ponto é um dia anotado", _fonte(MIN_TEXTO, 500), suave, "ms")


def gerar_card(nome, analise, serie, img_bytes=None, arquivo_saida=None):
    """`serie` inclui o preço de hoje como último ponto. Retorna o caminho do JPEG."""
    arquivo_saida = arquivo_saida or os.path.join(OUTPUT_DIR, "raio_x_preco.jpg")
    os.makedirs(os.path.dirname(arquivo_saida) or ".", exist_ok=True)
    cores = fundo, destaque, suave, _ = CORES[analise["tipo"]]
    canvas = Image.new("RGB", (W * K, H * K), fundo)
    draw = ImageDraw.Draw(canvas)
    largura = W - PAD * 2
    numero, manchete, resumo = _mensagens(analise)

    _texto(draw, PAD, 90, "Raio-X do Preço", _fonte(38, 800, 112), CLARO)
    _texto(draw, W - PAD, 90, "@gamestore.afiliado", _fonte(MIN_TEXTO, 500), suave, "rs")

    foto = 236 if img_bytes else 0
    if foto:
        x, y = W - PAD - foto, 138
        # A foto entra em um quadro próprio porque o auxiliar trabalha em pixels finais.
        quadro = Image.new("RGB", (foto * K, foto * K), (255, 255, 255))
        if _colar_produto_no_palco(quadro, img_bytes, 0, 0, foto * K, foto * K, margem=14 * K):
            mascara = Image.new("L", quadro.size, 0)
            ImageDraw.Draw(mascara).rounded_rectangle([0, 0, foto * K, foto * K], radius=28 * K, fill=255)
            canvas.paste(quadro, (x * K, y * K), mascara)
        else:
            foto = 0
    livre = largura - (foto + 32 if foto else 0)
    _texto(draw, PAD - 6, 310, numero, _caber(numero, 220, livre, 900, 110), destaque)
    fonte = _fonte(38, 500)
    y = 374
    for linha in _quebrar(nome, fonte, livre, 2):
        _texto(draw, PAD, y, linha, fonte, suave)
        y += 44

    _texto(draw, PAD, 520, manchete, _caber(manchete, 60, largura, 800), CLARO)
    _grafico(canvas, analise, serie, 660, 1070, cores)

    _texto(draw, PAD, 1206, resumo, _caber(resumo, 42, largura, 600), CLARO)
    _texto(draw, PAD, H - 46, "Comente o produto que você quer que eu confira", _fonte(36, 700), destaque)

    canvas.resize((W, H), Image.Resampling.LANCZOS).save(arquivo_saida, format="JPEG", quality=93)
    return arquivo_saida
