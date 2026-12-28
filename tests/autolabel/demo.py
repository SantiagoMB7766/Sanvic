"""Disposable local editor fixture, with generated drawings and invented proposals.

Run from the repository root with ``python -m tests...`` or via its path.
Nothing is loaded from a user workspace; useful for a standalone browser test.
"""
from hashlib import sha256
import os
from pathlib import Path
import sys
import tempfile
import time

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from sanvic.detection import Detection
from tools.autolabel.campaign import Campaign
from tools.autolabel.proposals import Engine
from tools.autolabel.server import serve


class FixtureModel(Engine):
    def __init__(self, gate):
        self.gate = gate

    def predict(self, frame, pixels):
        self.gate()
        n = int(frame[0, 0, 0])
        h, w = frame.shape[:2]
        class Drawings:
            def __init__(self, parity):
                self.parity = parity

            def detect(self, crop):
                if crop.shape != frame.shape:
                    return ()
                objects = []
                for k, box in enumerate(boxes(w, h, n)):
                    if k % 2 == self.parity:
                        score = round(0.79-0.09*(k % 7), 3)
                        objects.append(Detection(39, "bottle", score, tuple(box)))
                    elif k == 0:
                        objects.append(Detection(39, "bottle", .62, tuple(v+3 for v in box)))
                return objects
        self.detectors = {"YOLOX-S": Drawings(0), "NanoDet": Drawings(1)}
        return super().predict(frame, pixels)


def boxes(w, h, count):
    cols = 4 if count < 10 else 14
    step = w//(cols+1)
    for k in range(count):
        x, y = step//2 + k % cols*step, h//5 + k//cols*step*2
        yield [x, y, x + step*3//4, y + min(step*7//4, h//2)]


def drawing(w, h, n):
    image = np.full((h, w, 3), (64, 51, 42), np.uint8)
    for k, (l, t, r, b) in enumerate(boxes(w, h, n)):
        color = [(75, 156, 222), (143, 162, 85), (135, 91, 179)][k % 3]
        cv2.rectangle(image, (l, t+(b-t)//4), (r, b), color, -1)
        cv2.rectangle(image, (l+(r-l)//3, t), (r-(r-l)//3, t+(b-t)//3), color, -1)
        cv2.rectangle(image, (l+4, t+(b-t)//2), (r-4, b-10), (200, 202, 205), -1)
    cv2.putText(image, "SANVIC / DEMO", (w//12, h//9), cv2.FONT_HERSHEY_SIMPLEX,
                w/900, (200, 200, 200), 2)
    image[0, 0, 0] = n
    return image


def demo(root):
    photos, items = [], []
    for i, size in enumerate([(2160, 3840, 4), (1280, 720, 1), (600, 800, 0), (1080, 1920, 84)]):
        image = drawing(*size)
        pixels = sha256(image).hexdigest()
        ok, data = cv2.imencode(".png", image)
        if not ok:
            raise RuntimeError
        photos.append(data.tobytes())
        items.append(dict(code="Demo", w=size[0], h=size[1], timebase="1/600", pts=i*600,
                          source="a"*64, raw=pixels, copy=sha256(data).hexdigest(), bgr=pixels,
                          partition="train", group="generated"))
    end = int(time.time())+900

    def gate():
        if time.time() >= end or (root/"STOP").exists():
            raise PermissionError
    c = Campaign(root, "DEMO-SIMULADA", items, "b"*64, gate, photos.__getitem__)
    c.run(FixtureModel, lambda *_: None)
    return c, end


if __name__ == "__main__":
    os.umask(0o077)
    cv2.setNumThreads(0)
    cv2.ocl.setUseOpenCL(False)
    with tempfile.TemporaryDirectory() as temp:
        campaign, expires = demo(Path(temp).resolve())
        serve(campaign, expires, lambda url: print(url, flush=True))
