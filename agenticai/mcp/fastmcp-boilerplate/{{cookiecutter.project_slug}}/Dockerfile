FROM astral/uv:python3.14-trixie-slim AS build
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
WORKDIR /usr/src/app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.14-slim AS runtime
ENV PATH="/usr/src/app/.venv/bin:${PATH}"
ENV PYTHONPATH="/usr/src"
ENV FASTMCP_STATELESS_HTTP="true"
ENV WEB_CONCURRENCY="1"
COPY --from=build /usr/src/app/.venv /usr/src/app/.venv
RUN useradd --user-group --no-create-home --home-dir /nonexistent app
RUN chown -R app /usr/src/app
USER app
COPY ./app /usr/src/app
WORKDIR /usr/src
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
