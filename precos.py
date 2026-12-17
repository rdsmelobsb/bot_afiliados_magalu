"""Comparações com o preço anterior informado pela loja, independentes do radar."""

import math


def desconto_loja(preco_atual, preco_antigo, min_pct=5.0, min_reais=15.0):
    """Retorna percentual, economia em reais e relevância para divulgação."""
    try:
        atual = round(float(preco_atual), 2)
        antigo = round(float(preco_antigo), 2)
    except (TypeError, ValueError, OverflowError):
        return 0.0, 0.0, False
    if not (0 < atual < antigo and math.isfinite(antigo)):
        return 0.0, 0.0, False
    economia = round(antigo - atual, 2)
    percentual = round(economia / antigo * 100, 2)
    relevante = percentual >= min_pct and (economia >= min_reais or percentual >= 10)
    return percentual, economia, relevante


def numero_br(valor):
    """Preserva os centavos ou casas decimais sem acrescentar ,00 a números inteiros."""
    return f"{valor:.2f}".removesuffix(".00").replace(".", ",")
