#!/usr/bin/env bash
# One-step launcher for Linux / macOS.
#   ./run.sh         install everything (first time only) and open the app
#   ./run.sh test    run the tests instead
set -e
cd "$(dirname "$0")"

PY=$(command -v python3 || command -v python || true)
if [ -z "$PY" ]; then
    echo "Python 3.11 to 3.13 is required: https://www.python.org/downloads/"
    exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 13))'; then
    echo "Python 3.11 to 3.13 is required (found $("$PY" --version))."
    exit 1
fi

if [ ! -d .venv ]; then
    echo "Creating virtual environment in .venv ..."
    "$PY" -m venv .venv
fi
VPY=.venv/bin/python

if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
    echo "Installing packages (first run takes a minute) ..."
    "$VPY" -m pip install --quiet --upgrade pip
    "$VPY" -m pip install --quiet -r requirements.txt
    touch .venv/.installed
fi

if [ ! -f artifacts/similarity.npz ]; then
    echo "artifacts/similarity.npz is missing."
    echo "Run 'Model.ipynb' once to create it."
    exit 1
fi

if [ "$1" = "test" ]; then
    exec "$VPY" -m pytest
fi

echo "Starting the app at http://localhost:8501  (Ctrl+C to stop)"
exec "$VPY" -m streamlit run app.py
