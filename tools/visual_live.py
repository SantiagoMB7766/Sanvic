"""Local visual demo. Coordinates are pixels, times are host read times."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import monotonic_ns

import cv2
import numpy as np

from sanvic.detection import YoloXDetector
from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile, _inside, _peak, _rank_maps
from sanvic.offline_visual_crossing_trial import VisualSample, visual_crossing_trial
from sanvic.synthetic import stop_sign_frame
from sanvic.temporal import ObservationRef
from tools.visual_crossing_lab import _bottle_box

WINDOW = 'Sanvic | visual local'
GAP = TrackingProfile().max_gap_ns
LIMIT = 600
SEARCH_NS = 5_000_000_000
CONFIRM_FRAMES = 3


def checked_detector(path):
    """Verify both known controls before admitting a detector."""
    detector = YoloXDetector(path)
    if detector.detect(np.zeros((360, 640, 3), np.uint8)) != ():
        raise ValueError('Deteccion inesperada sobre fondo negro')
    if not any(item.class_id == 11 for item in detector.detect(stop_sign_frame())):
        raise ValueError('No se detecto la senal STOP de control')
    return detector


def check_bottle(detector, first, last, retired):
    for image, polygon in (first, last):
        if retired.is_set():
            return False
        box = _bottle_box(detector.detect(image), image.shape[:2])
        if box is None or not _inside(polygon, box):
            return False
    return True


class BottleChecks:
    """One inference pair at a time. Never queue frames or reuse stale results."""

    def __init__(self, detector, model_path=None):
        self.model_path = model_path
        self.retired = Event()
        self.detector = detector
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.reset()

    def reset(self):
        if self.pending is not None:
            self.retired.set()
        self.current = False
        self.label = 'YOLOX-S listo' if self.detector is not None else 'Solo etiqueta'

    def retire(self):
        # The UI thread owns state and publication. A running native forward
        # can finish, but its result cannot reach a new generation.
        self.retired.set()
        self.detector = None
        self.reset()
        if self.pending is not None:
            self.pending.cancel()

    def reload(self):
        if self.detector is not None or self.model_path is None:
            return False
        if self.pending is not None and not self.pending.done():
            self.label = 'Retirando YOLOX: espera'
            return False
        self.pending = None
        try:
            candidate = checked_detector(self.model_path)
        except (OSError, ValueError, cv2.error):
            self.label = 'Modelo rechazado: solo etiqueta'
            return False
        self.detector = candidate
        self.retired = Event()
        self.reset()
        return True

    def submit(self, first, last):
        if self.detector is None:
            return
        if self.pending is not None and not self.pending.done():
            self.reset()
            self.label = 'YOLOX ocupado: paso sin verificar'
            return
        # A discarded pair keeps its own stop signal until its forward returns.
        self.retired = Event()
        self.pending = self.pool.submit(check_bottle, self.detector, first, last, self.retired)
        self.current = True
        self.label = 'Verificando botella...'

    def status(self):
        if self.detector is None and self.pending is not None and not self.pending.done():
            return 'Retirando YOLOX: solo etiqueta'
        if self.pending is not None and self.pending.done():
            future, self.pending = self.pending, None
            if self.detector is None:
                self.label = 'Solo etiqueta'
            elif self.current:
                try:
                    valid = future.result()
                except Exception:
                    self.retire()
                    self.label = 'Fallo YOLOX: solo etiqueta'
                else:
                    self.label = 'Botella en ambos extremos' if valid else 'Botella sin confirmar'
        return self.label

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)


class _PreviewTracker(BottleTracker):
    """Refine scale after loss, only in the bounded preview."""

    _recovery_scales = BottleTracker._recovery_scales + (.70, 1.30)

    _intermediate = ()
    _workers = None

    def close(self):
        if self._workers is not None:
            self._workers.shutdown(wait=True)
            self._workers = None
        self._intermediate = ()
        super().close()

    def _features(self, gray, polygon):
        # Round before translating: half-pixel ties depend on absolute parity.
        vertices = np.rint(polygon).astype(np.int32)
        _, y, _, h = cv2.boundingRect(vertices)
        # One pixel each for Sobel, the 3x3 covariance and local maxima.
        top = max(0, y-3)
        # Keep the full width: changing column alignment can break tied scores.
        patch = gray[top:y+h+3]
        points = super()._features(patch, vertices - (0, top))
        if points is not None:
            points[:, :, 1] += top
        return points

    @staticmethod
    def _proposal_template(seed, side):
        template = cv2.resize(seed, (side, side))
        # Drop the three pixels affected by the blur at each patch edge.
        reduced = cv2.GaussianBlur(template, (7, 7), 1.5)[3:-3:3, 3:-3:3].copy()
        return template, reduced

    def _local_maps(self, gray, *, parallel=False):
        seed = self._templates[1]
        if seed.shape != (44, 44) or min(gray.shape) < 57:
            return
        if not self._intermediate:
            full = {t.shape[0] for t in self._templates}
            self._intermediate = tuple(
                self._proposal_template(seed, side)
                for side in range(31, 58) if side not in full
            )
        small = cv2.GaussianBlur(gray, (7, 7), 1.5)[::3, ::3].copy()
        if not parallel:
            yield from self._scale_maps(gray, small, self._intermediate)
            return
        split = len(self._intermediate)//2
        # Both halves read the same pixels. Join in scale order, not completion order.
        tail = self._workers.submit(list, self._scale_maps(gray, small, self._intermediate[split:]))
        yield from self._scale_maps(gray, small, self._intermediate[:split])
        yield from tail.result()

    @staticmethod
    def _scale_maps(gray, small, bank):
        for template, reduced in bank:
            side = len(template)
            scores = cv2.matchTemplate(small, reduced, cv2.TM_CCOEFF_NORMED)
            # Keep two spatially distinct proposals so a copy can veto the first.
            for _ in range(2):
                _, _, _, (u, v) = cv2.minMaxLoc(scores)
                radius = side//6
                scores[max(0, v-radius):v+radius+1, max(0, u-radius):u+radius+1] = -2
                # Undo the stride and crop. Only native scores enter the ranking.
                x, y = 3*u-3, 3*v-3
                left, top = max(0, x-3), max(0, y-3)
                roi = gray[top:y+side+3, left:x+side+3]
                if min(roi.shape) >= side:
                    yield cv2.matchTemplate(roi, template, cv2.TM_CCOEFF_NORMED), side, side, left, top

    def _recover(self, gray):
        # A constant frame cannot supply the six corners needed for recovery.
        low, high, _, _ = cv2.minMaxLoc(gray)
        if low == high:
            return None, 0., 0.
        # At smaller sizes the serial search avoids disproportionate CPU cost.
        if gray.size < 640*360:
            return _peak(gray, self._templates, local_maps=self._local_maps(gray))
        # The extra worker is a candidate only for the largest preview with
        # the 22 intermediate scales; smaller previews retain their two workers.
        parallel_local = gray.size >= 640*480 and self._templates[1].shape == (44, 44)
        if self._workers is None:
            self._workers = ThreadPoolExecutor(
                3 if parallel_local else 2, thread_name_prefix='preview-scale')

        jobs = []
        try:
            for patch in self._templates:
                jobs.append(self._workers.submit(cv2.matchTemplate, gray, patch, cv2.TM_CCOEFF_NORMED))
            local = list(self._local_maps(gray, parallel=parallel_local))
            maps = [(job.result(), patch.shape[1], patch.shape[0], 0, 0)
                    for job, patch in zip(jobs, self._templates)]
            maps.extend(local)
            return _rank_maps(maps)
        except BaseException:
            # Drain even a partially submitted frame before releasing its pixels.
            self.close()
            raise

    def confirm_flow(self, gray, points):
        # Flow alone can follow one copy when another appears at a different scale.
        candidate, score, separation = self._recover(gray)
        center = tuple(candidate.mean(axis=0))
        if (score >= self._profile.min_ncc and separation >= self._profile.min_separation
                and cv2.pointPolygonTest(points.astype(np.float32), center, False) >= 0):
            return True
        self._lose()
        return False


class Pass:
    """One bounded attempt. Never link across a loss or a restart."""

    def __init__(self, seed, line, start):
        self.count = 0
        self.frames = 0
        self.last = self.bracket = None
        self.tracker = _PreviewTracker('preview', seed)
        self.start = start
        self.line = line
        self.samples = []
        self.previous_ns = None
        self.last_seen_ns = 0
        self.searching = False
        self.streak = 0

    def step(self, frame, now):
        self.bracket = None
        self.definite = False
        elapsed = now - self.start
        index = self.frames
        if index and elapsed <= self.previous_ns:
            self.searching = False
            return None, 'Reloj invalido: pulsa ESPACIO'
        if index and elapsed - self.last_seen_ns > SEARCH_NS:
            self.searching = False
            return None, 'Etiqueta perdida: pulsa ESPACIO'
        gap = index and elapsed - self.previous_ns > GAP
        self.previous_ns = elapsed
        ref = ObservationRef('preview', timestamp_ns=elapsed, frame_index=index)
        self.frames += 1
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        track = self.tracker.update(ref, gray)
        if track.corners is None and not index:
            return None, 'Revisa la textura: pulsa ESPACIO'
        if gap or track.corners is None or track.reason == 'reacquired':
            # Keep the original template only. Nothing observed before this
            # break can contribute to the next crossing or detector pair.
            self.samples.clear()
            self.last = None
            self.searching = True
            self.streak = 0
        if track.corners is None:
            return None, 'Buscando etiqueta...'
        points = np.array(track.corners)
        xs = points[:, 0]
        interval = float(xs.min()), float(xs.max())
        self.definite = interval[1] < self.line - 2 or interval[0] > self.line + 2
        recovered = self.searching
        if recovered:
            # The first reacquired frame has already passed the whole bank.
            if track.reason == 'flow' and not self.tracker.confirm_flow(gray, points):
                self.streak = 0
                return None, 'Buscando etiqueta...'
            self.streak += 1
            if self.streak < CONFIRM_FRAMES:
                return None, 'Comprobando coincidencia...'
            if not self.definite:
                return None, 'Mueve la etiqueta a un lado de la linea'
            self.searching = False
        self.last_seen_ns = elapsed
        row = VisualSample(len(self.samples), elapsed, track.segment, interval)
        self.samples.append(row)
        if recovered:
            return points, 'Etiqueta localizada: nuevo tramo'
        initial = self.samples[0].coordinate_mm
        opposite = (initial[1] < self.line - 2 and interval[0] > self.line + 2 or
                    initial[0] > self.line + 2 and interval[1] < self.line - 2)
        if not opposite:
            if self.frames >= LIMIT and not self.count:
                return points, 'Sin paso confirmado'
            return points, None
        # The trial only compares ordered endpoints in the same units.
        # All coordinates including the margin here are pixels.
        result = visual_crossing_trial(
            self.samples, boundary_mm=self.line, uncertainty_mm=2,
            max_gap_ns=GAP, max_span_ns=2_000_000_000,
            expected_samples=len(self.samples), source_closed=True)
        # Share just the boundary observation. Tracker time and index never restart.
        self.samples = [VisualSample(0, elapsed, track.segment, interval)]
        if not result.bracket:
            self.last = 'Sin paso confirmado'
            return points, self.last
        self.count += 1
        b = self.bracket = result.bracket
        direction = 'derecha' if b.direction == 1 else 'izquierda'
        self.last = (f'Paso visual hacia la {direction} '
                     f'[{b.first_ns/1e9:.2f}, {b.last_ns/1e9:.2f}] s')
        return points, self.last


def preview(camera, detector=None, *, mirror=True):
    attempt = first = None
    checks = detector if isinstance(detector, BottleChecks) else (
        BottleChecks(detector) if detector is not None else None)
    del detector
    status = 'Clic en una etiqueta o ESPACIO para usar el recuadro'
    click = None

    def select(event, x, y, flags, userdata):
        nonlocal click
        if event == cv2.EVENT_LBUTTONDOWN:
            click = x, y

    count = 0
    right = False
    arm = False
    end = monotonic_ns() + 300_000_000_000
    try:
        if not camera.isOpened():
            raise RuntimeError('No se pudo abrir la webcam')
        cv2.namedWindow(WINDOW)
        cv2.setMouseCallback(WINDOW, select)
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
            if mirror:
                frame = cv2.flip(frame, 1)
            x, y = (3 if right else 1)*w//4, h//2
            seed = x-22, y-22, x+22, y+22
            if click is not None:
                cx, cy = click
                click = None
                if (25 <= cx < w-24 and 25 <= cy < h-24 and abs(cx-w//2) > 24):
                    seed = cx-22, cy-22, cx+22, cy+22
                    if attempt:
                        attempt.tracker.close()
                    if checks:
                        checks.reset()
                    count = 0
                    first = None
                    arm = True
                elif attempt is None:
                    status = 'Elige una zona lejos del borde y de la linea'
            points = None
            if arm:
                arm = False
                attempt = Pass(seed, w//2, now)
            if attempt is not None:
                try:
                    points, message = attempt.step(frame, now)
                except ValueError:
                    attempt.searching = False
                    points, message = None, 'Revisa la textura y la resolucion'
                if points is None:
                    first = None
                    status = message
                    if checks:
                        checks.reset()
                else:
                    status = message or attempt.last or 'Seguimiento visual'
                    if checks and checks.detector is not None and attempt.definite:
                        # Keep only the last definite side before the ambiguous interval.
                        # Copy before drawing overlays or reusing the camera buffer.
                        endpoint = frame.copy(), points
                        bracket = attempt.bracket
                        if (bracket and first is not None and first[0] == bracket.first_ns
                                and attempt.previous_ns == bracket.last_ns):
                            checks.submit(first[1], endpoint)
                        elif message:
                            checks.reset()
                        first = attempt.previous_ns, endpoint
                        del endpoint
                    count = attempt.count
                if (points is None and not attempt.searching) or attempt.frames >= LIMIT:
                    if attempt.frames >= LIMIT:
                        status = 'Fin de intento: pulsa ESPACIO'
                    attempt.tracker.close()
                    attempt = first = None

            cv2.line(frame, (w//2, 0), (w//2, h-1), (255, 190, 50), 2)
            if points is not None:
                cv2.polylines(frame, [np.rint(points).astype(np.int32)], True, (70, 235, 90), 2)
            elif attempt is None:
                cv2.rectangle(frame, seed[:2], seed[2:], (20, 215, 255), 2)
            mode = 'Espejo' if mirror else 'Directa'
            model = checks.status() if checks else 'Solo etiqueta'
            if checks and checks.detector is None:
                first = None
            labels = (status, f'{mode} | Pasos: {count} | {model}',
                      'ESPACIO iniciar | M espejo | L lado | R reiniciar | Q salir')
            if checks and checks.model_path is not None:
                labels += ('D retirar YOLOX | V volver a verificar',)
            for row, label in enumerate(labels):
                pos = (8, 24 + row*23)
                for color, thickness in [((0, 0, 0), 3), ((255, 255, 255), 1)]:
                    cv2.putText(frame, label, pos, cv2.FONT_HERSHEY_SIMPLEX,
                                min(.55, w/1180), color, thickness, cv2.LINE_AA)
            cv2.imshow(WINDOW, frame)
            key = cv2.waitKey(1) & 255
            if key in (27, ord('q')) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key != 255:
                click = None
            if checks and key == ord('d'):
                checks.retire()
                first = None
            if (checks and key == ord('v') and checks.detector is None
                    and checks.model_path is not None):
                # Loading can block. Start a fresh attempt, never span the gap.
                if attempt:
                    attempt.tracker.close()
                attempt = first = None
                count = 0
                checks.reload()
                status = 'Centra la etiqueta y pulsa ESPACIO'
            if key in (32, ord('l'), ord('r'), ord('m')):
                if key == ord('m'):
                    mirror = not mirror
                if checks:
                    checks.reset()
                first = None
                count = 0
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
        try:
            camera.release()
            cv2.destroyAllWindows()
        finally:
            if checks:
                checks.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--model', type=Path, help='YOLOX-S local para comprobar la botella en ambos extremos')
    parser.add_argument('--no-mirror', action='store_true', help='Vista directa sin reflejo horizontal')
    parser.add_argument('--check-model', action='store_true', help='Probar YOLOX-S sin abrir la camara')
    args = parser.parse_args()
    if args.check_model and not args.model:
        parser.error('--check-model requiere --model')
    cv2.setNumThreads(1)
    try:
        detector = checked_detector(args.model) if args.model else None
        if args.check_model:
            print('YOLOX-S verificado. Inferencia de prueba correcta.')
            return
    except (OSError, ValueError, cv2.error) as error:
        if args.model and not args.model.is_file():
            parser.error('Falta el modelo. En Windows ejecuta tools/webcam/Prepare-Webcam.cmd')
        parser.error(f'No se pudo verificar YOLOX-S: {error}')
    checks = BottleChecks(detector, args.model) if detector is not None else None
    del detector
    preview(cv2.VideoCapture(args.camera), checks, mirror=not args.no_mirror)


if __name__ == '__main__':
    main()
