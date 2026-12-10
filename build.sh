#!/bin/sh
# macOS: tests, starter word list, dist/FloatingVocabulary.app and a zip to share.
# Run ./run.sh once first to set up .venv.
# Word list: set TOEIC_OUTPUT to the pipeline output folder to rebuild it, or copy
# build/release/vocabulary.db from a Windows build (the TOEIC pipeline lives on that PC).
set -e
cd "$(dirname "$0")"
STARTER=build/release/vocabulary.db

.venv/bin/python -m pytest -q

if [ -n "$TOEIC_OUTPUT" ] && [ -d "$TOEIC_OUTPUT" ]; then
    mkdir -p build/release
    rm -f "$STARTER"
    .venv/bin/python tools/import_toeic.py "$TOEIC_OUTPUT" "$STARTER"
elif [ -f "$STARTER" ]; then
    echo "Reusing the existing $STARTER."
else
    echo "No word list: set TOEIC_OUTPUT or copy $STARTER from a Windows build." >&2
    exit 1
fi

.venv/bin/python -m PyInstaller --noconfirm --clean FloatingVocabulary.spec
ditto -c -k --keepParent dist/FloatingVocabulary.app dist/FloatingVocabulary-macos.zip
echo
echo "Built: dist/FloatingVocabulary.app"
echo "Share: dist/FloatingVocabulary-macos.zip"
