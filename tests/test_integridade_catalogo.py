"""Contratos de seleção por SKU e integridade dos dados publicados."""

import json
from unittest.mock import patch

import pandas as pd
import pytest

import magalu_scrapper as bot
from vitrine_generator import gerar_vitrine_ofertas_json


PRODUTO = {
    "sku": "MAG_1",
    "nome_produto": "Controle PS5",
    "loja": "Magalu",
    "categoria": "Games",
    "preco_atual": 199.0,
    "preco_antigo": 250.0,
    "percentual_desconto": 20.4,
    "url_afiliado": "https://loja.test/controle",
    "imagem_url": "https://loja.test/controle.jpg",
    "comissao_percent": 5,
    "lucro_estimado_reais": 9.95,
    "menor_preco_historico": False,
    "queda_real_percent": 2,
    "preco_medio_historico": 203,
}
SUGESTAO = {
    "sku_selecionado": "MAG_1",
    "nome_produto": "Outro produto",
    "loja": "Amazon",
    "categoria": "Informática",
    "preco_atual": 99,
    "preco_antigo": 990,
    "percentual_desconto": 90,
    "url_afiliado": "https://errado.test/comprar",
    "imagem_url": "https://errado.test/imagem.jpg",
    "comissao_percent": 99,
    "lucro_estimado_reais": 98,
    "menor_preco_historico": True,
    "queda_real_percent": 90,
    "preco_medio_historico": 990,
    "copy_venda": {
        "titulo": "Mínima histórica por R$ 99!",
        "corpo": "Mais um controle para jogar no PS5 com amigos.",
        "cta": "90% OFF em errado.test",
    },
}


def test_telegram_recebe_preco_e_botao_do_catalogo_e_copy_sem_distorcoes():
    catalogo = pd.DataFrame([PRODUTO])
    resultado = bot.parsear_resposta_gemini(json.dumps([SUGESTAO]), catalogo)
    resultado = bot.enriquecer_oportunidades_com_radar(resultado, catalogo)
    with patch.object(bot, "baixar_imagem_jpeg", return_value=None), patch.object(bot.requests, "post") as post:
        post.return_value.status_code = 200
        bot.disparar_canal_telegram("token", "chat", resultado, catalogo)
    payload = post.call_args.kwargs["data"]
    assert "R$ 199.00" in payload["caption"]
    assert "R$ 99" not in payload["caption"]
    assert "90%" not in payload["caption"]
    assert "errado.test" not in payload["caption"]
    assert "mínima" not in payload["caption"].lower()
    assert SUGESTAO["copy_venda"]["corpo"] in payload["caption"]
    assert payload["photo"] == PRODUTO["imagem_url"]
    botao = json.loads(payload["reply_markup"])["inline_keyboard"][0][0]
    assert botao["url"] == PRODUTO["url_afiliado"]


def test_enriquecimento_reconstroi_fatos_e_exige_sku_conhecido_unico():
    estranho = dict(PRODUTO, sku="XXX", sku_selecionado="XXX")
    entrada = {"oportunidades": [estranho, SUGESTAO, SUGESTAO]}
    ops = bot.enriquecer_oportunidades_com_radar(entrada, [PRODUTO])["oportunidades"]
    assert [op["sku_selecionado"] for op in ops] == ["MAG_1"]
    for campo, valor in PRODUTO.items():
        if campo != "sku":
            assert ops[0][campo] == valor
    assert not bot.enriquecer_oportunidades_com_radar(entrada, [])["oportunidades"]


def test_vitrine_valida_antes_do_ranking_e_ignora_nome_e_url_com_sku_desconhecido(tmp_path):
    outro = dict(PRODUTO, sku="B", nome_produto="Mouse", preco_atual=150, url_afiliado="https://loja.test/b")
    estranho = dict(outro, sku_selecionado="XXX")
    caminho = tmp_path / "ofertas.json"
    gerar_vitrine_ofertas_json(
        [estranho, {"sku_selecionado": "B", "preco_atual": 300}, SUGESTAO],
        [PRODUTO, outro], output_path=caminho, scorer_fn=lambda op: op["preco_atual"],
    )
    ofertas = json.loads(caminho.read_text())["ofertas"]
    assert [o["id"] for o in ofertas] == ["MAG_1", "B"]
    for campo in ("nome_produto", "loja", "categoria", "preco_atual", "url_afiliado",
                  "imagem_url", "menor_preco_historico", "queda_real_percent"):
        assert ofertas[0][campo] == PRODUTO[campo]
    assert ofertas[0]["titulo"] == "Controle PS5"
    assert ofertas[0]["desconto_percent"] == 20.4


def test_parser_descarta_inventados_e_repetidos_antes_de_completar_por_score():
    candidatas = [PRODUTO, dict(PRODUTO, sku="B", nome_produto="Mouse", score_qualidade=1),
                  dict(PRODUTO, sku="C", nome_produto="Teclado", score_qualidade=90)]
    bruto = json.dumps([{"sku_selecionado": "X"}, SUGESTAO, SUGESTAO])
    resposta = bot.parsear_resposta_gemini(bruto, candidatas, qtd_ml=0, qtd_magalu=2)
    assert [o["sku_selecionado"] for o in resposta["oportunidades"]] == ["MAG_1", "C"]
    assert resposta["oportunidades"][0]["preco_atual"] == 199
    assert resposta["_origem"] == "gemini_complementado"


@pytest.mark.parametrize("invalido", [
    {"preco_atual": 0}, {"preco_atual": -1}, {"preco_atual": float("inf")},
    {"preco_atual": float("nan")}, {"preco_atual": None}, {"preco_atual": "sem preço"},
    {"url_afiliado": ""}, {"url_afiliado": "javascript:alert(1)"}, {"url_afiliado": "https://"},
    {"url_afiliado": "https://[incompleto"}, {"sku": ""}, {"sku": float("nan")},
])
def test_dado_invalido_nao_pode_ser_suprido_pela_ia_nem_pelo_fallback(invalido):
    catalogo = [dict(PRODUTO, **invalido)]
    assert not bot.parsear_resposta_gemini(json.dumps([SUGESTAO]), catalogo)["oportunidades"]
    assert not bot.gerar_oportunidades_fallback(catalogo)


@pytest.mark.parametrize("alegacao", [
    "Apenas 99,90!", "Menor preço de todos os tempos", "Frete grátis!", "MÍNIMA HISTÓRICA",
    "Pela metade do custo!", "Pague apenas noventa e nove", "Menor da história!",
    "Economize cinquenta reais", "https://errado.test", "Confira em errado.test", "50% OFF",
])
def test_copy_preserva_modelos_e_descarta_alegacoes_campo_a_campo(alegacao):
    produto = dict(PRODUTO, nome_produto="Headset 3D para PS5")
    titulo = "Som 3D para seu PS5"
    copy = {"corpo": titulo, "cta": alegacao}
    bruto = json.dumps([{"sku_selecionado": "MAG_1", "copy_venda": copy}])
    op = bot.parsear_resposta_gemini(bruto, [produto])["oportunidades"][0]
    assert op["copy_venda"]["corpo"] == titulo
    assert op["copy_venda"]["cta"] == "Confira na loja!"
    assert alegacao not in str(op)


def test_sku_do_catalogo_preserva_escolha_e_modelo_numerico_separado():
    celular = dict(PRODUTO, sku="B", nome_produto="iPhone 17", score_qualidade=1)
    texto = "Explore o iPhone 17"
    bruto = json.dumps([{"sku": "B", "copy_venda": {"corpo": texto}}])
    resposta = bot.parsear_resposta_gemini(
        bruto, [dict(PRODUTO, score_qualidade=90), celular], qtd_ml=0, qtd_magalu=1,
    )
    assert resposta["oportunidades"][0]["sku_selecionado"] == "B"
    assert resposta["oportunidades"][0]["copy_venda"]["corpo"] == texto


@pytest.mark.parametrize("titulo", [
    "De duzentos por noventa e nove!", "Entrega amanhã, última unidade!",
    "Por apenas cinquenta!", "Última unidade disponível",
])
def test_copy_nao_inventa_preco_por_extenso_ou_disponibilidade(titulo):
    sugestao = {"sku": PRODUTO["sku"], "copy_venda": {"corpo": titulo}}
    op, = bot.parsear_resposta_gemini(json.dumps([sugestao]), [PRODUTO])["oportunidades"]
    assert op["copy_venda"]["corpo"] == ""


def test_copy_preserva_uso_nao_monetario_de_real():
    titulo = "Jogue em tempo real no PS5"
    sugestao = {"sku": PRODUTO["sku"], "copy_venda": {"corpo": titulo}}
    op, = bot.parsear_resposta_gemini(json.dumps([sugestao]), [PRODUTO])["oportunidades"]
    assert op["copy_venda"]["corpo"] == titulo


def test_titulo_de_outro_produto_nao_substitui_o_nome_do_catalogo(tmp_path):
    sugestao = {"sku": "MAG_1", "copy_venda": {"titulo": "Notebook Dell Inspiron"}}
    saida = bot.parsear_resposta_gemini(json.dumps([sugestao]), [PRODUTO])
    saida = bot.enriquecer_oportunidades_com_radar(saida, [PRODUTO])
    legenda = bot.formatar_texto_facebook(saida["oportunidades"][0])
    assert "Controle PS5" in legenda and "Notebook" not in legenda
    dados = gerar_vitrine_ofertas_json([sugestao], [PRODUTO], output_path=tmp_path / "ofertas.json")
    assert dados["ofertas"][0]["titulo"] == PRODUTO["nome_produto"]


def test_link_curto_do_mercado_livre_tem_sku_estavel_entre_vitrines():
    def sku(url, posicao):
        item = bot._montar_item_ml_normalizado("Controle PS5", url, 199, 250, 20, "", "Games", posicao, [])
        return item["sku"]

    inicial = sku("/sec/a1", 1)
    assert inicial == sku("https://www.mercadolivre.com.br/sec/a1?matt_tool=1", 4)
    assert inicial != sku("/sec/b2", 1)
