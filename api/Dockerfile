FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# Packages first: this layer is rebuilt only when the lock file changes.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

COPY . .
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER nobody

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py create_manager && python manage.py load_demo && exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 2 --no-control-socket"]
