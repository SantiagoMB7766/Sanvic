#!/bin/sh
set -eu
cd "$(dirname "$0")"
python=${SANVIC_PYTHON:-.venv/bin/python}
if ! "$python" -c 'from importlib.util import find_spec; import sys; sys.exit(not all(find_spec(m) for m in ("cv2","fastapi","uvicorn")))' 2>/dev/null; then
    echo "Falta el entorno de Studio. Prepara .venv con el backend (SECURITY.md) o indica SANVIC_PYTHON." >&2
    exit 1
fi
if [ "${1:-}" = --demo ]; then
    run=${SANVIC_GENERATED_ROOT:-"$HOME/.local/share/sanvic-generated-280/run"}
    if [ "$#" -ne 1 ] || [ ! -d "$run/generated" ]; then
        echo "Usa --demo solo. Indica en SANVIC_GENERATED_ROOT el directorio run del ejemplo generado #288." >&2
        exit 1
    fi
    set -- --actions --generated "$run"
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
    echo "Sin PyAV: usa la señal o el replay. Para vídeos largos indica SANVIC_PYTHON con PyAV 19.1.0 (docs/ACTION_ANNOTATION.md)." >&2
fi
exec "$python" -m tools.studio --open-local "$@"
