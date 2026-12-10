#!/bin/sh
# macOS / Linux: run from source. Creates the virtual environment on first use.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || {
        echo "Python 3.12 or newer is required (e.g. from python.org or 'brew install python')." >&2
        exit 1
    }
    python3 -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python main.py "$@"
