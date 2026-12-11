import hashlib
import json
from fractions import Fraction
from zipfile import ZipFile

import pytest

from tools.physical_replay_lab import read_package


def package(tmp_path, *, change=None, video=b'example', extras=()):
    p = dict(derived_frames=33, derived_width=720, derived_height=700,
             derived_time_base='1/600', included_source_indices=[70, 102],
             derived_sha256=hashlib.sha256(video).hexdigest(),
             mapping=[dict(derived_index=i, source_index=70+i, relative_pts=i*25,
                           relative_ns=round(Fraction(i*25, 600)*1_000_000_000))
                      for i in range(33)])
    if change:
        change(p)
    path = tmp_path / 'demo.zip'
    with ZipFile(path, 'w') as archive:
        archive.writestr('provenance.json', json.dumps(p))
        archive.writestr('demo.mp4', video)
        archive.writestr('README.txt', 'private')
        for name in extras:
            archive.writestr(name, 'unexpected')
    return path


def test_read_package(tmp_path):
    out = tmp_path / 'video.mp4'
    times = read_package(package(tmp_path), out)
    assert len(times) == 33 and times[0] == 0 and times[1] == 41_666_667
    assert out.read_bytes() == b'example'


@pytest.mark.parametrize('change', [lambda p: p.update(derived_width=721),
                                    lambda p: p.update(derived_sha256='0'*64),
                                    lambda p: p['mapping'][3].update(relative_ns=0),
                                    lambda p: p['mapping'][3].update(source_index=0),
                                    lambda p: p['mapping'].pop()])
def test_invalid_package(tmp_path, change):
    with pytest.raises(ValueError):
        read_package(package(tmp_path, change=change), tmp_path / 'video.mp4')


def test_unexpected_member(tmp_path):
    with pytest.raises(ValueError, match='package_members'):
        read_package(package(tmp_path, extras=('../unexpected',)), tmp_path / 'video.mp4')
    assert not (tmp_path / 'unexpected').exists()


def test_read_reference(tmp_path):
    from tools.physical_replay_lab import read_reference

    path = tmp_path / 'reference.json'
    path.write_text(json.dumps({'profile': 'image_projection_manual_v1', 'labels': ['unknown']*33}))
    assert read_reference(path) == ('unknown',)*33


@pytest.mark.parametrize('record', [dict(profile='physical', labels=['unknown']*33),
                                    dict(profile='image_projection_manual_v1', labels=['unknown']*32),
                                    dict(profile='image_projection_manual_v1', labels=[None]*33)])
def test_invalid_reference_file(tmp_path, record):
    from tools.physical_replay_lab import read_reference

    path = tmp_path / 'reference.json'
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        read_reference(path)
