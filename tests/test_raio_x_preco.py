"""Raio-X do Preço: classificação, textos, escolha do dia e publicação."""
from datetime import date, timedelta
from unittest.mock import Mock

import pandas as pd
import pytest

import magalu_scrapper as bot
import raio_x_preco as raio
import storage_db

HOJE = "2026-12-29"


def _serie(precos, passo=1, hoje=HOJE):
    fim = date.fromisoformat(hoje)
    n = len(precos)
    return [((fim - timedelta(days=(n - i) * passo)).isoformat(), p) for i, p in enumerate(precos)]


def test_queda_real_cita_somente_o_que_foi_anotado():
    a = raio.analisar(186.69, 349.9, _serie([349.0] * 14), HOJE)
    assert a["tipo"] == "real" and raio.recomenda_compra(a)
    texto = raio.montar_texto("Ratchet", a)
    assert "Em 14 deles custava R$ 349,00." in texto
    assert "R$ 186,69: 46% abaixo" in texto and "menor preço que já anotei" in texto


@pytest.mark.parametrize("preco,compra", [(169.9, True), (319.9, False)])
def test_preco_que_oscila(preco, compra):
    serie = _serie([325.0] * 4 + [169.9] * 3 + [319.9] * 3 + [169.9] * 2 + [310.0] * 2)
    a = raio.analisar(preco, None, serie, HOJE)
    assert a["tipo"] == "oscila" and raio.recomenda_compra(a) is compra
    texto = raio.montar_texto("Stellar Blade", a)
    assert f"em {3 if compra else 2} momentos" in texto and "Em outros 9 dias, custava R$ 310,00" in texto
    assert ("eu esperaria" in texto) is not compra


def test_preco_de_sempre_nao_acusa_a_loja():
    a = raio.analisar(270.57, 541.16, _serie([270.57] * 27, passo=2), HOJE)
    assert a["tipo"] == "normal" and not raio.recomenda_compra(a)
    texto = raio.montar_texto("Fifine", a)
    assert "de R$ 541,16 por R$ 270,57, 50% off" in texto and "custava R$ 270,57 em todos" in texto
    assert not any(t in texto.lower() for t in ("falso", "mentira", "fraude", "engan"))


@pytest.mark.parametrize("preco,antigo,serie", [
    (186.69, 349.9, _serie([349.0] * 11)),                  # pouco histórico
    (1157.79, 1999.9, _serie([1157.79] * 20)),              # promoção longa ainda em curso (< 30 dias)
    (270.57, 541.16, _serie([541.0] + [270.57] * 26, 2)),   # o preço cheio foi visto
    (100.0, 999.0, _serie([999.0] * 20)),                   # queda improvável
    (100.0, None, _serie([100.0] * 40)),                    # nada a dizer
    (float("nan"), 200.0, _serie([200.0] * 20)),
])
def test_sem_base_nao_ha_post(preco, antigo, serie):
    assert raio.analisar(preco, antigo, serie, HOJE) is None


@pytest.fixture
def conn(tmp_path):
    c = storage_db.conectar_db(str(tmp_path / "t.db"))
    storage_db.inicializar_db(c)
    hoje = date.today().isoformat()
    for sku, precos, passo in (("MAGALU_real", [349.0] * 14, 1), ("MAGALU_normal", [270.57] * 20, 2)):
        for dia, p in _serie(precos, passo, hoje):
            storage_db.registrar_preco_dia(c, sku, "Magalu", p, data_coleta=dia)
    c.commit()
    yield c
    c.close()


def _produtos():
    base = {"loja": "Magalu", "categoria": "Games", "imagem_url": "https://img/1.jpg", "url_afiliado": "https://loja/p"}
    return [
        {**base, "sku": "MAGALU_real", "nome_produto": "Jogo <A> & B PS5", "preco_atual": 186.69, "preco_antigo": 349.9},
        {**base, "sku": "MAGALU_normal", "nome_produto": "Headset Gamer", "preco_atual": 270.57, "preco_antigo": 541.16},
    ]


def test_alterna_tipo_e_nao_questiona_oferta_do_proprio_canal(conn):
    assert raio.escolher(conn, _produtos())["tipo"] == "real"
    storage_db.definir_metadado(conn, raio.CHAVE_TIPO, "real")
    caso = raio.escolher(conn, _produtos())
    assert caso["tipo"] == "normal" and caso["oferta"]["url_afiliado"] == ""
    antes = (pd.Timestamp.now() - pd.Timedelta(days=10)).isoformat()
    storage_db.registrar_postagem(conn, "MAGALU_normal", "Magalu", 270.57, "telegram", antes)
    assert raio.escolher(conn, _produtos())["tipo"] == "real"


@pytest.fixture
def envio(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "@c")
    monkeypatch.setattr(bot, "baixar_imagem_jpeg", lambda url: None)
    monkeypatch.setattr(bot, "resolver_pagina", lambda: ("1", "p"))
    comentario = Mock(return_value=True)
    monkeypatch.setattr(bot, "publicar_comentario", comentario)
    post = Mock(return_value=Mock(status_code=200, json=lambda: {"id": "9"}))
    monkeypatch.setattr(bot.requests, "post", post)
    return post, comentario


def test_publica_uma_vez_por_dia_nos_dois_canais(conn, envio):
    post, comentario = envio
    df = pd.DataFrame(_produtos())
    assert bot._publicar_raio_x_isolado(conn, df) == "MAGALU_real"
    tg, fb = (c.kwargs["data"] for c in post.call_args_list)
    assert "Jogo &lt;A&gt; &amp; B PS5" in tg["caption"] and "https://loja/p" in tg["reply_markup"]
    assert "Jogo <A> & B PS5" in fb["message"] and "https://" not in fb["message"]
    assert "https://loja/p" in comentario.call_args.args[2]
    row = conn.execute("SELECT sku, canal_resumo FROM historico_postados").fetchone()
    assert tuple(row) == ("MAGALU_real", "raio_x:telegram,facebook.feed")
    assert bot._publicar_raio_x_isolado(conn, df) is None
    assert post.call_count == 2


def test_falha_total_libera_nova_tentativa_e_nao_interrompe(conn, envio):
    post, _ = envio
    post.side_effect = OSError("rede")
    assert bot._publicar_raio_x_isolado(conn, pd.DataFrame(_produtos())) is None
    assert not raio.ja_publicado_hoje(conn)
    assert conn.execute("SELECT COUNT(*) FROM historico_postados").fetchone()[0] == 0


def test_falha_no_facebook_nao_repete_no_telegram(conn, envio, monkeypatch):
    monkeypatch.setattr(bot, "disparar_facebook_page", Mock(side_effect=OSError("rede")))
    assert bot._publicar_raio_x_isolado(conn, pd.DataFrame(_produtos())) == "MAGALU_real"
    assert raio.ja_publicado_hoje(conn)


def test_instagram_publica_card_com_historico_e_sem_url(conn, envio, monkeypatch, tmp_path):
    import instagram_publisher as ig
    from PIL import Image
    import raio_x_card

    monkeypatch.setenv("IG_ENABLED", "true")
    monkeypatch.setenv("IG_USER_ID", "7")
    destino, original = tmp_path / "card.jpg", raio_x_card.gerar_card
    monkeypatch.setattr(raio_x_card, "gerar_card", lambda *a, **k: original(*a, arquivo_saida=str(destino), **k))
    monkeypatch.setattr(ig, "subir_foto_oculta_fb_para_cdn", lambda *a: "https://cdn/card.jpg")
    feed = Mock(return_value="123")
    monkeypatch.setattr(ig, "publicar_foto_feed_ig", feed)
    assert bot._publicar_raio_x_isolado(conn, pd.DataFrame(_produtos())) == "MAGALU_real"
    assert Image.open(destino).size == (1080, 1350)
    legenda = feed.call_args.args[3]
    assert "Em 14 deles custava R$ 349,00." in legenda and "canal do Telegram" in legenda
    assert "http" not in legenda and len(legenda) < 2200
    canal = conn.execute("SELECT canal_resumo FROM historico_postados").fetchone()[0]
    assert canal == "raio_x:telegram,facebook.feed,instagram.feed"


def test_falha_no_instagram_preserva_os_outros_canais(conn, envio, monkeypatch):
    monkeypatch.setattr(bot, "_publicar_raio_x_instagram", Mock(side_effect=OSError("rede")))
    assert bot._publicar_raio_x_isolado(conn, pd.DataFrame(_produtos())) == "MAGALU_real"
    assert raio.ja_publicado_hoje(conn)


@pytest.mark.parametrize("sku", ["MAGALU_real", "MAGALU_normal"])
def test_card_aceita_foto_e_nome_longo(conn, tmp_path, sku):
    from io import BytesIO
    from PIL import Image
    import raio_x_card

    foto = BytesIO()
    Image.new("RGB", (300, 200), "red").save(foto, "JPEG")
    caso = raio.escolher(conn, [p for p in _produtos() if p["sku"] == sku])
    saida = raio_x_card.gerar_card("Headset Gamer " * 8, caso["analise"], caso["serie"],
                                   img_bytes=foto.getvalue(), arquivo_saida=str(tmp_path / "c.jpg"))
    assert Image.open(saida).size == (1080, 1350)


def test_card_textos_cabem_e_tem_contraste():
    """Textos em uma linha cabem mesmo com preço alto; cores passam de 4,5:1."""
    import raio_x_card as card

    def luz(cor):
        canais = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in cor]
        return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]

    for fundo, destaque, suave, _ in card.CORES.values():
        for cor in (card.CLARO, destaque, suave):
            assert (luz(cor) + 0.05) / (luz(fundo) + 0.05) >= 4.5

    casos = [
        raio.analisar(7899.9, None, _serie([12999.9] * 13), HOJE),
        raio.analisar(7499.0, None, _serie([4999.0] * 6 + [7999.0] * 3 + [4999.0] * 4 + [8499.0] * 3), HOJE),
        raio.analisar(4999.0, 11999.0, _serie([4999.0] * 33), HOJE),
    ]
    assert [c["tipo"] for c in casos] == ["real", "oscila", "normal"]
    util = card.W - card.PAD * 2
    for caso in casos:
        numero, manchete, resumo = card._mensagens(caso)
        for texto, tamanho, peso in ((numero, 220, 900), (manchete, 60, 800), (resumo, 42, 600)):
            fonte = card._caber(texto, tamanho, util, peso)
            assert fonte.getlength(texto) / card.K <= util
            assert fonte.size / card.K >= card.MIN_TEXTO
