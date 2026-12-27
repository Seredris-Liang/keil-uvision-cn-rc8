"""Deployment tests use tiny byte strings and never inspect a Keil installation."""

import hashlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import deploy


class DeployTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name).resolve()
        self.target = root / "安装 目录" / "UV4.exe"
        self.target.parent.mkdir()
        self.target.write_bytes(b"original")
        self.backup = root / "backup" / "original.exe"
        self.source = root / "local.exe"
        self.source.write_bytes(b"resource")
        signatures = {name.upper() + "_SHA256": hashlib.sha256(name.encode()).hexdigest()
                      for name in ("original", "rc8", "resource", "ansi")}
        hashes = mock.patch.multiple(deploy, **signatures)
        hashes.start()
        self.addCleanup(hashes.stop)
        output = mock.patch.object(sys, "stdout", io.StringIO())
        output.start()
        self.addCleanup(output.stop)

    def install(self):
        deploy.deploy("install", self.target, self.backup, self.source)

    def restore(self):
        deploy.deploy("restore", self.target, self.backup)

    def test_default_status_is_read_only(self):
        self.assertEqual(0, deploy.main(["--target", str(self.target), "--backup", str(self.backup)]))
        self.assertFalse(self.backup.parent.exists())
        self.assertEqual(self.target.read_bytes(), b"original")

    def test_install_upgrade_and_restore(self):
        self.install()
        self.assertEqual(self.target.read_bytes(), b"resource")
        self.assertEqual(self.backup.read_bytes(), b"original")
        with mock.patch("os.replace") as replace:
            self.install()
            replace.assert_not_called()
        self.source.write_bytes(b"ansi")
        self.install()
        self.assertEqual(self.target.read_bytes(), b"ansi")
        self.restore()
        self.assertEqual(self.target.read_bytes(), b"original")
        self.assertEqual(self.backup.read_bytes(), b"original")

    def test_rc8_requires_existing_original(self):
        self.target.write_bytes(b"rc8")
        for action in (self.install, self.restore):
            with self.assertRaises(ValueError):
                action()
        self.assertFalse(self.backup.exists())
        self.backup.parent.mkdir()
        self.backup.write_bytes(b"original")
        self.install()
        self.assertEqual(self.target.read_bytes(), b"resource")

    def test_unrecognized_target_or_source_never_creates_backup(self):
        for target, source in ((b"unknown", b"resource"), (b"original", b"bad"),
                               (b"original", b"rc8"), (b"original", b"original")):
            self.target.write_bytes(target)
            self.source.write_bytes(source)
            with self.assertRaises(ValueError):
                self.install()
            self.assertEqual(self.target.read_bytes(), target)
            self.assertFalse(self.backup.exists())

    def test_bad_backup_never_overwritten(self):
        self.backup.parent.mkdir()
        self.backup.write_bytes(b"other")
        for action in (self.install, self.restore):
            with self.assertRaises(ValueError):
                action()
        self.assertEqual(self.backup.read_bytes(), b"other")
        self.assertEqual(self.target.read_bytes(), b"original")

    def test_missing_or_aliased_paths(self):
        for target, backup, source in (
            (Path("UV4.exe"), self.backup, self.source),
            (self.source, self.backup, self.target),
            (self.target, self.target, self.source),
            (self.target, self.backup, self.target),
            (self.target, self.source, self.source),
            (self.target, None, self.source),
            (self.target, self.backup, None),
        ):
            with self.assertRaises(ValueError):
                deploy.deploy("install", target, backup, source)
        self.assertFalse(self.backup.exists())

    def test_hard_link_rejected(self):
        os.link(self.target, self.source.with_suffix(".link"))
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(self.backup.exists())

    def test_directory_symlink_rejected(self):
        try:
            self.backup.parent.symlink_to(self.target.parent, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(self.backup.exists())

    @unittest.skipUnless(os.name == "nt", "Windows sharing rules")
    def test_open_target_blocks_install(self):
        with self.target.open("rb"), self.assertRaises(OSError):
            self.install()
        self.assertFalse(self.backup.exists())

    def test_failed_replace_leaves_original_and_verified_backup(self):
        with mock.patch("os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            self.install()
        self.assertEqual(self.target.read_bytes(), b"original")
        self.assertEqual(self.backup.read_bytes(), b"original")
        self.assertFalse(list(self.target.parent.glob(".uv4-*")))
        self.assertFalse(list(self.backup.parent.glob(".uv4-*")))

    def test_bad_staged_copy_cannot_replace_target(self):
        self.backup.parent.mkdir()
        self.backup.write_bytes(b"original")
        with mock.patch("shutil.copyfileobj"), self.assertRaises(ValueError):
            self.install()
        self.assertEqual(self.target.read_bytes(), b"original")
        self.assertFalse(list(self.target.parent.glob(".uv4-*")))

    def test_target_changed_during_install_is_not_clobbered(self):
        self.backup.parent.mkdir()
        self.backup.write_bytes(b"original")
        with mock.patch("os.fsync", side_effect=lambda _: self.target.write_bytes(b"changed")):
            with self.assertRaises(ValueError):
                self.install()
        self.assertEqual(self.target.read_bytes(), b"changed")

    def test_backup_created_during_install_is_not_clobbered(self):
        def competing_backup(_):
            self.backup.write_bytes(b"other")
            return True

        with mock.patch("os.fsync", side_effect=competing_backup), self.assertRaises(FileExistsError):
            self.install()
        self.assertEqual(self.backup.read_bytes(), b"other")
        self.assertEqual(self.target.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
