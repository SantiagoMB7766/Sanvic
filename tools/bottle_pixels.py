"""Check TRAIN proposal decisions against the original integer pixel grid.

The caller supplies reviewed frame sizes in the same order as the frozen
batch. Agreement with a grid cannot establish the provenance of a box.
"""

from dataclasses import dataclass

from sanvic.object_evaluation import Box
from tools.bottle_supervision import Target, TrainingFrame, supervise


_Rect = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class PixelCheck:
    """Positions are zero-based, including repeated proposals and empty views."""

    ties: tuple[tuple[int, ...], ...]
    conflicts: tuple[tuple[int, ...], ...]
    targets: tuple[tuple[Target, ...], ...] | None


def _rect(box: Box, height: int, width: int) -> _Rect:
    def coordinate(value: float, size: int) -> int:
        pixel = round(value * size)
        # A nearby grid line is insufficient: never snap a subpixel proposal.
        if pixel / size != value:
            raise ValueError("Expected coordinates normalized from integer pixels")
        return pixel

    return (
        coordinate(box.x1, width), coordinate(box.y1, height),
        coordinate(box.x2, width), coordinate(box.y2, height),
    )


def _intersection(a: _Rect, b: _Rect) -> int:
    width = min(a[2], b[2]) - max(a[0], b[0])
    if width <= 0:
        return 0
    return width * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def _area(rect: _Rect) -> int:
    return (rect[2] - rect[0]) * (rect[3] - rect[1])


def _decision(
    proposal: _Rect, bottles: tuple[_Rect, ...], ignored: tuple[_Rect, ...], partial: bool,
) -> tuple[str, int | None, bool]:
    if any(_intersection(proposal, region) for region in ignored):
        return "excluded", None, False
    index = None
    tie = False
    for i, bottle in enumerate(bottles):
        overlap = _intersection(proposal, bottle)
        if not overlap:
            continue
        if index is not None:
            return "ambiguous", None, False
        union = _area(bottle) + _area(proposal) - overlap
        if 2 * overlap < union:
            return "ambiguous", None, False
        index = i
        tie = 2 * overlap == union
    if index is None:
        return ("unreviewed" if partial else "negative"), None, False
    return "positive", index, tie


def supervise_pixels(
    frames: tuple[TrainingFrame, ...], sizes: tuple[tuple[int, int], ...],
) -> PixelCheck:
    """Return supervision only if every normalized decision agrees with pixels.

    Supply (height, width) for every view. Each normalized edge must be the
    result of integer division by its axis size using Python ``/``. A tie is
    an exact pixel IoU of 1/2 for a single overlap without an ignored region.
    A disagreement anywhere withholds weights for the entire fit: changing
    one decision may change other views' weights, even in another family.
    """
    if (type(frames) is not tuple or type(sizes) is not tuple
            or not 1 <= len(frames) == len(sizes) <= 4096):
        raise ValueError("Expected one size per TRAIN view")
    for size in sizes:
        if (type(size) is not tuple or len(size) != 2
                or any(type(n) is not int or not 0 < n < 2**31 for n in size)):
            raise ValueError("Expected positive (height, width) below 2**31")
    # Reuse the complete TRAIN contract and its bounds before any pair scan.
    targets = supervise(frames)
    ties = []
    conflicts = []
    for frame, (h, w), rows in zip(frames, sizes, targets, strict=True):
        bottles = tuple(_rect(r.box, h, w) for r in frame.bottles)
        ignored = tuple(_rect(r, h, w) for r in frame.ignored)
        boundary = []
        mismatches = []
        for i, (box, row) in enumerate(zip(frame.proposals, rows, strict=True)):
            kind, index, tie = _decision(
                _rect(box, h, w), bottles, ignored, frame.coverage == "partial",
            )
            if tie:
                boundary.append(i)
            if kind != row.kind or index != row.index:
                mismatches.append(i)
        ties.append(tuple(boundary))
        conflicts.append(tuple(mismatches))
    return PixelCheck(tuple(ties), tuple(conflicts), None if any(conflicts) else targets)
