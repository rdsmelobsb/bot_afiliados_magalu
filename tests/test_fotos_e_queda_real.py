"""Foto da Magalu reaproveitada do Telegram e filtro de queda real de preço."""
from datetime import date, timedelta
import json
import logging
from unittest.mock import Mock

import pandas as pd
import pytest

import magalu_scrapper as bot
import storage_db
from tests.test_rodada_integrada import rodada  # noqa: F401

FOTO = "https://a-static.mlcdn.com.br/800x600/jogo/1.jpg"
JPEG = b"\xff\xd8" + b"x" * 1000


@pytest.fixture(autouse=True)
def sem_cache(monkeypatch):
    monkeypatch.setattr(bot, "_FOTOS_NO_TELEGRAM", {})
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "segredo")


def _get(url, **kwargs):
    if "mlcdn" in url:
        return Mock(status_code=403, content=b"bloqueado" * 100)
    if url.endswith("/getFile"):
        assert kwargs["params"] == {"file_id": "grande"}
        resp = Mock(status_code=200)
        resp.json.return_value = {"result": {"file_path": "photos/1.jpg"}}
        return resp
    assert url.endswith("/photos/1.jpg")
    return Mock(status_code=200, content=JPEG)


def test_foto_bloqueada_pelo_cdn_vem_do_post_no_telegram(monkeypatch):
    enviado = Mock(status_code=200)
    enviado.json.return_value = {"result": {"photo": [{"file_id": "mini"}, {"file_id": "grande"}]}}
    monkeypatch.setattr(bot.requests, "get", Mock(side_effect=_get))
    monkeypatch.setattr(bot.requests, "post", Mock(return_value=enviado))
    assert bot.baixar_imagem_jpeg(FOTO) is None
    oferta = {"nome_produto": "Jogo", "preco_atual": 100, "loja": "Magalu"}
    assert bot.enviar_oportunidade_telegram("segredo", "@canal", oferta, imagem_url=FOTO)
    assert bot.baixar_imagem_jpeg(FOTO) == JPEG


def test_erro_no_telegram_nao_expoe_token(monkeypatch, caplog):
    bot._FOTOS_NO_TELEGRAM[FOTO] = "grande"

    def get(url, **kwargs):
        if "telegram" in url:
            raise bot.requests.ConnectionError(url)
        return _get(url, **kwargs)

    monkeypatch.setattr(bot.requests, "get", get)
    with caplog.at_level(logging.INFO):
        assert bot.baixar_imagem_jpeg(FOTO) is None
    assert "ConnectionError" in caplog.text and "segredo" not in caplog.text


def _item(sku, dias, queda, nome="Mouse Gamer"):
    return {"sku": sku, "nome_produto": nome, "categoria": "Games", "preco_atual": 100.0,
            "dias_observados": dias, "queda_real_percent": queda, "percentual_desconto": 60.0}


@pytest.mark.parametrize("formato", [list, pd.DataFrame])
def test_filtro_ignora_desconto_da_loja_e_limita_pauta_quente(formato):
    gta = "Grand Theft Auto VI PS5"
    itens = [_item("ok", 5, 5.0), _item("pouco_hist", 4, 40.0), _item("so_loja", 20, 4.9),
             _item("gta1", 0, 0.0, gta), _item("gta2", 0, 0.0, gta), _item("gta_queda", 9, 10.0, gta)]
    saida = bot.aplicar_filtro_queda_real(formato(itens))
    skus = list(saida["sku"]) if formato is pd.DataFrame else [i["sku"] for i in saida]
    assert skus == ["ok", "gta1", "gta_queda"]


@pytest.mark.parametrize("preco_anterior,publica", [(250, True), (200, False), (None, False)])
def test_rodada_so_publica_com_queda_comprovada(rodada, preco_anterior, publica):  # noqa: F811
    bot.os.environ["EXIGIR_QUEDA_REAL"] = "true"
    conn = storage_db.conectar_db()
    storage_db.inicializar_db(conn)
    for n in range(1, 6) if preco_anterior else ():
        dia = (date.today() - timedelta(days=n)).isoformat()
        storage_db.registrar_preco_dia(conn, "ML_1", "Mercado Livre", preco_anterior, data_coleta=dia)
    conn.commit()
    conn.close()
    bot.main([])
    assert bot.gemini_fx.called is publica
    assert bot.requests.post.called is publica
    if publica:
        with open("docs/ofertas.json", encoding="utf-8") as f:
            assert [o["id"] for o in json.load(f)["ofertas"]] == ["ML_1"]
