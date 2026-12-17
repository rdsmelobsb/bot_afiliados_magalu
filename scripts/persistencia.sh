#!/usr/bin/env bash
set -euo pipefail

: "${DATA_REPO:?Configure DATA_REPO_OWNER_NAME}" "${GH_TOKEN:?Configure DATA_REPO_TOKEN}"
db=alpha_profit.db
anterior="$RUNNER_TEMP/alpha_profit.previous.db.gz"

# Uma consulta direta por tag pode devolver 404 por falta de acesso.
# Só uma listagem autenticada completa permite concluir que a tag não existe.
estado_release() {
    gh api --paginate "repos/$DATA_REPO/releases?per_page=100" |
        jq -ser --arg tag "$1" '
            if length == 0 or any(.[]; type != "array")
                or any(.[][]; (.tag_name | type) != "string") then error("Listagem inválida")
            elif any(.[][]; .tag_name == $tag) then "presente"
            else "ausente" end'
}

restaurar() {
    local origem estado baseline
    local temporario="$RUNNER_TEMP/$db"
    estado=$(estado_release db-latest)
    if [[ "$estado" == presente ]]; then
        gh release download db-latest --repo "$DATA_REPO" --pattern "$db.gz" --output "$anterior"
        gzip -dc "$anterior" > "$temporario"
        # Antes de criar tabelas ou migrar dados, exigir histórico de preços.
        python storage_db.py --db "$temporario" --validate --baseline-count 1
        sha256sum "$anterior" > "$anterior.sha256"
        origem=restored
    elif [[ "${INITIALIZE_DATABASE:-false}" == true ]]; then
        [[ ! -e "$temporario" && ! -e "$db" ]]
        python storage_db.py --db "$temporario" --init --migrate
        origem=initialized
    else
        echo "db-latest ausente. Use initialize_database somente na primeira instalação." >&2
        exit 1
    fi
    baseline=$(python storage_db.py --db "$temporario" --validate |
        jq -er '.linhas_atuais | numbers')
    mv "$temporario" "$db"
    printf 'DB_ORIGIN=%s\nDB_BASELINE=%s\n' "$origem" "$baseline" >> "$GITHUB_ENV"
}

publicar() {
    local tag estado
    local arquivo="$RUNNER_TEMP/$db.gz"
    [[ "$DB_ORIGIN" == restored || "$DB_ORIGIN" == initialized ]]
    [[ "$DB_BASELINE" =~ ^(0|[1-9][0-9]*)$ && -s "$db" ]]
    [[ "$DB_ORIGIN" == initialized || "$DB_BASELINE" != 0 ]]
    python storage_db.py --cleanup --dias 180
    # Mesmo uma primeira coleta com baseline zero precisa ter gerado preços.
    python storage_db.py --validate --baseline-count "$((DB_BASELINE > 0 ? DB_BASELINE : 1))"
    gzip -c -9 "$db" > "$arquivo.tmp"
    mv "$arquivo.tmp" "$arquivo"
    echo "DB_SNAPSHOT=true" >> "$GITHUB_ENV"

    if [[ "$DB_ORIGIN" == restored ]]; then
        sha256sum --check "$anterior.sha256"
        # O --clobber pode remover o asset antes de o upload falhar.
        gh release upload db-latest "$anterior" --repo "$DATA_REPO" --clobber
        gh release upload db-latest "$arquivo" --repo "$DATA_REPO" --clobber
    else
        gh release create db-latest "$arquivo" --repo "$DATA_REPO" \
            --title "Alpha-Profit SQLite (Latest)" --notes "Estado mais recente do banco SQLite."
    fi

    if [[ "$(TZ=America/Sao_Paulo date +%u)" == 7 ]]; then
        tag=$(TZ=America/Sao_Paulo date +backup-%G-W%V)
        estado=$(estado_release "$tag")
        if [[ "$estado" == ausente ]]; then
            gh release create "$tag" "$arquivo" --repo "$DATA_REPO" \
                --title "Backup Semanal $tag" --notes "Snapshot semanal automático do banco SQLite."
        fi
    fi
}

case "$1" in
    restaurar) restaurar ;;
    publicar) publicar ;;
    *) exit 2 ;;
esac
