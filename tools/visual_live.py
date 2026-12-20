"""Local visual demo. Coordinates are pixels, times are host read times."""

import argparse
from pathlib import Path
from time import monotonic_ns

import cv2
import numpy as np

from sanvic.detection import YoloXDetector
from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile, _inside
from sanvic.offline_visual_crossing_trial import VisualSample, visual_crossing_trial
from sanvic.temporal import ObservationRef
from tools.visual_crossing_lab import _bottle_box

WINDOW = 'Sanvic | visual local'
GAP = TrackingProfile().max_gap_ns
LIMIT = 600


class Pass:
    """One bounded attempt. Never link across a loss or a restart."""

    def __init__(self, seed, line, start, detector=None):
        self.detector = detector
        self.first = None
        self.tracker = BottleTracker('preview', seed)
        self.start = start
        self.line = line
        self.samples = []

    def step(self, frame, now):
        elapsed = now - self.start
        index = len(self.samples)
        if index and not 0 < elapsed - self.samples[-1].timestamp_ns <= GAP:
            return None, 'Pausa entre imagenes'
        ref = ObservationRef('preview', timestamp_ns=elapsed, frame_index=index)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        track = self.tracker.update(ref, gray)
        if track.corners is None or track.reason not in ('seed', 'flow'):
            return None, 'Seguimiento perdido: ' + track.reason
        points = np.array(track.corners)
        xs = points[:, 0]
        interval = float(xs.min()), float(xs.max())
        self.samples.append(VisualSample(index, elapsed, track.segment, interval))
        if index == 0 and self.detector is not None:
            # Defer both checks until completion. DNN latency must not break flow.
            self.first = frame.copy(), points
        initial = self.samples[0].coordinate_mm
        opposite = (initial[1] < self.line - 2 and interval[0] > self.line + 2 or
                    initial[0] > self.line + 2 and interval[1] < self.line - 2)
        if not opposite and index + 1 < LIMIT:
            return points, None
        # The trial only compares ordered endpoints in the same units.
        # All coordinates including the margin here are pixels.
        result = visual_crossing_trial(
            self.samples, boundary_mm=self.line, uncertainty_mm=2,
            max_gap_ns=GAP, max_span_ns=2_000_000_000,
            expected_samples=index + 1, source_closed=True)
        if result.bracket:
            if self.detector is not None:
                for image, polygon in (self.first, (frame, points)):
                    box = _bottle_box(self.detector.detect(image), image.shape[:2])
                    if box is None or not _inside(polygon, box):
                        return None, 'Botella sin confirmar en ambos extremos'
            b = result.bracket
            direction = 'derecha' if b.direction == 1 else 'izquierda'
            return points, (f'Paso visual hacia la {direction} '
                            f'[{b.first_ns/1e9:.2f}, {b.last_ns/1e9:.2f}] s')
        return points, 'Sin paso confirmado'


def preview(camera, detector=None):
    attempt = None
    status = 'Centra una etiqueta con texto en el recuadro'
    right = False
    arm = False
    end = monotonic_ns() + 300_000_000_000
    try:
        if not camera.isOpened():
            raise RuntimeError('No se pudo abrir la webcam')
        cv2.namedWindow(WINDOW)
        while monotonic_ns() < end:
            ok, frame = camera.read()
            now = monotonic_ns()
            if not ok or frame is None:
                raise RuntimeError('No se pudo leer la webcam')
            h, w = frame.shape[:2]
            if max(w, h) > 4096:
                raise RuntimeError('Resolucion de webcam no compatible')
            scale = min(640 / w, 480 / h, 1)
            if scale < 1:
                frame = cv2.resize(frame, (round(w*scale), round(h*scale)),
                                   interpolation=cv2.INTER_AREA)
            h, w = frame.shape[:2]
            if min(w, h) < 120:
                raise RuntimeError('Imagen demasiado estrecha')
            x, y = (3 if right else 1)*w//4, h//2
            seed = x-22, y-22, x+22, y+22
            points = None
            if arm:
                arm = False
                attempt = Pass(seed, w//2, now, detector)
            if attempt is not None:
                try:
                    points, message = attempt.step(frame, now)
                except ValueError:
                    points, message = None, 'Revisa la textura y la resolucion'
                status = message or 'Seguimiento visual'
                if message:
                    attempt.tracker.close()
                    attempt = None

            cv2.line(frame, (w//2, 0), (w//2, h-1), (255, 190, 50), 2)
            if points is not None:
                cv2.polylines(frame, [np.rint(points).astype(np.int32)], True, (70, 235, 90), 2)
            elif attempt is None:
                cv2.rectangle(frame, seed[:2], seed[2:], (20, 215, 255), 2)
            for row, label in enumerate((status, 'ESPACIO iniciar | L lado | R reiniciar | Q salir')):
                pos = (8, 24 + row*23)
                for color, thickness in [((0, 0, 0), 3), ((255, 255, 255), 1)]:
                    cv2.putText(frame, label, pos, cv2.FONT_HERSHEY_SIMPLEX,
                                min(.55, w/1050), color, thickness, cv2.LINE_AA)
            cv2.imshow(WINDOW, frame)
            key = cv2.waitKey(1) & 255
            if key in (27, ord('q')) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key in (32, ord('l'), ord('r')):
                if attempt:
                    attempt.tracker.close()
                    attempt = None
                if key == ord('l'):
                    right = not right
                arm = key == 32
                status = 'Centra la etiqueta y pulsa ESPACIO'
    finally:
        if attempt:
            attempt.tracker.close()
        camera.release()
        cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--model', type=Path, help='YOLOX-S local para comprobar la botella en ambos extremos')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    detector = YoloXDetector(args.model) if args.model else None
    preview(cv2.VideoCapture(args.camera), detector)


if __name__ == '__main__':
    main()
