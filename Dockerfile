FROM ghcr.io/astral-sh/uv:0.13-python3.14-trixie-slim

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY README.md alembic.ini ./
COPY alembic alembic
# Some source files are 0600 on the host; the non-root user must be able to read them
COPY --chmod=u=rwX,go=rX src src
RUN uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH" ROOT_DIR=/data/vault

# data.db is relative to the cwd, so running from /data keeps it and the CSVs in one volume
RUN install -d -o 1000 -g 1000 /data
USER 1000:1000
WORKDIR /data
VOLUME /data
EXPOSE 8000

CMD ["sh", "-c", "alembic -c /app/alembic.ini upgrade head && exec uvicorn xlr8.app:app --host 0.0.0.0"]
