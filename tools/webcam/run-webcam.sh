#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"

# A WSL session can launch the Windows interpreter from a Windows checkout
# without exposing its camera to Linux. This is explicit, never a hidden fallback.
if [[ "${1:-}" == "--windows-repo" ]]; then
    if [[ $# -lt 2 ]]; then
        echo "Usage: bash tools/webcam/run-webcam.sh --windows-repo /mnt/c/path/to/Sanvic [demo options]" >&2
        exit 2
    fi
    if ! command -v wslpath >/dev/null 2>&1; then
        echo "--windows-repo requires WSL with Windows interop." >&2
        exit 1
    fi
    win_root="$(cd -- "$2" && pwd -P)"
    shift 2
    python="$win_root/.venv/Scripts/python.exe"
    launcher="$win_root/tools/webcam/run_demo.py"
    if [[ ! -f "$python" || ! -f "$launcher" ]]; then
        echo "Windows checkout or .venv missing; see docs/WEBCAM_DEMO.md." >&2
        exit 1
    fi
    exec "$python" "$(wslpath -w "$launcher")" "$@"
fi

python="$root/.venv/bin/python"
if [[ ! -x "$python" ]]; then
    echo "Missing Linux .venv; see docs/WEBCAM_DEMO.md." >&2
    exit 1
fi
if [[ "${1:-}" != "--help" && "${1:-}" != "-h" ]]; then
    if [[ ! -c /dev/video0 ]]; then
        echo "No /dev/video0. In WSL use --windows-repo /mnt/c/path/to/Sanvic; native Linux needs a camera." >&2
        exit 1
    fi
    if [[ -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
        echo "No graphical session detected; use a desktop session or Windows interop." >&2
        exit 1
    fi
fi
exec "$python" "$root/tools/webcam/run_demo.py" "$@"
