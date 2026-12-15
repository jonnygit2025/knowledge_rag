FROM python:3.12.14-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /uvx /bin/
# WeasyPrint (weekly PDF report): Pango + HarfBuzz subsetting, as in its docs for Debian >= 11,
# DejaVu as fallback with wide coverage (accents, dashes, symbols), Charis SIL (report text)
# and JetBrains Mono (labels, data, code): both static TTF, OFL, in Debian bookworm main.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
        fonts-sil-charis fonts-jetbrains-mono \
    && rm -rf /var/lib/apt/lists/*
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"
# Optional extras, e.g. "--extra whisper" for the GPU transcriber service (compose profile).
ARG UV_EXTRAS=""
# CUDA libraries of the whisper extra are pip packages: make them visible to CTranslate2.
ENV LD_LIBRARY_PATH="/app/.venv/lib/python3.12/site-packages/nvidia/cublas/lib:/app/.venv/lib/python3.12/site-packages/nvidia/cudnn/lib"
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project $UV_EXTRAS
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
COPY tests/fixtures ./tests/fixtures
RUN uv sync --frozen --no-dev $UV_EXTRAS
CMD ["knowledge-rag", "worker"]
