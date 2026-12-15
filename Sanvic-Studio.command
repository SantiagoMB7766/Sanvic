#!/bin/sh
set -eu
cd "$(dirname "$0")"
python=${SANVIC_PYTHON:-.venv/bin/python}
if ! "$python" -c 'import cv2, fastapi, uvicorn' 2>/dev/null; then
    echo "Falta el entorno de Studio. Prepara .venv con el backend (SECURITY.md) o indica SANVIC_PYTHON." >&2
    exit 1
fi
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src -type f -newer frontend/dist/index.html -print -quit)" ]; then
    if ! command -v npm >/dev/null || [ ! -x frontend/node_modules/.bin/vite ]; then
        echo "En Terminal, con Node de frontend/.nvmrc, ejecuta npm --prefix frontend ci y npm --prefix frontend run build." >&2
        exit 1
    fi
    npm --prefix frontend run build
fi
if "$python" -c 'import av' 2>/dev/null; then
    set -- --rehearse-import "$@"
else
    echo "PyAV no disponible: se omite la preparación de vídeos largos. Puedes usar la señal y el dibujo." >&2
fi
exec "$python" -m tools.studio --open-local "$@"
