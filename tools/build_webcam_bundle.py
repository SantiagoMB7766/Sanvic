"""Build the offline preview launcher; exclude weights, data and environments."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--revision')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    revision = args.revision or subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=root, text=True
    ).strip()
    payload = {
        'Probar-Sanvic.cmd': (root / 'tools/webcam/Probar-Sanvic.cmd').read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'),
        'LEEME.txt': (root / 'tools/webcam/LEEME.txt').read_bytes(),
        'runtime/launch_webcam.py': (root / 'tools/webcam/launch_webcam.py').read_bytes(),
    }
    payload['THIRD_PARTY_NOTICES.md'] = (root / 'THIRD_PARTY_NOTICES.md').read_bytes()
    for path in sorted((root / 'docs/licenses').glob('*.txt')):
        payload[f'docs/licenses/{path.name}'] = path.read_bytes()
    for path in sorted((root / 'sanvic').glob('*.py')):
        payload[f'runtime/sanvic/{path.name}'] = path.read_bytes()
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in payload.items()}
    manifest = {
        'format_version': 1, 'source_revision': revision,
        'inference_max_fps': 1, 'preview_hold_seconds': 1.5,
        'uses_existing_windows_environment': True, 'bundles_model_weights': False,
        'sha256': digests,
    }
    with args.output.open('xb') as handle, zipfile.ZipFile(handle, 'w', zipfile.ZIP_DEFLATED) as bundle:
        for name, data in payload.items():
            bundle.writestr(name, data)
        bundle.writestr('CONTENIDO.json', json.dumps(manifest, indent=2) + '\n')
    with zipfile.ZipFile(args.output) as bundle:
        assert bundle.testzip() is None
        assert all(hashlib.sha256(bundle.read(p)).hexdigest() == sha for p, sha in digests.items())
    print(json.dumps({'files': len(payload) + 1, 'bytes': args.output.stat().st_size, 'source_revision': revision}))


if __name__ == '__main__':
    main()
