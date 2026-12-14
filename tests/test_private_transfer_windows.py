"""Native NTFS security checks, stdlib only, generated files <=64 KiB."""

from hashlib import sha256
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import private_transfer as transfer
from tools.private_transfer_windows import locked_reader, snapshot


@unittest.skipUnless(os.name == 'nt', 'Requires native Windows NTFS')
class NativeTransferTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='sanvic-generated-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'source.bin'
        self.data = bytes(range(256)) * 32
        self.source.write_bytes(self.data)
        self.digest = sha256(self.data).hexdigest()
        # Diagnostics contain only generated fixture identity, never private media.
        from tools.private_transfer_windows import _Native
        native = _Native()
        handle = native.open(self.source)
        try:
            import msvcrt
            descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            with os.fdopen(descriptor, 'rb') as stream:
                print('generated native/stat/fstat:', native.info(handle),
                      snapshot(self.source.lstat()), snapshot(os.fstat(stream.fileno())))
        except BaseException:
            raise
        # Fail rather than skip if the runner does not provide verified NTFS.
        with locked_reader(self.source, self.source.lstat()) as (_, verify):
            verify()

    def split(self, name='parts', digest=None):
        return transfer.split_file(self.source, self.root / name, 1024,
                                   self.digest if digest is None else digest)

    def test_roundtrip_external_hash_and_exclusive_output(self):
        self.split()
        destination = transfer.join_file(self.root / 'parts', self.root / 'joined', self.digest)
        self.assertEqual(destination.read_bytes(), self.data)
        with self.assertRaises(ValueError):
            transfer.join_file(self.root / 'parts', destination, self.digest)
        self.assertEqual(destination.read_bytes(), self.data)
        self.assertEqual(self.source.read_bytes(), self.data)

    def test_missing_and_wrong_external_hash_publish_nothing(self):
        for digest in (None, '', '0' * 64):
            with self.assertRaises(ValueError):
                transfer.split_file(self.source, self.root / 'bad', 1024, digest)
            self.assertFalse((self.root / 'bad').exists())
        self.assertFalse(list(self.root.glob('.incomplete-transfer-*')))

    def test_ctime_views_may_differ_without_losing_stability(self):
        before = self.source.lstat()
        with locked_reader(self.source, before) as (stream, verify):
            fd = os.fstat(stream.fileno())
            self.assertEqual(snapshot(before)[:4], snapshot(fd)[:4])
            self.assertEqual(stream.read(), self.data)
            verify()
        # On Python 3.14 NTFS, stat/fstat ctime can differ. This is diagnostic,
        # not a requirement for older Windows/Python versions.
        print('native ctime views equal:', before.st_ctime_ns == fd.st_ctime_ns)

    def test_existing_writer_is_denied(self):
        with self.source.open('r+b'):
            with self.assertRaises(OSError):
                self.split()
        self.assertFalse((self.root / 'parts').exists())

    def test_new_writer_delete_and_rename_are_denied_while_locked(self):
        with locked_reader(self.source, self.source.lstat()) as (_, verify):
            for operation in (lambda: self.source.open('r+b'), self.source.unlink,
                              lambda: self.source.rename(self.root / 'moved')):
                with self.assertRaises(OSError):
                    operation()
            verify()
        self.assertEqual(self.source.read_bytes(), self.data)

    def test_metadata_mutation_is_denied_or_detected(self):
        before = self.source.lstat()
        with locked_reader(self.source, before) as (_, verify):
            try:
                os.utime(self.source, ns=(before.st_atime_ns, before.st_mtime_ns + 1000000000))
            except OSError:
                verify()  # A stronger OS denial is also safe.
            else:
                with self.assertRaises(ValueError):
                    verify()

    def test_source_replaced_before_open_is_rejected(self):
        before = self.source.lstat()
        self.source.unlink()
        self.source.write_bytes(b'x' * len(self.data))
        with self.assertRaises(ValueError):
            with locked_reader(self.source, before):
                self.fail('Changed identity admitted')

    def test_alternate_stream_device_and_reparse_paths_are_rejected(self):
        from tools.private_transfer_windows import _Native
        native = _Native()
        for path in (Path(str(self.source) + ':other'), Path(r'\\.\NUL')):
            with self.assertRaises((ValueError, OSError)):
                native.open(path)
        # A junction requires no symlink privilege on the hosted runner.
        import subprocess
        junction = self.root / 'junction'
        target = self.root / 'target'
        target.mkdir()
        (target / 'file').write_bytes(b'generated')
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(junction), str(target)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            with self.assertRaises(ValueError):
                native.open(junction / 'file')
        finally:
            junction.rmdir()

    def test_corrupted_part_and_wrong_join_hash_publish_nothing(self):
        self.split()
        part = self.root / 'parts' / 'part000000.bin'
        part.write_bytes(b'x' * 1024)
        for digest in (self.digest, '0' * 64):
            with self.assertRaises(ValueError):
                transfer.join_file(self.root / 'parts', self.root / 'bad', digest)
            self.assertFalse((self.root / 'bad').exists())

    def test_lock_survives_until_split_publication(self):
        rename = Path.rename

        def publish(path, destination):
            with self.assertRaises(OSError):
                self.source.open('r+b')
            return rename(path, destination)

        with patch.object(Path, 'rename', publish):
            self.split()
        self.assertTrue((self.root / 'parts' / 'manifest.json').is_file())


if __name__ == '__main__':
    unittest.main()
