"""Compare original and held preview with identical local weights and drawn video.

Uses real rasterization/inference and stubbed window calls, no physical camera.
Provide the original and candidate checkouts explicitly and a NEW output folder.
"""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from contextlib import redirect_stdout


def worker(args):
    sys.path.insert(0, str(args.code.resolve()))
    import cv2
    from sanvic.cli import main
    from sanvic.object_dataset import FrameReader

    frames = drawn = 0
    has_box = False
    original_rectangle = cv2.rectangle

    def rectangle(*a, **k):
        nonlocal has_box
        if len(a) > 3 and a[3] == (0, 200, 255):
            has_box = True
        return original_rectangle(*a, **k)

    def show(*a):
        nonlocal frames, drawn, has_box
        frames += 1
        drawn += int(has_box)
        has_box = False

    cv2.rectangle, cv2.imshow = rectangle, show
    cv2.waitKey, cv2.destroyAllWindows = lambda _: -1, lambda: None
    predictions = args.output_dir / (args.worker + '.jsonl')
    sys.argv = ['sanvic', '--source', 'synthetic_stop_sign', '--seconds', '4',
                '--model', str(args.model.resolve()), '--preview', '--max-object-frames', '1',
                '--objects-jsonl', str(predictions), '--session-id', 'drawn']
    if args.worker == 'held':
        sys.argv += ['--preview-hold-seconds', '1.5']
    sink = io.StringIO()
    with redirect_stdout(sink):
        main()
    result = json.loads(sink.getvalue())
    digest = hashlib.sha256()
    with predictions.open('rb') as handle:
        reader = FrameReader(handle, 'predictions')
        for row in reader:
            digest.update(repr((row.session_id, row.frame_index, row.predicted)).encode())
    return {
        'mode': args.worker, 'cpu_seconds': result['cpu_seconds'],
        'wall_seconds': result['wall_seconds'],
        'rss_bytes': result['resources']['process_peak_rss_bytes'],
        'python_peak_bytes': result['python_peak_traced_bytes'],
        'frames': frames, 'frames_with_boxes': drawn,
        'forwards': result['object_detection']['frames_inferred'],
        'prediction_content_sha256': digest.hexdigest(),
        'model_sha256': result['object_detection']['model_sha256'],
        'environment': result['environment'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-code', type=Path)
    parser.add_argument('--candidate-code', type=Path)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--worker', choices=('original', 'held'))
    parser.add_argument('--code', type=Path)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args)))
        return
    if not args.baseline_code or not args.candidate_code or not args.model.is_file():
        parser.error('Explicit code roots and existing local model required')
    args.output_dir.mkdir()
    trials, signature = [], None
    for rep in range(3):
        target = args.output_dir / f'r{rep + 1}'
        target.mkdir()
        modes = ('original', 'held') if rep % 2 == 0 else ('held', 'original')
        for mode in modes:
            root = args.baseline_code if mode == 'original' else args.candidate_code
            cmd = [sys.executable, str(Path(__file__).resolve()), '--worker', mode,
                   '--code', str(root.resolve()), '--model', str(args.model.resolve()),
                   '--output-dir', str(target.resolve())]
            result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=120,
                                    env=dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1'))
            row = json.loads(result.stdout)
            check = [row[k] for k in ('frames', 'forwards', 'prediction_content_sha256', 'model_sha256')]
            if signature is not None and check != signature:
                raise ValueError('Inputs/inferences/predictions differ')
            signature = check
            row.update(repetition=rep + 1, order=list(modes))
            trials.append(row)
    summary = {}
    for mode in ('original', 'held'):
        summary[mode] = {}
        for metric in ('cpu_seconds', 'wall_seconds', 'rss_bytes', 'python_peak_bytes'):
            values = [r[metric] for r in trials if r['mode'] == mode]
            summary[mode][metric] = {'median': statistics.median(values), 'min': min(values), 'max': max(values)}
    report = {'study': 'drawn_preview_hold_v1', 'completed': True,
              'platform': platform.platform(), 'runs': trials, 'summary': summary,
              'scope': '4 s drawn input; real CPU inference/rasterization; window calls stubbed; not physical webcam/display latency or quality',
              'source_sha256': {p: hashlib.sha256((args.candidate_code / p).read_bytes()).hexdigest()
                                for p in ('sanvic/cli.py', 'sanvic/preview.py')}}
    with (args.output_dir / 'experiment.json').open('x') as out:
        json.dump(report, out, indent=2)
        out.write('\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
