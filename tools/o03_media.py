"""Generated-only MOV and isolated PyAV reader. No OpenCV in the child."""
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import numpy as np


def drawn_bottle(offset: int | None) -> np.ndarray:
    """A textured label and highlights on a generated bottle. None removes it."""
    import cv2

    row, col = np.indices((180, 240))
    wall = 140 + 80 * col / 240 + 22 * row / 180 - 70 * (row >= 131)
    image = cv2.cvtColor(wall.astype(np.uint8), cv2.COLOR_GRAY2BGR)
    if offset is not None:
        x = 115 + offset
        cv2.ellipse(image, (x, 161), (33, 5), 0, 0, 360, (180, 180, 180), -1)
        edge = [(-8, 15), (-8, 51), (-12, 57), (-19, 62), (-23, 71),
                (-23, 156), (-20, 162), (0, 164)]
        shape = np.array(edge + [(-u, v) for u, v in reversed(edge)]) + (x, 0)
        cv2.fillPoly(image, [shape.astype(np.int32)], (28, 72, 32))
        cv2.rectangle(image, (x-10, 10), (x+10, 20), (35, 38, 38), -1)
        cv2.line(image, (x-17, 74), (x-17, 151), (105, 150, 100), 3)
        cv2.rectangle(image, (x-21, 86), (x+21, 132), (190, 225, 238), -1)
        cv2.putText(image, "39", (x-17, 116), cv2.FONT_HERSHEY_SIMPLEX, .85, (30, 30, 50), 2)
        dx = col - x
        light = 30 * np.cos(dx / 10) - 15 + 65 * np.exp(-((dx-12)**2) / 5)
        shine = np.where((np.abs(dx) < 24) & (row > 70), light, 0)
        image = np.clip(image + shine[:, :, None], 0, 255).astype(np.uint8)
    return cv2.GaussianBlur(image, (5, 5), .95)


def pattern(clip: str) -> tuple[int | None, ...]:
    """Two directions, loss on the final sample, and a stationary control."""
    return {"A": (0, 4, 8, 4) * 16, "B": (0, -4, -8, -4) * 15 + (0, -4, -8, None),
            "C": (0,) * 64}[clip]


def _encode(av, destination):
    with av.open(destination, mode="w", format="mov", options={"video_track_timescale": "600"}) as container:
        stream = container.add_stream("rawvideo", rate=25)
        stream.cctx.width, stream.cctx.height, stream.cctx.pix_fmt = 180, 240, "rgb24"
        stream.time_base = Fraction(1, 600)
        for i in range(64):
            raw = sys.stdin.buffer.read(180 * 240 * 3)
            image = np.frombuffer(raw, np.uint8).reshape(240, 180, 3)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, 25)
            container.mux(stream.encode(frame))
        container.mux(stream.encode())


def _decode(av):
    out = sys.stdout.buffer

    def send(*values):
        out.write(json.dumps(values).encode() + b"\n")

    # stdin is the already checked regular file, not a second path lookup.
    with os.fdopen(os.dup(0), "rb") as handle, av.open(handle, mode="r") as container:
        stream, = container.streams.video
        if stream.time_base != Fraction(1, 600) or container.streams.audio:
            raise ValueError("Unexpected streams")
        send(av.__version__, 1, 600)
        out.flush()
        for frame in container.decode(stream):
            raw = frame.to_ndarray(format="bgr24").tobytes()
            send(frame.width, frame.height, frame.pts, frame.time_base.numerator,
                 frame.time_base.denominator, hashlib.sha256(raw).hexdigest())
            out.write(raw)
    send("closed", time.process_time_ns())


if __name__ == "__main__":
    import av
    if av.__version__ != "19.1.0":
        raise ValueError("PyAV 19.1.0 required")
    if sys.argv[1:] == ["decode"]:
        _decode(av)
    elif len(sys.argv) == 3 and sys.argv[1] == "encode":
        with Path(sys.argv[2]).open("xb") as target:
            _encode(av, target)
    else:
        raise ValueError("Invalid media operation")
