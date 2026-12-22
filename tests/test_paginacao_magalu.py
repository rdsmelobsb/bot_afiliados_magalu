"""Cobertura de páginas das vitrines Magalu, sem rede."""
import re

import pandas as pd
import pytest

import magalu_scrapper as bot


def coletar(total, max_paginas=10, urls=("https://loja/a/",), falhas=(), vazias=()):
    chamadas = []

    def extrator(url):
        chamadas.append(url)
        pagina = int(re.search(r"page=(\d+)", url).group(1))
        if url in falhas:
            return None, 1
        if pagina in vazias:
            return pd.DataFrame(), total
        return pd.DataFrame([{"sku": url}, {"sku": "REPETIDO"}]), total

    dfs, stats = bot.coletar_catalogo_magalu(urls, max_paginas, extrator, pausa_segundos=0)
    return dfs, stats, chamadas


def paginas(chamadas):
    return [int(u.split("page=")[1]) for u in chamadas]


@pytest.mark.parametrize("total,esperadas", [
    (1, [1]), (7, list(range(1, 8))), (10, list(range(1, 11))), (None, [1]),
])
def test_le_todas_as_paginas_ate_o_limite(total, esperadas):
    _, stats, chamadas = coletar(total)
    assert paginas(chamadas) == esperadas
    assert stats["paginas_lidas"] == len(esperadas)


def test_vitrine_grande_mantem_primeiras_e_alcanca_as_profundas():
    alcancadas = set()
    for _ in range(300):
        lidas = paginas(coletar(20)[2])
        assert lidas[:6] == [1, 2, 3, 4, 5, 6]
        assert len(set(lidas)) == 10 and max(lidas) <= 20
        alcancadas.update(lidas)
    assert alcancadas == set(range(1, 21))


def test_limite_de_uma_pagina():
    assert paginas(coletar(20, max_paginas=1)[2]) == [1]


def test_pagina_vazia_nao_encerra_e_skus_nao_repetem():
    dfs, stats, chamadas = coletar(4, vazias=(1, 3))
    assert paginas(chamadas) == [1, 2, 3, 4]
    skus = list(pd.concat(dfs)["sku"])
    assert skus.count("REPETIDO") == 1
    assert len(skus) == stats["itens_unicos"] == 3


def test_falha_isolada_preserva_coleta_e_segue_para_a_proxima_vitrine():
    urls = ("https://loja/a/", "https://loja/b/")
    dfs, stats, chamadas = coletar(3, urls=urls, falhas=("https://loja/a/?page=2",))
    assert chamadas[0] == "https://loja/a/?page=1"
    assert chamadas[2:] == [f"https://loja/b/?page={n}" for n in (1, 2, 3)]
    assert (stats["paginas_lidas"], stats["vitrines_com_falha"], stats["interrompida"]) == (4, 1, False)
    assert dfs


def test_duas_vitrines_seguidas_com_falha_encerram_a_coleta():
    urls = [f"https://loja/{x}/" for x in "abc"]
    _, stats, chamadas = coletar(3, urls=urls, falhas=[f"{u}?page=1" for u in urls])
    assert len(chamadas) == 2
    assert stats["interrompida"]


def test_padrao_cobre_as_cinco_vitrines_e_aceita_ambiente_invalido(monkeypatch):
    monkeypatch.setenv("MAGALU_MAX_PAGES", "abc")
    chamadas = []

    def extrator(url):
        chamadas.append(url)
        return pd.DataFrame(), 50

    bot.coletar_catalogo_magalu(extrator_fn=extrator, pausa_segundos=0)
    assert len(bot.POOL_MAGALU) == 5
    assert len(chamadas) == 5 * 17
