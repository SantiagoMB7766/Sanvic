"""Experimental few-shot classification of already extracted object features."""

from dataclasses import dataclass
import math
import re

import numpy as np


@dataclass(frozen=True, slots=True)
class PrototypeResult:
    label: str | None
    similarity: float
    margin: float | None


class ObjectPrototypes:
    """Bounded online class sums of unit embeddings; no retained examples.

    Use only non-person object crops and a single fixed embedding extractor.
    Scores are cosine similarities, not calibrated probabilities.
    """

    def __init__(self, dimension: int, max_classes: int = 128,
                 max_examples: int = 100_000) -> None:
        for value, limit in ((dimension, 4096), (max_classes, 512),
                             (max_examples, 1_000_000)):
            if type(value) is not int or not 1 <= value <= limit:
                raise ValueError("invalid prototype budget")
        self.dimension = dimension
        self.max_classes = max_classes
        self.max_examples = max_examples
        self._sums: dict[str, np.ndarray] = {}
        self._counts: dict[str, int] = {}
        self._norms: dict[str, float] = {}

    def _unit(self, features: np.ndarray) -> np.ndarray:
        if (not isinstance(features, np.ndarray)
                or features.shape != (self.dimension,)
                or features.dtype.kind not in "fiu"):
            raise ValueError("invalid feature vector")
        vector = features.astype(np.float64, copy=True)
        if not np.isfinite(vector).all():
            raise ValueError("nonfinite feature vector")
        scale = np.max(np.abs(vector))
        if scale == 0:
            raise ValueError("zero feature vector")
        vector /= scale
        vector /= np.linalg.norm(vector)
        return vector

    def add(self, label: str, features: np.ndarray) -> None:
        self._validate_label(label)
        count = self._counts.get(label, 0)
        if count == 0 and len(self._sums) >= self.max_classes:
            raise ValueError("class budget exceeded")
        if count >= self.max_examples:
            raise ValueError("example budget exceeded")
        unit = self._unit(features)
        if count:
            self._sums[label] += unit
        else:
            self._sums[label] = unit
        self._counts[label] = count + 1
        self._norms[label] = float(np.linalg.norm(self._sums[label]))

    @staticmethod
    def _validate_label(label: str) -> None:
        if not isinstance(label, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", label):
            raise ValueError("invalid object label")

    def counts(self) -> dict[str, int]:
        """Return a copy of the label counts in deterministic order."""
        return dict(sorted(self._counts.items()))

    def sums(self) -> dict[str, list[float]]:
        """Export copies of the original sums, without unit normalization."""
        return {label: self._sums[label].tolist() for label in sorted(self._sums)}

    def restore_sum(self, label: str, count: int, total: np.ndarray) -> None:
        """Restore one validated aggregate without treating it as one example."""
        self._validate_label(label)
        if label in self._counts or len(self._counts) >= self.max_classes:
            raise ValueError("duplicate label or class budget exceeded")
        if type(count) is not int or not 1 <= count <= self.max_examples:
            raise ValueError("invalid example count")
        if total.shape != (self.dimension,) or total.dtype != np.float64:
            raise ValueError("invalid aggregate shape or dtype")
        total = total.copy()
        # Allow rounding in normalization and repeated float64 addition.
        upper = count * (1.0 + 1e-12)
        if not np.isfinite(total).all() or np.max(np.abs(total)) > upper:
            raise ValueError("invalid aggregate values")
        norm = float(np.linalg.norm(total))
        if norm > upper:
            raise ValueError("aggregate norm exceeds example count")
        self._sums[label] = total
        self._counts[label] = count
        self._norms[label] = norm

    def delete(self, label: str) -> None:
        """Remove a category and its entire accumulated weight."""
        self._validate_label(label)
        if label not in self._counts:
            raise ValueError("unknown object label")
        del self._sums[label], self._counts[label], self._norms[label]

    def predict(self, features: np.ndarray, *, min_similarity: float = 0.8,
                min_margin: float = 0.1) -> PrototypeResult:
        if (not math.isfinite(min_similarity) or not -1 <= min_similarity <= 1
                or not math.isfinite(min_margin) or not 0 <= min_margin <= 2):
            raise ValueError("invalid rejection thresholds")
        query = self._unit(features)
        best_label = None
        best = second = -math.inf
        for label in sorted(self._sums):
            total = self._sums[label]
            norm = self._norms[label]
            if norm <= 1e-12 * self._counts[label]:
                continue  # Incoherent/cancelled prototype.
            score = float(np.dot(query, total) / norm)
            score = min(1.0, max(-1.0, score))
            if score > best:
                best_label, best, second = label, score, best
            elif score > second:
                second = score
        if best_label is None:
            return PrototypeResult(None, -1.0, None)
        margin = best - second if math.isfinite(second) else None
        if best < min_similarity or (margin is not None and (margin == 0 or margin < min_margin)):
            best_label = None
        return PrototypeResult(best_label, best, margin)
