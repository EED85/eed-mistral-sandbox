FROM ghcr.io/open-webui/open-webui:v0.13.5-slim

USER root

RUN set -eux; \
    curl -fsSL https://install.duckdb.org -o /tmp/install-duckdb.sh; \
    DUCKDB_VERSION=2.0.1 sh /tmp/install-duckdb.sh; \
    install -m 0755 /root/.duckdb/cli/2.0.1/duckdb /usr/local/bin/duckdb; \
    rm -rf /tmp/install-duckdb.sh /root/.duckdb; \
    duckdb --version

COPY .devcontainer/open-webui-entrypoint.sh /usr/local/bin/open-webui-entrypoint
RUN chmod 0755 /usr/local/bin/open-webui-entrypoint

CMD ["bash", "/usr/local/bin/open-webui-entrypoint"]
