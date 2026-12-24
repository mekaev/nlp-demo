#!/bin/bash
set -eu
cd "$(dirname "$0")"
PY=python3
if [[ -x .venv/bin/python ]]; then PY=.venv/bin/python; fi
if ! "$PY" -B -c 'from PIL import Image, ImageFont' 2>/dev/null; then
    echo "Настрой окружение по инструкции в README.md. Для запуска нужен Pillow."
    exit 1
fi
exec "$PY" -B -m studio --open "$@"
