FROM python:3.11-slim-bookworm

LABEL org.opencontainers.image.source="https://github.com/NOK1A766/edstem_mcp" \
      org.opencontainers.image.description="Read-only EdStem MCP server over stdio"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/edstem_mcp/ ./src/edstem_mcp/
RUN pip install --no-cache-dir .

USER 65532:65532
ENTRYPOINT ["edstem-mcp"]
