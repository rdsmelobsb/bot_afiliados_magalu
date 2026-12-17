"""Confirmação do destino e dos comentários da Página no Graph API."""

import logging
import os
import time

import requests


GRAPH = "https://graph.facebook.com/v21.0"


def resolver_pagina():
    """Aceita token direto ou de usuário com uma única página elegível."""
    token = os.getenv("FACEBOOK_PAGE_TOKEN", "").strip()
    alvo = os.getenv("FACEBOOK_PAGE_ID", "").strip()
    if not token:
        return None, None

    try:
        contas = requests.get(
            f"{GRAPH}/me/accounts",
            params={"fields": "id,access_token", "access_token": token},
            timeout=12,
        )
        if contas.status_code == 200:
            dados = contas.json()
            paginas = dados["data"]
            if paginas or dados.get("paging", {}).get("next"):
                if alvo:
                    paginas = [p for p in paginas if str(p.get("id")) == alvo]
                elif dados.get("paging", {}).get("next"):
                    paginas = []  # Uma página de resultados não prova unicidade.
                if len(paginas) == 1:
                    pagina = paginas[0]
                    if pagina.get("id") and pagina.get("access_token"):
                        return str(pagina["id"]), pagina["access_token"]
                logging.error("Página do Facebook ausente, ambígua ou sem token. Confira FACEBOOK_PAGE_ID.")
                return None, None

        # Tokens de página podem não oferecer /me/accounts. Solicitar um
        # campo exclusivo de Página impede tratar /me de um usuário como destino.
        me = requests.get(
            f"{GRAPH}/me",
            params={"fields": "id,category", "access_token": token},
            timeout=12,
        )
        if me.status_code == 200:
            pagina = me.json()
            confirmada = str(pagina.get("id")) == alvo if alvo else bool(pagina.get("category"))
            if pagina.get("id") and confirmada:
                return str(pagina["id"]), token
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        # As exceções HTTP podem conter a URL com access_token.
        pass
    logging.error("Não foi possível confirmar a Página do Facebook. Confira FACEBOOK_PAGE_ID e o token.")
    return None, None


def publicar_comentario(post_id, page_token, mensagem, *, espera=2, http_post=None):
    """Confirma o ID. Nunca repete um envio com resultado desconhecido."""
    enviar = http_post or requests.post
    if mensagem and post_id:
        if espera:
            time.sleep(espera)
        for tentativa in range(3):
            try:
                resposta = enviar(
                    f"{GRAPH}/{post_id}/comments",
                    data={"message": mensagem, "access_token": page_token},
                    timeout=15,
                )
            except Exception:  # O transporte pode ter enviado antes de falhar.
                break
            try:
                dados = resposta.json()
            except ValueError:
                dados = {}
            if not isinstance(dados, dict):
                dados = {}
            status = resposta.status_code
            comentario_id = dados.get("id")
            if status == 200 and isinstance(comentario_id, str) and comentario_id.strip():
                logging.info("Facebook: comentário com link confirmado no post %s.", post_id)
                return True
            erro = dados.get("error")
            transitorio = status == 429 or 500 <= status < 600
            if isinstance(erro, dict) and "is_transient" in erro:
                transitorio = erro["is_transient"] is True
            if tentativa == 2 or not transitorio:
                break
            time.sleep(2 ** tentativa)

    logging.warning("Facebook: comentário com link pendente (post_id=%s).", post_id)
    return False
