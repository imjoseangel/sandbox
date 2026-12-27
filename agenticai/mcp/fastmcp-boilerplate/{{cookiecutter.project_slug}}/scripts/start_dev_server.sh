#!/usr/bin/env bash

#####
# Helper to start a DEV MCP server with MCP Inspector
#
PYTHONPATH="${PYTHONPATH:+${PYTHONPATH}:}${PWD}" \
fastmcp dev fastmcp.json
