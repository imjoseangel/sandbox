#!/usr/bin/env bash

#####
# Helper to start a horizontally scalable production FastMCP ASGI server
#
FASTMCP_STATELESS_HTTP="${FASTMCP_STATELESS_HTTP:-true}" \
PYTHONPATH="${PYTHONPATH:+${PYTHONPATH}:}${PWD}" \
uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers "${WEB_CONCURRENCY:-4}"
