import numpy as np
import pytest

from sanvic.object_prototypes import ObjectPrototypes


def vector(x, y):
    return np.array([x, y], dtype=float)


def test_learning_and_rejection():
    model = ObjectPrototypes(2)
    model.add("cup", vector(1, 0))
    model.add("cup", vector(2, 0.1))
    model.add("book", vector(0, 1))
    assert model.predict(vector(1, 0)).label == "cup"
    assert model.predict(vector(0, 1)).label == "book"
    assert model.predict(vector(1, 1)).label is None
    assert model.predict(vector(-1, 0)).label is None


def test_tie_abstains_even_at_zero_margin():
    model = ObjectPrototypes(2)
    model.add("cup", vector(1, 0))
    model.add("book", vector(1, 0))
    assert model.predict(vector(1, 0), min_margin=0).label is None


def test_no_prototype_and_cancellation():
    model = ObjectPrototypes(2)
    assert model.predict(vector(1, 0)).label is None
    model.add("cup", vector(1, 0))
    model.add("cup", vector(-1, 0))
    assert model.predict(vector(1, 0)).label is None


def test_budgets_and_failed_update():
    model = ObjectPrototypes(2, max_classes=1, max_examples=1)
    with pytest.raises(ValueError):
        model.add("cup", vector(0, 0))
    model.add("cup", vector(1, 0))
    with pytest.raises(ValueError):
        model.add("book", vector(0, 1))
    with pytest.raises(ValueError):
        model.add("cup", vector(0, 1))
    assert model.predict(vector(1, 0)).label == "cup"


@pytest.mark.parametrize("features", [vector(0, 0), vector(np.nan, 0),
    vector(np.inf, 1), np.array([1]), np.array([1j, 2j]), np.array([True, False])])
def test_bad_vectors(features):
    model = ObjectPrototypes(2)
    with pytest.raises(ValueError):
        model.add("cup", features)
    with pytest.raises(ValueError):
        model.predict(features)


@pytest.mark.parametrize("magnitude", [1e-300, 1e300])
def test_extreme_norm(magnitude):
    model = ObjectPrototypes(2)
    model.add("cup", vector(magnitude, magnitude))
    assert model.predict(vector(1, 1)).similarity == pytest.approx(1.0)


def test_input_not_modified_or_retained():
    model = ObjectPrototypes(2)
    sample = vector(3, 0)
    model.add("cup", sample)
    assert sample[0] == 3
    sample[:] = 0
    assert model.predict(vector(1, 0)).label == "cup"


def test_cached_norm_refresh_and_recovery():
    model = ObjectPrototypes(2)
    model.add("cup", vector(1, 0))
    model.add("cup", vector(-1, 0))
    assert model.predict(vector(1, 0)).label is None
    model.add("cup", vector(0, 1))
    assert model.predict(vector(0, 1)).label == "cup"
    assert model.predict(vector(0, 1)).similarity == pytest.approx(1.0)


def test_cached_norm_matches_direct_oracle():
    rng = np.random.default_rng(42)
    model = ObjectPrototypes(16)
    sums = {}
    for i in range(60):
        label = f"object_{i % 5}"
        sample = rng.normal(size=16)
        model.add(label, sample)
        unit = sample / np.max(np.abs(sample))
        unit /= np.linalg.norm(unit)
        sums[label] = sums.get(label, np.zeros(16)) + unit
        q = rng.normal(size=16)
        q /= np.max(np.abs(q))
        q /= np.linalg.norm(q)
        scores = sorted(
            ((float(np.clip(np.dot(q, total) / np.linalg.norm(total), -1, 1)), name)
             for name, total in sums.items()), reverse=True
        )
        result = model.predict(q, min_similarity=-1, min_margin=0)
        assert result.label == scores[0][1]
        assert result.similarity == pytest.approx(scores[0][0], abs=1e-14)
        if len(scores) > 1:
            assert result.margin == pytest.approx(scores[0][0] - scores[1][0], abs=1e-14)
        else:
            assert result.margin is None
