#!/bin/sh
# macOS: run the tests, then build dist/FloatingVocabulary.app (run ./run.sh once first to set up .venv).
set -e
cd "$(dirname "$0")"
.venv/bin/python -m pytest -q
.venv/bin/python -m PyInstaller --noconfirm --clean FloatingVocabulary.spec
echo
echo "Built: dist/FloatingVocabulary.app"
