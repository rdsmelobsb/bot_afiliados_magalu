"""Executa os blocos Bash do Actions com SQLite real e Releases em disco."""
import gzip
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess

import pytest

import storage_db

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/alpha-profit-bot.yml").read_text()
ASSET = "alpha_profit.db.gz"
ANTERIOR = "alpha_profit.previous.db.gz"

GH = """#!/bin/bash
set -eu
case "$*" in
    *"repos/dono/dados/releases"*|*"--repo dono/dados"*) ;;
    *) exit 80 ;;
esac
case "$1 $2" in
    "api "*)
        [[ "$*" == *--paginate* ]] || exit 81
        if [[ "$FALHA" == acesso ]]; then echo 'HTTP 404' >&2; exit 1; fi
        if [[ "$FALHA" == truncada ]]; then echo '[]'; exit 1; fi
        echo '[{"tag_name":"antiga"}]'
        for release in remoto/*; do
            if [[ -d "$release" ]]; then
                printf '[{"tag_name":"%s"}]\\n' "$(basename "$release")"
            fi
        done ;;
    "release download")
        tag=$3
        shift 3
        while (( $# )); do
            case "$1" in
                --output) destino=$2 ;;
                --pattern) asset=$2 ;;
            esac
            shift
        done
        cp "remoto/$tag/$asset" "${destino:-$asset}"
        [[ "$FALHA" != download ]] ;;
    "release create")
        mkdir "remoto/$3"
        if [[ "$4" == *.gz ]]; then cp "$4" "remoto/$3/"; fi ;;
    "release upload")
        destino="remoto/$3/$(basename "$4")"
        if [[ "$*" == *--clobber* ]]; then rm -f "$destino"; fi
        [[ "$FALHA" != "$(basename "$4")" ]]
        cp "$4" "$destino" ;;
    *) exit 82 ;;
esac
"""


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for pasta in ("remoto", "runner"):
        Path(pasta).mkdir()
    shutil.copy(ROOT / "storage_db.py", ".")
    shutil.copytree(ROOT / "scripts", "scripts")
    Path("gh").write_text(GH)
    Path("gh").chmod(0o755)
    Path("env").touch()
    return dict(PATH=f"{tmp_path}:{os.environ['PATH']}", GH_TOKEN="simulado",
                DATA_REPO="dono/dados", INITIALIZE_DATABASE="false", FALHA="",
                RUNNER_TEMP=str(tmp_path / "runner"), GITHUB_ENV=str(tmp_path / "env"))


def executar(etapa, ambiente, **opcoes):
    bloco = WORKFLOW.split(f"id: {etapa}\n", 1)[1].split("\n      - name:", 1)[0]
    comando = bloco.split("run: ", 1)[1].strip()
    resultado = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", comando],
        env={**ambiente, **opcoes}, capture_output=True, text=True,
    )
    ambiente.update(linha.split("=", 1) for linha in Path("env").read_text().splitlines())
    return resultado


def criar_banco(com_preco=True):
    with sqlite3.connect("origem.db") as conn:
        storage_db.inicializar_db(conn)
        if com_preco:
            storage_db.registrar_preco_dia(conn, "A", "loja", 17)
    return gzip.compress(Path("origem.db").read_bytes())


@pytest.mark.parametrize("falha", ["acesso", "truncada", "download", "sem_asset",
                                    "gzip", "zero_bytes", "sem_tabelas", "sem_precos"])
def test_falha_nao_inicializa_nem_autoriza_upload(ambiente, falha):
    remoto = Path("remoto/db-latest")
    remoto.mkdir()
    if falha == "sem_tabelas":
        with sqlite3.connect("vazio.db") as conn:
            conn.execute("VACUUM")
        (remoto / ASSET).write_bytes(gzip.compress(Path("vazio.db").read_bytes()))
    elif falha == "gzip":
        (remoto / ASSET).write_bytes(b"gzip invalido")
    elif falha == "zero_bytes":
        (remoto / ASSET).write_bytes(gzip.compress(b""))
    elif falha != "sem_asset":
        (remoto / ASSET).write_bytes(criar_banco(com_preco=falha != "sem_precos"))
    resultado = executar("banco", ambiente, INITIALIZE_DATABASE="true", FALHA=falha)
    assert resultado.returncode != 0
    assert not Path("alpha_profit.db").exists()
    assert "DB_ORIGIN" not in ambiente
    assert "DB_BASELINE" not in ambiente


@pytest.mark.parametrize("opcoes", [{}, {"DATA_REPO": "", "INITIALIZE_DATABASE": "true"},
                                    {"GH_TOKEN": "", "INITIALIZE_DATABASE": "true"}])
def test_ausencia_sem_autorizacao_ou_configuracao(ambiente, opcoes):
    assert executar("banco", ambiente, **opcoes).returncode != 0
    assert not Path("alpha_profit.db").exists()
    assert "DB_ORIGIN" not in ambiente


def test_primeira_coleta_autorizada(ambiente):
    resultado = executar("banco", ambiente, INITIALIZE_DATABASE="true")
    assert resultado.returncode == 0, resultado.stderr
    assert ambiente.get("DB_ORIGIN") == "initialized"
    assert ambiente["DB_BASELINE"] == "0"
    assert executar("salvar_banco", ambiente).returncode != 0
    assert not Path("remoto/db-latest").exists()
    with sqlite3.connect("alpha_profit.db") as conn:
        storage_db.registrar_preco_dia(conn, "B", "loja", 45)
    resultado = executar("salvar_banco", ambiente)
    assert resultado.returncode == 0, resultado.stderr
    assert gzip.decompress(Path("remoto/db-latest", ASSET).read_bytes()) == Path("alpha_profit.db").read_bytes()


@pytest.fixture
def restaurado(ambiente):
    remoto = Path("remoto/db-latest")
    remoto.mkdir()
    original = criar_banco()
    (remoto / ASSET).write_bytes(original)
    resultado = executar("banco", ambiente)
    assert resultado.returncode == 0, resultado.stderr
    assert ambiente.get("DB_ORIGIN") == "restored"
    assert ambiente["DB_BASELINE"] == "1"
    with sqlite3.connect("alpha_profit.db") as conn:
        assert conn.execute("SELECT preco_ultimo FROM historico_precos").fetchone() == (17,)
        storage_db.registrar_preco_dia(conn, "B", "loja", 45)
    return remoto, original


@pytest.mark.parametrize("falha", ["", ANTERIOR, ASSET])
def test_publicacao_preserva_original_mesmo_se_clobber_falhar(ambiente, restaurado, falha):
    remoto, original = restaurado
    resultado = executar("salvar_banco", ambiente, FALHA=falha)
    assert (resultado.returncode != 0) == bool(falha), resultado.stderr
    assert ambiente["DB_SNAPSHOT"] == "true"
    assert gzip.decompress(Path("runner", ASSET).read_bytes()) == Path("alpha_profit.db").read_bytes()
    backup = remoto / (ASSET if falha == ANTERIOR else ANTERIOR)
    assert backup.exists() and backup.read_bytes() == original
    if not falha:
        assert gzip.decompress((remoto / ASSET).read_bytes()) == Path("alpha_profit.db").read_bytes()


@pytest.mark.parametrize("falha", ["origem", "baseline", "zero", "perda", "ausente", "backup_corrompido"])
def test_upload_protegido(ambiente, restaurado, falha):
    remoto, original = restaurado
    if falha == "perda":
        with sqlite3.connect("alpha_profit.db") as conn:
            conn.execute("DELETE FROM historico_precos")
    elif falha == "zero":
        ambiente["DB_BASELINE"] = "0"
    elif falha == "backup_corrompido":
        Path("runner", ANTERIOR).write_bytes(b"corrompido")
    elif falha == "ausente":
        Path("alpha_profit.db").unlink()
    else:
        ambiente.pop("DB_ORIGIN" if falha == "origem" else "DB_BASELINE")
    assert executar("salvar_banco", ambiente).returncode != 0
    if falha != "backup_corrompido":
        assert "DB_SNAPSHOT" not in ambiente
    assert (remoto / ASSET).read_bytes() == original


def test_backup_semanal_nao_substitui_snapshot_existente(ambiente, restaurado):
    Path("date").write_text("""#!/bin/bash
case "$1" in
    +%u) echo 7 ;;
    +backup-%G-W%V) echo backup-2026-W51 ;;
    *) exit 1 ;;
esac
""")
    Path("date").chmod(0o755)
    assert executar("salvar_banco", ambiente).returncode == 0
    snapshot = Path("remoto/backup-2026-W51", ASSET)
    original = snapshot.read_bytes()
    assert original == Path("runner", ASSET).read_bytes()
    with sqlite3.connect("alpha_profit.db") as conn:
        storage_db.registrar_preco_dia(conn, "C", "loja", 50)
    assert executar("salvar_banco", ambiente).returncode == 0
    assert snapshot.read_bytes() == original


@pytest.mark.parametrize("arquivo,conteudo", [
    ("historico_precos.json", "{"),
    ("historico_postados.json", "[]"),
    ("historico_postados.json", '{"MAGALU_A":"invalido"}'),
])
def test_primeira_migracao_interrompe_em_historico_ilegivel(ambiente, arquivo, conteudo):
    Path(arquivo).write_text(conteudo)
    assert executar("banco", ambiente, INITIALIZE_DATABASE="true").returncode != 0
    assert "DB_ORIGIN" not in ambiente
    assert not Path("alpha_profit.db").exists()


@pytest.mark.parametrize("momento", ["restaurar", "publicar"])
def test_esquema_sem_coluna_de_postagem_bloqueia_rodada(ambiente, momento):
    remoto = Path("remoto/db-latest")
    remoto.mkdir()
    (remoto / ASSET).write_bytes(criar_banco())
    if momento == "publicar":
        assert executar("banco", ambiente).returncode == 0
    banco = "origem.db" if momento == "restaurar" else "alpha_profit.db"
    with sqlite3.connect(banco) as conn:
        conn.execute("ALTER TABLE historico_postados DROP COLUMN canal_resumo")
    if momento == "restaurar":
        (remoto / ASSET).write_bytes(gzip.compress(Path(banco).read_bytes()))
    original = (remoto / ASSET).read_bytes()
    resultado = executar("banco" if momento == "restaurar" else "salvar_banco", ambiente)
    assert resultado.returncode != 0
    assert (remoto / ASSET).read_bytes() == original
