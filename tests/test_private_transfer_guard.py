"""Generated metadata and POSIX regression; no private media."""

from contextlib import contextmanager
from hashlib import sha256
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from tools import private_transfer as transfer
from tools.private_transfer_windows import cross_check, snapshot


def info(**changes):
    fields = dict(st_mode=stat.S_IFREG | 0o600, st_dev=11, st_ino=12,
                  st_size=33, st_mtime_ns=100, st_ctime_ns=200, st_birthtime_ns=40)
    fields.update(changes)
    return SimpleNamespace(**fields)


def test_cross_api_ctime_is_not_identity_but_each_view_keeps_it():
    a, b = info(), info(st_ctime_ns=999)
    cross_check(a, b)
    assert snapshot(a) != snapshot(b)
    assert snapshot(a) != snapshot(info(st_ctime_ns=201))


@pytest.mark.parametrize('change', [dict(st_dev=0), dict(st_ino=0), dict(st_dev=9),
                                   dict(st_ino=13), dict(st_size=34), dict(st_mtime_ns=101),
                                   dict(st_birthtime_ns=41), dict(st_mode=stat.S_IFDIR)])
def test_cross_api_rejects_unproven_identity(change):
    with pytest.raises(ValueError):
        cross_check(info(), info(**change))


def test_optional_hash_on_posix_and_wrong_hash_never_publishes(tmp_path):
    source = tmp_path / 'source'
    source.write_bytes(b'generated' * 33)
    with pytest.raises(ValueError):
        transfer.split_file(source, tmp_path / 'wrong', 64, '0' * 64)
    assert not (tmp_path / 'wrong').exists()
    assert not list(tmp_path.glob('.incomplete-transfer-*'))
    digest = sha256(source.read_bytes()).hexdigest()
    transfer.split_file(source, tmp_path / 'parts', 64, digest)
    assert transfer.join_file(tmp_path / 'parts', tmp_path / 'joined', digest).read_bytes() == source.read_bytes()


@pytest.mark.skipif(os.name == 'nt', reason='POSIX replacement regression; NTFS denies replacement')
def test_source_replacement_during_read_is_rejected(tmp_path):
    source, replacement = tmp_path / 'source', tmp_path / 'replacement'
    source.write_bytes(b'a' * 1024)
    replacement.write_bytes(b'b' * 1024)
    original_reader = transfer._reader

    @contextmanager
    def replaced(path, before):
        with original_reader(path, before) as (stream, verify):
            replacement.replace(source)
            yield stream, verify

    with patch.object(transfer, '_reader', replaced), pytest.raises(ValueError):
        transfer.split_file(source, tmp_path / 'parts', 64)
    assert not (tmp_path / 'parts').exists()
    assert not list(tmp_path.glob('.incomplete-transfer-*'))


def test_existing_output_cannot_be_overwritten(tmp_path):
    source = tmp_path / 'source'
    source.write_bytes(b'generated')
    digest = sha256(source.read_bytes()).hexdigest()
    transfer.split_file(source, tmp_path / 'parts', 64, digest)
    output = tmp_path / 'occupied'
    output.write_bytes(b'keep')
    with pytest.raises(ValueError):
        transfer.join_file(tmp_path / 'parts', output, digest)
    assert output.read_bytes() == b'keep'
