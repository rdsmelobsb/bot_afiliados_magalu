import os
from pathlib import Path
import subprocess
import sys

import pytest

import storage_db


@pytest.mark.parametrize("estado", ["ausente", "vazio", "incompleto", "valido"])
def test_inicializacao_producao_so_aceita_historico_restaurado(tmp_path, estado):
    banco = tmp_path / "alpha_profit.db"
    if estado != "ausente":
        conn = storage_db.conectar_db(banco)
        storage_db.inicializar_db(conn)
        if estado != "vazio":
            storage_db.registrar_preco_dia(conn, "ML_1", "Mercado Livre", 199)
        if estado == "incompleto":
            conn.execute("ALTER TABLE historico_postados DROP COLUMN canal_resumo")
        conn.commit()
        conn.close()
    resultado = subprocess.run(
        [sys.executable, str(Path(storage_db.__file__).resolve()), "--init", "--migrate"],
        cwd=tmp_path, env={**os.environ, "GITHUB_ACTIONS": "true"}, capture_output=True,
    )
    assert (resultado.returncode == 0) == (estado == "valido")
    if estado == "ausente":
        assert not banco.exists()
