"""Card 4:5 (1080x1350) do Raio-X do Preço para o feed do Instagram: o histórico anotado em gráfico."""
from datetime import date
import os

from PIL import Image, ImageDraw

from media_generator import (
    OUTPUT_DIR, _ajustar_fonte_para_largura, _carregar_fonte, _colar_produto_no_palco,
    _formatar_brl, _quebrar_texto_por_px,
)

W, H, PAD = 1080, 1350, 68
FUNDO, PAPEL = (244, 246, 250), (255, 255, 255)
TEXTO, SECUNDARIO, GRADE = (17, 24, 39), (75, 85, 99), (221, 226, 235)
LINHA, REFERENCIA = (42, 120, 214), (107, 114, 128)
MANCHETE = {
    "real": "A queda é de verdade",
    "oscila": "Esse preço sobe e desce",
    "normal": "Desconto grande, preço de sempre",
}


def _resumo(a):
    hoje = _formatar_brl(a["preco"])
    if a["tipo"] == "real":
        return f"Em {a['dias_comum']} de {a['dias']} dias custava {_formatar_brl(a['comum'])}. Hoje: {hoje}."
    if a["tipo"] == "oscila":
        fecho = "Hoje está na parte baixa." if a["em_baixa"] else "Como já baixou antes, eu esperaria."
        return f"Já chegou à faixa de {_formatar_brl(a['piso'])} em {a['vezes']} momentos. {fecho}"
    return f"Anotei o preço em {a['dias']} dias e não vi {_formatar_brl(a['preco_antigo'])} em nenhum."


def _quebrar_resumo(draw, texto, fonte, largura):
    """Quebra sem separar "R$" do valor."""
    linhas = [""]
    for palavra in texto.replace("R$ ", "R$\u00a0").split(" "):
        tentativa = f"{linhas[-1]} {palavra}".strip(" ")
        if linhas[-1] and draw.textlength(tentativa, font=fonte) > largura:
            linhas.append(palavra)
        else:
            linhas[-1] = tentativa
    return linhas


def _texto(draw, x, y, texto, tamanho, cor, bold=False, ancora="la"):
    draw.text((x, y), texto, font=_carregar_fonte(tamanho, bold=bold), fill=cor, anchor=ancora)


def _grafico(draw, a, serie, caixa):
    """Escala começa em zero para não exagerar variações pequenas."""
    x0, y0, x1, y1 = caixa
    dias = [date.fromisoformat(d) for d, _ in serie]
    precos = [p for _, p in serie]
    referencia = a.get("preco_antigo") if a["tipo"] == "normal" else None
    teto = max([*precos, referencia or 0]) * 1.18
    inicio, total = dias[0], max((dias[-1] - dias[0]).days, 1)

    def px(d):
        return x0 + 14 + (x1 - x0 - 28) * (d - inicio).days / total

    def py(v):
        return y1 - (y1 - y0) * v / teto

    draw.line([(x0, y1), (x1, y1)], fill=GRADE, width=3)
    _texto(draw, x0, y1 + 16, dias[0].strftime("%d/%m"), 26, SECUNDARIO)
    _texto(draw, x1, y1 + 16, f"hoje, {dias[-1].strftime('%d/%m')}", 26, SECUNDARIO, ancora="ra")

    if referencia:
        y = py(referencia)
        for x in range(int(x0), int(x1), 24):
            draw.line([(x, y), (min(x + 13, x1), y)], fill=REFERENCIA, width=4)
        _texto(draw, x0, y - 12, f"Preço cheio do anúncio: {_formatar_brl(referencia)}", 28, SECUNDARIO, True, "ld")

    pontos = [(px(d), py(p)) for d, p in zip(dias, precos)]
    draw.line(pontos, fill=LINHA, width=6, joint="curve")
    for x, y in pontos[:-1]:
        draw.ellipse([x - 8, y - 8, x + 8, y + 8], fill=LINHA, outline=PAPEL, width=2)

    maior = max(precos[:-1])
    if not referencia and maior > precos[-1] * 1.1:
        x, y = pontos[precos.index(maior)]
        ancora = "ld" if x < (x0 + x1) / 2 else "rd"
        _texto(draw, x0 if ancora == "ld" else x1, y - 20, f"Maior anotado: {_formatar_brl(maior)}", 28, SECUNDARIO, True, ancora)

    x, y = pontos[-1]
    draw.ellipse([x - 19, y - 19, x + 19, y + 19], fill=PAPEL)
    draw.ellipse([x - 14, y - 14, x + 14, y + 14], fill=LINHA)
    # No patamar alto o rótulo fica acima, para não cruzar a linha que sobe até o ponto.
    abaixo = y + 90 < y1 and precos[-1] <= min(precos) * 1.1
    _texto(draw, x1, y + 30 if abaixo else y - 30, f"Hoje: {_formatar_brl(a['preco'])}", 40, TEXTO, True,
           "ra" if abaixo else "rd")


def gerar_card(nome, analise, serie, img_bytes=None, arquivo_saida=None):
    """`serie` inclui o preço de hoje como último ponto. Retorna o caminho do JPEG."""
    arquivo_saida = arquivo_saida or os.path.join(OUTPUT_DIR, "raio_x_preco.jpg")
    os.makedirs(os.path.dirname(arquivo_saida) or ".", exist_ok=True)
    canvas = Image.new("RGB", (W, H), FUNDO)
    draw = ImageDraw.Draw(canvas)
    largura = W - PAD * 2

    _texto(draw, PAD, 64, "RAIO-X DO PREÇO", 30, SECUNDARIO, True)
    _texto(draw, W - PAD, 64, "@gamestore.afiliado", 28, SECUNDARIO, ancora="ra")
    y = 122
    fonte = _carregar_fonte(66, bold=True)
    for linha in _quebrar_texto_por_px(draw, MANCHETE[analise["tipo"]], fonte, largura, max_linhas=2):
        draw.text((PAD, y), linha, font=fonte, fill=TEXTO)
        y += 80

    x_nome, y_nome, altura = PAD, y + 24, 150
    if img_bytes:
        draw.rounded_rectangle([PAD, y_nome, PAD + altura, y_nome + altura], radius=18, fill=PAPEL)
        if _colar_produto_no_palco(canvas, img_bytes, PAD, y_nome, altura, altura, margem=10):
            x_nome += altura + 28
    fonte = _carregar_fonte(38, bold=False)
    linhas = _quebrar_texto_por_px(draw, nome, fonte, W - PAD - x_nome, max_linhas=2)
    if x_nome == PAD:
        altura = 50 * len(linhas)
    y_linha = y_nome + (altura - 50 * len(linhas)) // 2
    for linha in linhas:
        draw.text((x_nome, y_linha), linha, font=fonte, fill=TEXTO)
        y_linha += 50

    topo, base = y_nome + altura + 32, 1048
    draw.rounded_rectangle([PAD, topo, W - PAD, base], radius=24, fill=PAPEL)
    _texto(draw, PAD + 36, topo + 28, f"Preço nos {analise['dias']} dias anotados e hoje", 28, SECUNDARIO)
    _grafico(draw, analise, serie, (PAD + 36, topo + 90, W - PAD - 36, base - 72))

    y = base + 34
    fonte = _carregar_fonte(38, bold=True)
    for linha in _quebrar_resumo(draw, _resumo(analise), fonte, largura):
        draw.text((PAD, y), linha, font=fonte, fill=TEXTO)
        y += 50
    pergunta = "Comente o produto que você quer que eu confira"
    fonte, _, _ = _ajustar_fonte_para_largura(draw, pergunta, tam_max=32, max_width=largura, bold=False)
    draw.text((PAD, H - 92), pergunta, font=fonte, fill=SECUNDARIO)

    canvas.save(arquivo_saida, format="JPEG", quality=93)
    return arquivo_saida
