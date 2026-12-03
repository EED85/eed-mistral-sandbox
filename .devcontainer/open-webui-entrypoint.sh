#!/usr/bin/env bash
set -euo pipefail

readonly credentials_db=/run/credentials/credentials.duckdb

if [[ ! -f "$credentials_db" ]]; then
    echo "Missing encrypted vault: $credentials_db" >&2
    exit 1
fi

if [[ ! -t 0 ]]; then
    echo "Open WebUI needs an interactive terminal to read the vault passphrase." >&2
    exit 1
fi

printf 'Credentials vault passphrase (input is hidden):\n'
if ! IFS= read -r -s CREDENTIALS_DB_PASSWORD; then
    echo "Could not read the vault passphrase from the terminal." >&2
    exit 1
fi
printf '\n'
export CREDENTIALS_DB_PASSWORD

MISTRAL_API_KEY="$(duckdb -no-agent -batch -noheader -list -c "
    ATTACH '${credentials_db}' AS vault
        (ENCRYPTION_KEY getenv('CREDENTIALS_DB_PASSWORD'), READ_ONLY);
    SELECT secret_value
    FROM vault.credentials
    WHERE service = 'mistral' AND name = 'api_key';
" :memory:)"
unset CREDENTIALS_DB_PASSWORD

if [[ -z "$MISTRAL_API_KEY" ]]; then
    echo "Credential not found in vault: mistral/api_key" >&2
    exit 1
fi

export OPENAI_API_KEYS="$MISTRAL_API_KEY"
unset MISTRAL_API_KEY

exec bash /app/backend/start.sh
