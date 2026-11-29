FROM ghcr.io/open-webui/open-webui:v0.13.5-slim

USER root

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-deu \
        tesseract-ocr-eng; \
    rm -rf /var/lib/apt/lists/*; \
    python3 -m pip install --no-cache-dir \
        pypdf==7.2.0 \
        Pillow==13.0.0 \
        pytesseract==0.3.13; \
    curl -fsSL https://install.duckdb.org -o /tmp/install-duckdb.sh; \
    DUCKDB_VERSION=2.0.1 sh /tmp/install-duckdb.sh; \
    install -m 0755 /root/.duckdb/cli/2.0.1/duckdb /usr/local/bin/duckdb; \
    rm -rf /tmp/install-duckdb.sh /root/.duckdb; \
    duckdb --version

COPY .devcontainer/open-webui-entrypoint.sh /usr/local/bin/open-webui-entrypoint
RUN sed -i 's/\r$//' /usr/local/bin/open-webui-entrypoint && \
    chmod 0755 /usr/local/bin/open-webui-entrypoint

CMD ["bash", "/usr/local/bin/open-webui-entrypoint"]
