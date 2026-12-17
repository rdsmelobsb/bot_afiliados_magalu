"""Testes locais da entrega por canal e da trava compartilhada entre rodadas."""

import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import pandas as pd

import magalu_scrapper as bot
import storage_db


def oferta(sku, preco=100):
    return {
        "sku_selecionado": sku,
        "loja": "Magalu",
        "nome_produto": f"Mouse gamer {sku}",
        "preco_atual": preco,
        "url_afiliado": f"https://www.magazinevoce.com.br/magazinedealz/p/{sku}/",
    }


class HistoricoCanais(unittest.TestCase):
    def setUp(self):
        self.conn = storage_db.conectar_db(":memory:")
        self.addCleanup(self.conn.close)
        storage_db.inicializar_db(self.conn)

    def test_estoque_pequeno_so_libera_queda_de_cinco_por_cento_sobre_ultimo_envio(self):
        for sku in ("limite", "insuficiente", "sem-preco", "invalido", "novo-preco"):
            storage_db.registrar_postagem(
                self.conn, sku, "Magalu", None if sku == "sem-preco" else 100,
                postado_em=(datetime.now() - timedelta(hours=2)).isoformat(),
            )
        storage_db.registrar_postagem(self.conn, "novo-preco", "Magalu", 95, canal_resumo="facebook.feed")
        historico = bot.carregar_historico_postados(conn=self.conn)
        itens = [
            {"sku": "limite", "preco_atual": 95},
            {"sku": "insuficiente", "preco_atual": 95.01},
            {"sku": "sem-preco", "preco_atual": 10},
            {"sku": "invalido", "preco_atual": float("nan")},
            {"sku": "novo-preco", "preco_atual": 93},
            {"sku": "inedito", "preco_atual": 80},
        ]
        for catalogo in (itens, pd.DataFrame(itens, index=[1, 4, 7, 9, 20, 43])):
            with self.subTest(tipo=type(catalogo)):
                resultado = bot.aplicar_filtro_anti_repeticao_72h(catalogo, historico)
                if isinstance(resultado, pd.DataFrame):
                    resultado = resultado.to_dict("records")
                self.assertEqual([item["sku"] for item in resultado], ["limite", "inedito"])

    def test_limite_de_72h_e_compatibilidade_com_timestamp_legado(self):
        agora = datetime(2026, 12, 12, 12)
        for horas in (71, 72, 73):
            storage_db.registrar_postagem(
                self.conn, str(horas), "Magalu", postado_em=(agora - timedelta(hours=horas)).isoformat()
            )
        ativos = storage_db.carregar_skus_postados_recentes(self.conn, agora=agora)
        self.assertEqual(ativos, {"71": "2026-12-09T13:00:00"})
        self.assertEqual(bot.aplicar_filtro_anti_repeticao_72h([{"sku": "71"}], ativos), [])

    def test_falha_na_leitura_do_historico_nao_libera_o_catalogo(self):
        with patch.object(storage_db, "carregar_skus_postados_recentes", side_effect=RuntimeError("indisponível")):
            with self.assertRaises(RuntimeError):
                bot.carregar_historico_postados(conn=self.conn)

    def test_postagem_em_outras_redes_sem_telegram_persiste_por_formato(self):
        a, b, c = oferta("MAGALU_A"), oferta("MAGALU_B", 120), oferta("MAGALU_C")
        ops = {"oportunidades": [a, b, c]}

        def feed(*args, registrar, **kwargs):
            registrar(a, "facebook.feed")  # post criado, comentário pendente
            return 0

        def verticais(*args, registrar, **kwargs):
            registrar(a, "facebook.story")
            registrar(b, "instagram.carrossel")
            return 0, 1

        with patch.dict(os.environ, {}, clear=True), \
             patch.object(bot, "disparar_facebook_page", side_effect=feed), \
             patch.object(bot, "disparar_facebook_reels_stories", side_effect=verticais):
            contagens = bot.distribuir_ofertas(ops, pd.DataFrame(), self.conn)
        self.assertEqual(contagens, ([], 0, 0, 0))
        registros = self.conn.execute(
            "SELECT sku, canal_resumo, preco_postado FROM historico_postados ORDER BY rowid"
        ).fetchall()
        self.assertEqual([tuple(r) for r in registros], [
            ("MAGALU_A", "facebook.feed", 100),
            ("MAGALU_A", "facebook.story", 100),
            ("MAGALU_B", "instagram.carrossel", 120),
        ])
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(set(bot.carregar_historico_postados(conn=self.conn)), {"MAGALU_A", "MAGALU_B"})

    def test_telegram_grava_somente_sucesso_antes_do_proximo_envio(self):
        ops = {"oportunidades": [oferta("MAGALU_1"), oferta("MAGALU_2")]}
        enviados = []

        def enviar(token, canal, op, **kwargs):
            if enviados:
                self.assertEqual(list(bot.carregar_historico_postados(conn=self.conn)), enviados)
                return False
            enviados.append(op["sku_selecionado"])
            return True

        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "teste", "TELEGRAM_CHAT_ID": "teste"}, clear=True), \
             patch.object(bot, "enviar_oportunidade_telegram", side_effect=enviar) as publicar, \
             patch.object(bot, "disparar_facebook_page", return_value=0), \
             patch.object(bot, "disparar_facebook_reels_stories", return_value=(0, 0)), \
             patch.object(bot.time, "sleep"):
            contagens = bot.distribuir_ofertas(ops, pd.DataFrame(), self.conn)
        self.assertEqual(publicar.call_count, 2)
        self.assertEqual(contagens, (enviados, 0, 0, 0))
        rows = self.conn.execute("SELECT sku, canal_resumo FROM historico_postados").fetchall()
        self.assertEqual([tuple(r) for r in rows], [(enviados[0], "telegram")])
