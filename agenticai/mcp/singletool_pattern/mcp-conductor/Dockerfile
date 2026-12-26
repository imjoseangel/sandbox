FROM astral/uv:python3.13-trixie-slim AS build
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
WORKDIR /usr/src/app
COPY pyproject.toml .
RUN uv sync

FROM python:3.13-slim AS runtime
ENV PATH="/usr/src/app/.venv/bin:${PATH}"
ENV PYTHONPATH="/usr/src"
COPY --from=build /usr/src/app/.venv /usr/src/app/.venv
RUN useradd --user-group --no-create-home --home-dir /nonexistent app
RUN chown -R app /usr/src/app
USER app
COPY ./app /usr/src/app/app
COPY ./mcp_servers.json /usr/src/app/mcp_servers.json
WORKDIR /usr/src/app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8050"]
