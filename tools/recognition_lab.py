"""Learn inanimate object categories from local PNG/JPEG crops and classify a query."""

import argparse
import json
import os
import stat
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_object_recognition import (
    MODEL_ID,
    MODEL_SHA256,
    InsufficientDetail,
    InvalidCrop,
    MobileNetEmbedding,
    RecognitionResult,
    recognize,
)

_MAX_IMAGE_BYTES = 8 * 1024**2
_MAX_EXAMPLES = 64


def _decode_image(path: Path) -> np.ndarray:
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _MAX_IMAGE_BYTES:
            raise ValueError("expected a local regular image within 8 MiB")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            payload = handle.read(info.st_size + 1)
    finally:
        os.close(descriptor)
    if len(payload) != info.st_size or not payload.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ValueError("expected unchanged PNG or JPEG bytes")
    frame = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8),
                         cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    if frame is None:
        raise ValueError("image could not be decoded")
    return frame


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--example", action="append", required=True, metavar="LABEL=FILE")
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--compare", type=Path, help="optionally compare the query with this crop")
    parser.add_argument("--min-similarity", type=float, required=True)
    parser.add_argument("--min-margin", type=float, required=True)
    args = parser.parse_args(argv)
    if len(args.example) > _MAX_EXAMPLES:
        parser.error(f"provide at most {_MAX_EXAMPLES} examples")
    if not (-1 <= args.min_similarity <= 1 and 0 <= args.min_margin <= 2):
        parser.error("thresholds must be finite and in their cosine ranges")
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    try:
        extractor = MobileNetEmbedding(args.weights)
        catalog = ObjectPrototypes(extractor.dimension, max_examples=_MAX_EXAMPLES)
        for example in args.example:
            label, separator, path = example.partition("=")
            if not separator or not path:
                raise ValueError("expected --example LABEL=FILE")
            catalog.add(label, extractor.extract(_decode_image(Path(path))))
    except (ValueError, OSError, cv2.error) as error:
        parser.error(str(error))

    status = 0
    pair_similarity = None
    try:
        image = _decode_image(args.image)
    except (ValueError, OSError, cv2.error):
        result = RecognitionResult(None, None, None, None, "invalid_image")
        status = 2
    else:
        try:
            vector = extractor.extract(image)
        except InsufficientDetail:
            result = RecognitionResult(None, None, None, None, "insufficient_detail")
        except InvalidCrop:
            result = RecognitionResult(None, None, None, None, "invalid_image")
            status = 2
        except (ValueError, cv2.error) as error:
            parser.error(f"query crop or model output: {error}")
        else:
            result = recognize(catalog, vector, min_similarity=args.min_similarity,
                               min_margin=args.min_margin)
            if args.compare is not None:
                try:
                    other = extractor.extract(_decode_image(args.compare))
                except (ValueError, OSError, cv2.error) as error:
                    parser.error(f"comparison image: {error}")
                pair_similarity = float(np.clip(np.dot(vector, other), -1.0, 1.0))

    print(json.dumps({
        "model": MODEL_ID,
        "model_sha256": MODEL_SHA256,
        "embedding_dimension": extractor.dimension,
        **asdict(result),
        "abstained": result.label is None,
        "pair_similarity": pair_similarity,
    }, allow_nan=False))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
