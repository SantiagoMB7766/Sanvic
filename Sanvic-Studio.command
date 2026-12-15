#!/bin/sh
set -eu
cd "$(dirname "$0")"
python=${SANVIC_PYTHON:-.venv/bin/python}
if ! "$python" -c 'import av, cv2, fastapi, uvicorn' 2>/dev/null; then
    echo "Falta el entorno Python de Studio con PyAV. Consulta docs/STUDIO.md." >&2
    exit 1
fi
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src -type f -newer frontend/dist/index.html -print -quit)" ]; then
    if [ ! -x frontend/node_modules/.bin/vite ]; then
        echo "Prepara la consola con npm --prefix frontend ci (ver docs/STUDIO.md)." >&2
        exit 1
    fi
    npm --prefix frontend run build
fi
exec "$python" -m tools.studio --rehearse-import --open-local "$@"
