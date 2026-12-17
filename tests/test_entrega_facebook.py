import json
import time

import pytest
import requests

import instagram_publisher as ig
import magalu_scrapper as bot
import media_generator as media
import rss_editorial as rss
import storage_db


def resposta(dados, status=200):
    resp = requests.Response()
    resp.status_code = status
    resp._content = json.dumps(dados).encode()
    return resp


PAGINA = {"id": "42", "name": "Loja", "access_token": "segredo"}
OUTRA = {"id": "7", "name": "Outra", "access_token": "outro"}
TRANSITORIA = resposta({"error": {"is_transient": True}}, 400)
NEGADA = resposta({"error": {"message": "segredo"}}, 403)


@pytest.fixture
def ofertas():
    return {"oportunidades": [
        {"sku_selecionado": sku, "nome_produto": "Mouse", "preco_atual": 50,
         "url_afiliado": f"https://exemplo.com/{sku}", "imagem_url": "https://exemplo.com/foto"}
        for sku in ("A", "B", "C")
    ]}


@pytest.fixture
def graph(monkeypatch):
    monkeypatch.setenv("FACEBOOK_PAGE_TOKEN", "entrada")
    monkeypatch.setenv("FACEBOOK_MAX_POSTS", "1")
    monkeypatch.delenv("FACEBOOK_PAGE_ID", raising=False)
    monkeypatch.setattr(time, "sleep", lambda _: None)
    monkeypatch.setattr(bot, "baixar_imagem_jpeg", lambda url: None)
    monkeypatch.setattr(ig, "ig_habilitado", lambda: False)
    monkeypatch.setattr(requests, "get", lambda *a, **kw: resposta({"data": [PAGINA]}))
    chamadas = []

    def simular(*respostas):
        sequencia = iter(respostas)

        def enviar(url, data, **kwargs):
            chamadas.append((url.split("/v21.0/")[-1], data))
            ret = next(sequencia)
            if isinstance(ret, Exception):
                raise ret
            return ret

        monkeypatch.setattr(requests, "post", enviar)
        return chamadas

    return simular


@pytest.mark.parametrize("id_config,contas", [
    ("42", {"data": [OUTRA]}),
    ("", {"data": [OUTRA, PAGINA]}),
    ("", {"data": [PAGINA], "paging": {"next": "mais"}}),
    ("42", {"data": [{"id": "42"}]}),
])
def test_destino_incerto_bloqueia_todos_os_publicadores(monkeypatch, graph, ofertas, id_config, contas):
    monkeypatch.setenv("FACEBOOK_PAGE_ID", id_config)
    monkeypatch.setattr(requests, "get", lambda *a, **kw: resposta(contas))
    chamadas = graph()
    baixadas = []
    monkeypatch.setattr(bot, "baixar_imagem_jpeg", baixadas.append)
    assert bot.disparar_facebook_page(ofertas) == 0
    assert bot.disparar_facebook_reels_stories(ofertas) == (0, 0)
    assert not rss.publicar_editorial_facebook("Notícia")
    assert not chamadas and not baixadas


@pytest.mark.parametrize("config,esperado", [("42", ("42", "entrada")), ("", ("42", "entrada")), ("7", (None, None))])
def test_token_direto_confere_id_em_me(monkeypatch, graph, config, esperado):
    monkeypatch.setenv("FACEBOOK_PAGE_ID", config)

    def consultar(url, **kw):
        return NEGADA if url.endswith("/accounts") else resposta({"id": "42", "category": "Loja"})

    monkeypatch.setattr(requests, "get", consultar)
    assert rss._resolver_facebook_page_auth() == esperado


def test_feed_usa_token_da_pagina_configurada_e_repete_so_comentario(monkeypatch, graph, ofertas):
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "42")
    monkeypatch.setattr(requests, "get", lambda *a, **kw: resposta({"data": [OUTRA, PAGINA]}))
    chamadas = graph(resposta({"id": "p1"}), TRANSITORIA, resposta({"id": "c1"}))
    assert bot.disparar_facebook_page(ofertas) == 1
    assert [url for url, _ in chamadas] == ["42/feed", "p1/comments", "p1/comments"]
    assert all(d["access_token"] == "segredo" for _, d in chamadas)
    assert chamadas[1][1] == chamadas[2][1]
    assert "https://exemplo.com/A" in chamadas[1][1]["message"]


@pytest.mark.parametrize("falha,tentativas", [
    (NEGADA, 1), (resposta({}), 1), (requests.Timeout("segredo"), 1),
    (resposta({}, 503), 3), (resposta({}, 429), 3),
    (resposta({"error": {"is_transient": False}}, 500), 1),
    (resposta({"id": "  "}), 1), (RuntimeError("segredo"), 1),
])
def test_feed_pendente_nao_conta_nem_recria_post(graph, ofertas, caplog, falha, tentativas):
    chamadas = graph(resposta({"id": "p1"}), falha, falha, falha)
    assert bot.disparar_facebook_page(ofertas) == 0
    assert [url for url, _ in chamadas] == ["42/feed"] + ["p1/comments"] * tentativas
    assert "p1" in caplog.text and "pendente" in caplog.text
    assert "segredo" not in caplog.text


@pytest.mark.parametrize("foto", [False, True])
def test_post_sem_id_nao_conta_nem_gera_segunda_publicacao(monkeypatch, graph, ofertas, foto):
    if foto:
        monkeypatch.setattr(bot, "baixar_imagem_jpeg", lambda url: b"jpeg")
    chamadas = graph(resposta({}), resposta({"id": "outro"}))
    assert bot.disparar_facebook_page(ofertas) == 0
    assert len(chamadas) == 1


def test_feed_registra_post_com_foto_antes_de_comentar(monkeypatch, graph, ofertas):
    monkeypatch.setattr(bot, "baixar_imagem_jpeg", lambda url: b"jpeg")
    chamadas = graph(resposta({"id": "foto", "post_id": "post"}), NEGADA)
    eventos = []

    def registrar(op, canal):
        eventos.append((op["sku_selecionado"], canal, len(chamadas)))

    assert bot.disparar_facebook_page(ofertas, registrar=registrar) == 0
    assert eventos == [("A", "facebook.feed", 1)]
    assert [url for url, _ in chamadas] == ["42/photos", "post/comments"]


@pytest.fixture
def midia(monkeypatch, tmp_path):
    arquivo = tmp_path / "midia"
    arquivo.write_bytes(b"midia")
    monkeypatch.setattr(bot, "baixar_imagem_jpeg", lambda url: b"jpeg")
    monkeypatch.setattr(media, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(media, "gerar_locucao_ptbr", lambda *a, **kw: None)
    monkeypatch.setattr(media, "gerar_video_reel_hyperframes", lambda *a, **kw: arquivo)
    monkeypatch.setattr(media, "gerar_card_vertical_9x16", lambda *a, **kw: arquivo)
    monkeypatch.setattr(media, "gerar_carrossel_radar_dia", lambda *a, **kw: [arquivo] * 3)
    monkeypatch.setenv("FB_TOP3_NOITE_ENABLED", "false")
    monkeypatch.setenv("IG_CAROUSEL_ENABLED", "false")
    return arquivo


REEL = [resposta({"video_id": "v1"}), resposta({"success": True}), resposta({"success": True})]


@pytest.mark.parametrize("comentario,total", [(NEGADA, 0), (resposta({"id": "c1"}), 1)])
def test_reel_separa_entrega_de_post_e_espelhos(monkeypatch, graph, midia, ofertas, comentario, total):
    monkeypatch.setattr(ig, "ig_habilitado", lambda: True)
    monkeypatch.setattr(ig, "espelhar_reel_fb_no_ig", lambda *a, **kw: "ig1")
    monkeypatch.setattr(ig, "espelhar_story_fb_no_ig", lambda *a, **kw: None)
    chamadas = graph(*REEL, comentario, resposta({"id": "f1"}), resposta({"success": True, "post_id": "s1"}))
    eventos = []
    resultado = bot.disparar_facebook_reels_stories(
        ofertas, max_stories=1, registrar=lambda op, canal: eventos.append((op["sku_selecionado"], canal)))
    assert resultado == (total, 1)
    assert eventos == [("A", "facebook.reel"), ("A", "instagram.reel"), ("A", "facebook.story")]
    assert chamadas[3][0] == "v1/comments"


def test_reel_sem_confirmacao_nao_conta(graph, midia, ofertas):
    chamadas = graph(*REEL[:2], resposta({"success": False}))
    assert bot.disparar_facebook_reels_stories(ofertas, max_stories=0) == (0, 0)
    assert len(chamadas) == 3


def test_top3_pendente_preserva_trava_e_registra_cada_sku(monkeypatch, graph, midia, ofertas, caplog):
    for chave in ("FB_TOP3_NOITE", "IG_CAROUSEL"):
        monkeypatch.setenv(chave + "_ENABLED", "true")
        monkeypatch.setenv(chave + "_FORCE", "true")
    conectar = storage_db.conectar_db
    monkeypatch.setattr(storage_db, "conectar_db", lambda: conectar(midia.parent / "teste.db"))
    monkeypatch.setattr(ig, "ig_habilitado", lambda: True)
    monkeypatch.setattr(ig, "publicar_carrossel_local_no_ig", lambda *a, **kw: "car1")
    chamadas = graph(*(resposta({"id": str(i)}) for i in range(3)), resposta({"id": "album"}), TRANSITORIA, NEGADA)
    eventos = []
    bot.disparar_facebook_reels_stories(
        ofertas, max_reels=0, max_stories=0,
        registrar=lambda op, canal: eventos.append((op["sku_selecionado"], canal)))
    assert eventos == [(sku, canal) for canal in ("facebook.top3", "instagram.carrossel") for sku in "ABC"]
    assert [url for url, _ in chamadas[3:]] == ["42/feed", "album/comments", "album/comments"]
    assert "album" in caplog.text and "pendente" in caplog.text and "segredo" not in caplog.text
    conn = storage_db.conectar_db()
    try:
        assert storage_db.obter_metadado(conn, "fb_top3_noite_ultimo_dia")[0]
    finally:
        conn.close()


@pytest.mark.parametrize("reel", [False, True])
def test_editorial_tenta_link_opcional_sem_invalidar_pauta(graph, midia, reel, caplog):
    inicio = REEL if reel else [resposta({"id": "p1"})]
    chamadas = graph(*inicio, TRANSITORIA, NEGADA)
    url = "https://exemplo.com/noticia"
    if reel:
        assert rss.publicar_reel_editorial_facebook(midia, "Notícia", url)
    else:
        assert rss.publicar_editorial_facebook("Notícia", url_oferta_comentario=url)
    assert len(chamadas) == len(inicio) + 2
    assert all(u.endswith("/comments") and url in d["message"] for u, d in chamadas[-2:])
    assert "pendente" in caplog.text and "segredo" not in caplog.text


def test_story_registra_espelho_so_com_post_confirmado(monkeypatch, graph, midia, ofertas):
    monkeypatch.setattr(ig, "ig_habilitado", lambda: True)
    monkeypatch.setattr(ig, "espelhar_story_fb_no_ig", lambda *a: "ig1")
    graph(resposta({"id": "f1"}), resposta({"success": True, "post_id": "s1"}),
          resposta({"id": "f2"}), resposta({"success": False}))
    eventos = []
    assert bot.disparar_facebook_reels_stories(
        ofertas, max_reels=0, registrar=lambda op, canal: eventos.append((op["sku_selecionado"], canal))
    ) == (0, 1)
    assert eventos == [("A", "facebook.story"), ("A", "instagram.story")]


@pytest.mark.parametrize("foto", [True, False])
def test_editorial_sem_id_nao_publica_novamente(graph, midia, foto):
    chamadas = graph(resposta({}), resposta({"id": "outro"}))
    assert not rss.publicar_editorial_facebook("Notícia", card_path=midia if foto else None)
    assert len(chamadas) == 1


def test_sem_video_id_nao_faz_upload(graph, midia, ofertas):
    chamadas = graph(resposta({}))
    assert bot.disparar_facebook_reels_stories(ofertas, max_stories=0) == (0, 0)
    assert len(chamadas) == 1


def test_me_sem_evidencia_de_pagina_nao_aceita_perfil(monkeypatch, graph):
    def consultar(url, **kw):
        return resposta({"data": []}) if url.endswith("/accounts") else resposta({"id": "usuario"})

    monkeypatch.setattr(requests, "get", consultar)
    assert rss._resolver_facebook_page_auth() == (None, None)


def test_top3_upload_incompleto_nao_publica_album_nem_registra_skus(graph, midia, ofertas, caplog):
    chamadas = graph(resposta({"id": "f1"}), NEGADA, resposta({"id": "f3"}), resposta({"id": "album"}), NEGADA)
    eventos = []
    resultado = bot.publicar_top3_noite_facebook(
        "42", "segredo", [midia] * 3, ofertas["oportunidades"],
        registrar=lambda op, canal: eventos.append(canal))
    assert resultado is None and not eventos
    assert all(u.endswith("/photos") for u, _ in chamadas)
    assert "segredo" not in caplog.text


def test_timeout_top3_nao_perde_id_do_album(graph, midia, ofertas, caplog):
    graph(resposta({"id": "f1"}), resposta({"id": "f2"}), resposta({"id": "album"}), TimeoutError("segredo"))
    assert bot.publicar_top3_noite_facebook("42", "segredo", [midia] * 2, ofertas["oportunidades"]) == "album"
    assert "pendente" in caplog.text and "segredo" not in caplog.text
