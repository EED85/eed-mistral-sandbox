#!/usr/bin/env bash
set -euo pipefail

readonly credentials_db=/workspace/credentials.duckdb
readonly litellm_config=/workspace/.devcontainer/litellm-config.yaml

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 litellm | claude [mistral-large-latest|mistral-small-latest|codestral-latest|GLM 5.3 Flash (Mistral Hosted)]" >&2
    exit 2
fi

read_vault_credential() {
    local service="$1"
    local name="$2"
    local value

    value="$(duckdb -no-agent -batch -noheader -list -c "
        ATTACH '${credentials_db}' AS vault
            (ENCRYPTION_KEY getenv('CREDENTIALS_DB_PASSWORD'));
        SELECT secret_value
        FROM vault.credentials
        WHERE service = '${service}' AND name = '${name}';
    " :memory:)"

    if [[ -z "$value" ]]; then
        echo "Credential not found in vault: ${service}/${name}" >&2
        return 1
    fi

    printf '%s' "$value"
}

case "$1" in
    litellm)
        if [[ ! -f "$credentials_db" ]]; then
            echo "Missing encrypted vault: $credentials_db" >&2
            echo "Create it using the setup instructions in README.md." >&2
            exit 1
        fi

        read -r -s -p "Credentials vault passphrase: " CREDENTIALS_DB_PASSWORD
        printf '\n'
        export CREDENTIALS_DB_PASSWORD

        MISTRAL_API_KEY="$(read_vault_credential mistral api_key)"
        export MISTRAL_API_KEY
        unset CREDENTIALS_DB_PASSWORD
        uv sync --frozen --no-install-project
        exec uv run --frozen --no-sync litellm \
            --config "$litellm_config" \
            --host 0.0.0.0 \
            --port 4000
        ;;
    claude)
        model="${2:-mistral-large-latest}"
        case "$model" in
            mistral-large-latest|mistral-small-latest|codestral-latest) ;;
            "GLM 5.3 Flash (Mistral Hosted)"|zai-glm-5-3-flash)
                model=zai-glm-5-3-flash
                ;;
            *)
                echo "Unsupported Claude CLI model alias: $model" >&2
                exit 2
                ;;
        esac

        export ANTHROPIC_BASE_URL=http://127.0.0.1:4000
        export ANTHROPIC_AUTH_TOKEN=local-no-auth
        export ANTHROPIC_MODEL="$model"
        exec claude --model "$model"
        ;;
    *)
        echo "Unknown command: $1" >&2
        echo "Usage: $0 litellm | claude [mistral-large-latest|mistral-small-latest|codestral-latest|GLM 5.3 Flash (Mistral Hosted)]" >&2
        exit 2
        ;;
esac
