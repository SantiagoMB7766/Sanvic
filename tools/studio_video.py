"""Generate one short lossless VFR sample. Run PyAV separately from OpenCV."""

from fractions import Fraction
from pathlib import Path
import sys


def encode(directory: Path) -> None:
    import av
    import numpy as np

    with (directory / "signal.mkv").open("xb") as file, av.open(file, "w", format="matroska") as output:
        stream = output.add_stream("ffv1", rate=25)
        stream.cctx.width = stream.cctx.height = 640
        stream.cctx.pix_fmt = "bgr0"
        stream.time_base = stream.cctx.time_base = Fraction(1, 1000)
        for i in range(50):
            data = sys.stdin.buffer.read(640*640*3)
            array = np.frombuffer(data, np.uint8).reshape((640, 640, 3))
            frame = av.VideoFrame.from_ndarray(array, format="bgr24")
            frame.time_base = Fraction(1, 1000)
            frame.pts = 40*i + 10*(i % 2)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())


if __name__ == "__main__":
    encode(Path(sys.argv[1]))
