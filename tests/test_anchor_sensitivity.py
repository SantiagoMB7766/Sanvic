import csv
import zipfile

import cv2
import numpy as np
import pytest

from tools.anchor_sensitivity import FRAMES, WINDOWS, _bounds, _summary, run


@pytest.fixture
def package(tmp_path):
    zpath = tmp_path / 'crops.zip'
    csvpath = tmp_path / 'refs.csv'
    rng = np.random.default_rng(42)
    rows = []
    with zipfile.ZipFile(zpath, 'w') as archive:
        for w in WINDOWS:
            base = rng.integers(0, 256, (80, 80), dtype=np.uint8)
            for i, dx in zip(FRAMES, (0, 1, 2), strict=True):
                image = np.roll(base, dx, axis=1)
                ok, data = cv2.imencode('.png', image)
                assert ok
                archive.writestr(f'{w}/{i:02}.png', data.tobytes())
                rows.append([w, i, 80, 80, 'visible', 40+dx, 40, 40+dx, 40])
    with csvpath.open('w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['window', 'frame_in_window', 'crop_width_px', 'crop_height_px',
                         'state', 'x0', 'y0', 'x1', 'y1'])
        writer.writerows(rows)
    return zpath, csvpath


def test_synthetic_replay(package):
    result = run(*package)
    assert result['targets'] == 16
    assert result['reference_radius_by_axis_px']['0']['within'] == 16
    assert result['reference_radius_by_axis_px']['0']['omitted'] == 0
    assert result['direct_matched_guards']['within'] == 16
    assert len(result['initial_offsets_px']) == 9
    assert all(x['opportunities'] == 16 for x in result['initial_offsets_px'])
    assert result['reference_radius_by_axis_px']['0']['mean_upper_px_admitted'] < .1


def test_summary_retains_all_outcomes():
    result = _summary([(0., 6.), (6.1, 8.), (5., 8.), None])
    assert [result[k] for k in ('within', 'outside', 'indeterminate', 'omitted')] == [1, 1, 1, 1]
    assert result['opportunities'] == 4
    assert _summary([None])['mean_lower_px_admitted'] is None
    assert _bounds((3, 4), ((0, 0), (80, 80)), 0) == (5., 5.)


def test_missing_label(package):
    zpath, csvpath = package
    csvpath.write_text('\n'.join(csvpath.read_text().splitlines()[:-1]))
    with pytest.raises(ValueError, match='Incomplete'):
        run(zpath, csvpath)


def test_bad_dimensions(package):
    zpath, csvpath = package
    csvpath.write_text(csvpath.read_text().replace('80,80', '81,80', 1))
    with pytest.raises(ValueError, match='dimensions disagree'):
        run(zpath, csvpath)


def test_missing_crop(package, tmp_path):
    zpath, csvpath = package
    new = tmp_path / 'missing.zip'
    with zipfile.ZipFile(zpath) as source, zipfile.ZipFile(new, 'w') as target:
        for name in source.namelist():
            if name != 'W01/04.png':
                target.writestr(name, source.read(name))
    with pytest.raises(ValueError, match='Missing or duplicate crop'):
        run(new, csvpath)
