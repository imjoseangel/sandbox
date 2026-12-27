#!/usr/bin/env bash

#####
# Helper to create manually the virtual environment
# and to install the necessary packages to start
# extending MCP functionality
#

# check UV command presence
which uv > /dev/null 2>&1
if test $? -ne 0 ; then
  echo "Installing uv package..."
  pip install uv > /dev/null 2>&1
  if test $? -ne 0 ; then
    echo "pip command not found, please consider to install it"
    echo "> brew install pip"
    echo "aborting setup..."
    exit 1
  fi
  UV_CMD=$(which uv)
else
  UV_CMD=$(which uv)
fi

# create virtual env
echo "Creating Python virtual environment..."
$UV_CMD venv

# install packages
echo "Activating venv and installing required packages..."
source .venv/bin/activate && $UV_CMD sync
