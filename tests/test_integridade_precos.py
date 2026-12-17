from unittest.mock import patch

import pandas as pd
import pytest

import instagram_publisher
import magalu_scrapper as bot
import media_generator
import storage_db
import vitrine_generator


@pytest.fixture
def banco(tmp_path):
    conn = storage_db.conectar_db(tmp_path / "precos.db")
    storage_db.inicializar_db(conn)
    yield conn
    conn.close()


def observar(conn, precos):
    for dia, preco in enumerate(precos, 1):
        storage_db.registrar_preco_dia(conn, "ML_SSD", "Mercado Livre", preco, data_coleta=f"2026-11-{dia:02d}")


@pytest.fixture
def oferta():
    return {
        "sku": "ML_SSD", "sku_selecionado": "ML_SSD", "loja": "Mercado Livre",
        "nome_produto": "SSD Gamer", "url_afiliado": "https://www.mercadolivre.com.br/p/MLB1234",
        "preco_atual": 357.74, "preco_antigo": 382.67, "percentual_desconto": 40,
        "preco_medio_historico": 408.4, "queda_real_percent": 12.4,
    }


def test_minima_estrita_inclui_menor_leitura_de_hoje(banco, oferta):
    observar(banco, [100] * 5)
    sinais = []
    for preco in (80, 90, 80, 79):
        item, = bot.enriquecer_e_atualizar_historico_precos(
            [dict(oferta, preco_atual=preco)], conn=banco, data_coleta="2026-11-06"
        )
        sinais.append(item["menor_preco_historico"])
    assert sinais == [True, False, False, True]


def test_hoje_nao_conta_para_amostra_nem_mediana_e_janela_tem_limite(banco, oferta):
    observar(banco, [90, 100, 110, 120, 80])
    storage_db.registrar_preco_dia(banco, "ML_SSD", "Mercado Livre", 150, data_coleta="2026-01-01")
    item, = bot.enriquecer_e_atualizar_historico_precos(
        [dict(oferta, preco_atual=70)], conn=banco, dias=365, data_coleta="2026-11-05"
    )
    assert item["preco_medio_historico"] == 105
    assert not item["menor_preco_historico"]


def test_radar_normaliza_catalogo_antes_do_ranking(banco, oferta):
    observar(banco, [408.4] * 5)
    resultado = bot.enriquecer_e_atualizar_historico_precos(
        pd.DataFrame([oferta]), conn=banco, data_coleta="2026-11-06"
    ).iloc[0]
    assert resultado["queda_real_percent"] == 12.4
    assert resultado["percentual_desconto"] == 6.51


@pytest.mark.parametrize("antigo", [None, 350, 357.74, float("inf"), float("nan"), "inválido"])
def test_sem_referencia_valida_nao_existe_desconto(antigo):
    assert bot.calcular_desconto_efetivo(357.74, antigo, 408.4, 40, 12.4) == (0, 0, False)


def test_desconto_e_economia_usam_preco_da_loja():
    assert bot.calcular_desconto_efetivo(357.74, 382.67, 408.4, 40, 12.4) == (6.51, 24.93, True)


@pytest.mark.parametrize("antigo, pct, eco", [(382.67, 6.51, 24.93), (None, 0, 0)])
def test_vitrine_separa_desconto_e_queda(tmp_path, oferta, antigo, pct, eco):
    oferta["preco_antigo"] = antigo
    resultado = vitrine_generator.gerar_vitrine_ofertas_json(
        {"oportunidades": [oferta]}, output_path=tmp_path / "ofertas.json"
    )
    item, = resultado["ofertas"]
    assert item["queda_real_percent"] == 12.4
    assert item["desconto_percent"] == pct
    assert item["preco_referencia"] == (antigo or 0)
    assert item["economia_reais"] == eco
    assert item["destaque"] == ("6,51% OFF" if antigo else "Oferta verificada")


def test_fallback_conserva_centavos_e_descreve_a_mediana_observada(oferta):
    item, = bot.gerar_oportunidades_fallback([oferta])
    assert item["percentual_desconto"] == 6.51
    assert "24,93" in item["copy_venda"]["cta"]
    assert "mediana" in item["copy_venda"]["corpo"]
    assert "6 meses" not in item["copy_venda"]["corpo"]
    roteiro = media_generator.montar_roteiro_locucao_oferta(item)
    assert "24 reais e 93 centavos" in roteiro


def test_sem_preco_antigo_legendas_e_voz_nao_anunciam_economia(oferta):
    oferta.pop("preco_antigo")
    oferta["menor_preco_historico"] = True
    item, = bot.gerar_oportunidades_fallback([oferta])
    with patch.object(bot.requests, "post") as post:
        post.return_value.status_code = 200
        assert bot.enviar_oportunidade_telegram("token", "chat", item)
    textos = [
        post.call_args.kwargs["data"]["text"],
        bot.formatar_oportunidades_html({"oportunidades": [oferta]}),
        bot.formatar_texto_facebook(oferta),
        bot.formatar_legenda_top3_facebook([oferta]),
        instagram_publisher.formatar_legenda_ig(oferta),
        instagram_publisher.formatar_legenda_carrossel_ig([(oferta, b"", None, "")]),
        media_generator.montar_roteiro_locucao_oferta(oferta),
    ]
    for texto in textos:
        assert "180" not in texto
        assert "OFF" not in texto
        assert "economi" not in texto.lower()
        assert "Média anterior" not in texto
