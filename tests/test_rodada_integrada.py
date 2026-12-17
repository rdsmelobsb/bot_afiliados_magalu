"""Rodadas completas em disco temporário, com coleta, IA e rede simuladas."""
import json
import os
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

import dashboard_generator
import magalu_scrapper as bot
import storage_db


@pytest.fixture
def rodada(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "environ", {"FACEBOOK_PAGE_TOKEN": "teste", "FACEBOOK_PAGE_ID": "42"})
    monkeypatch.setattr(bot, "configurar_gemini", Mock())
    monkeypatch.setattr(bot.time, "sleep", Mock())
    monkeypatch.setattr(bot, "extrair_dados_magalu_live", Mock(return_value=(pd.DataFrame(), None)))
    monkeypatch.setattr(bot, "_executar_editorial_isolado", Mock())
    monkeypatch.setattr(bot, "enviar_email_oportunidades", Mock())
    monkeypatch.setattr(bot, "gemini_fx", Mock(return_value=json.dumps([
        {"sku_selecionado": "ML_1", "preco_atual": 99, "url_afiliado": "https://errado.test/",
         "copy_venda": {"titulo": "Por apenas R$ 99!"}}
    ])))
    for func in ("obter_membros_telegram", "obter_metricas_facebook_page",
                 "registrar_metricas_execucao", "gerar_dashboard_html"):
        monkeypatch.setattr(dashboard_generator, func, Mock())
    pagina = {"id": "42", "name": "Gamestore", "access_token": "pagina"}
    resposta = Mock(status_code=200)
    resposta.json.return_value = {"data": [pagina]}
    monkeypatch.setattr(bot.requests, "get", Mock(return_value=resposta))
    post = Mock(status_code=200)
    post.json.return_value = {"id": "post_1"}
    falha = Mock(status_code=403)
    falha.json.return_value = {"error": {"message": "negado"}}
    monkeypatch.setattr(bot.requests, "post", Mock(side_effect=[post, falha]))
    produto = {
        "sku": "ML_1", "nome_produto": "Mouse Gamer", "loja": "Mercado Livre",
        "url_afiliado": "https://www.mercadolivre.com.br/p/MLB1?matt_tool=61727000&matt_word=rafaelmelo825",
        "preco_atual": 199, "preco_antigo": 250, "percentual_desconto": 90,
        "imagem_url": "", "categoria": "Games",
    }
    stats = {"social": 1, "www_catalogo": 0, "lista": 0, "circuit_breaker_ativado": False}
    monkeypatch.setattr(bot, "coletar_catalogo_mercadolivre", Mock(return_value=([produto], stats)))
    Path("docs").mkdir()
    return produto


def test_duas_rodadas_sem_telegram_com_comentario_negado(rodada):
    bot.main([])
    chamadas = bot.requests.post.call_args_list
    assert len(chamadas) == 2
    assert chamadas[0].args[0].endswith("/42/feed")
    assert "199" in chamadas[0].kwargs["data"]["message"]
    assert "R$ 99" not in chamadas[0].kwargs["data"]["message"]
    assert chamadas[1].args[0].endswith("/post_1/comments")
    assert rodada["url_afiliado"] in chamadas[1].kwargs["data"]["message"]
    assert dashboard_generator.registrar_metricas_execucao.call_args.kwargs["postados_facebook"] == 0
    vitrine = Path("docs/ofertas.json").read_bytes()
    item, = json.loads(vitrine)["ofertas"]
    assert (item["preco_atual"], item["desconto_percent"]) == (199, 20.4)

    bot.main([])
    assert bot.requests.post.call_count == 2
    assert bot.gemini_fx.call_count == 1
    assert bot._executar_editorial_isolado.call_count == 2
    assert Path("docs/ofertas.json").read_bytes() == vitrine
    conn = storage_db.conectar_db()
    try:
        rows = conn.execute("SELECT sku, canal_resumo, preco_postado FROM historico_postados").fetchall()
        assert [tuple(row) for row in rows] == [("ML_1", "facebook.feed", 199)]
    finally:
        conn.close()


@pytest.mark.parametrize("campo,valor", [("preco_atual", float("inf")), ("url_afiliado", "")])
def test_sem_candidatos_validos_preserva_vitrine_e_evita_ia(rodada, campo, valor):
    rodada[campo] = valor
    Path("docs/ofertas.json").write_text("anterior")
    bot.main(["--run-editorial"])
    bot._executar_editorial_isolado.assert_called_once()
    assert bot._executar_editorial_isolado.call_args.kwargs["forcar_execucao"]
    bot.gemini_fx.assert_not_called()
    bot.enviar_email_oportunidades.assert_not_called()
    bot.requests.post.assert_not_called()
    assert Path("docs/ofertas.json").read_text() == "anterior"
    assert storage_db.contar_linhas_precos(storage_db.DEFAULT_DB_PATH) == 0


@pytest.mark.parametrize("argumentos", [["--editorial-only"], ["--run-editorial"]])
def test_sem_precos_na_inicializacao_do_actions_nao_publica_editorial(rodada, argumentos, monkeypatch):
    monkeypatch.setenv("DB_ORIGIN", "initialized")
    rodada["url_afiliado"] = ""
    with pytest.raises(RuntimeError, match="primeira coleta"):
        bot.main(argumentos)
    bot._executar_editorial_isolado.assert_not_called()
    bot.requests.post.assert_not_called()
