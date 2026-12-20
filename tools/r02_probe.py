"""Offline R02 drill with the supplied YOLOX-S export and generated controls."""

import argparse
import gc
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
import weakref

import cv2

from sanvic.detection import MODEL_SHA256, MODEL_SIZE_BYTES
from sanvic.synthetic import stop_sign_frame
from tools.visual_live import BottleChecks, checked_detector


def exercise(model: Path) -> dict:
    """Return a result only after the complete sequence succeeds."""
    checks = BottleChecks(checked_detector(model), model)
    try:
        picture = stop_sign_frame()
        before = checks.detector.detect(picture)
        if not any(item.class_id == 11 for item in before):
            raise RuntimeError('No se pudo repetir el control STOP inicial')
        ref = weakref.ref(checks.detector)
        checks.retire()
        gc.collect()
        if ref() is not None or not checks.retired.is_set():
            raise RuntimeError('El adaptador no se retiro')
        checks.submit(None, None)
        if checks.pending is not None or checks.detector is not None:
            raise RuntimeError('Se admitio trabajo tras retirar el modelo')

        with TemporaryDirectory(prefix='sanvic-r02-') as folder:
            # Same length, different contents. Never write into the model directory.
            candidate = Path(folder) / 'invalid.onnx'
            with candidate.open('xb') as stream:
                stream.truncate(MODEL_SIZE_BYTES)
            checks.model_path = candidate
            if checks.reload() or checks.detector is not None or not checks.retired.is_set():
                raise RuntimeError('Se admitio un candidato incorrecto')
        checks.model_path = model
        if not checks.reload() or checks.retired.is_set():
            raise RuntimeError('No se pudo restaurar el modelo')
        if checks.detector.detect(picture) != before:
            raise RuntimeError('Las detecciones cambiaron tras restaurar')
        return dict(probe='r02-yolox-v1', system=platform.system(),
                    python=platform.python_version(), opencv=cv2.__version__,
                    model_sha256=MODEL_SHA256, controls='black+stop',
                    retired=True, submission_blocked=True, invalid_rejected=True,
                    restored=True, same_detections=True)
    finally:
        checks.retire()
        checks.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, default=Path('models/public/yolox_s.onnx'))
    args = parser.parse_args()
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    if not args.model.is_file():
        parser.error('Falta YOLOX-S. Consulta docs/WEBCAM_DEMO.md')
    try:
        report = exercise(args.model)
    except (OSError, ValueError, RuntimeError, cv2.error) as error:
        parser.error(f'Ensayo R02 incompleto: {error}')
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
