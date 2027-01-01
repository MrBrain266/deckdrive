import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import uuid

from deckdrive.camera_storage import CameraStorage, StorageError


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = CameraStorage(self.tmp.name)
        self.user, self.secret = uuid.uuid4().hex, uuid.uuid4().hex

    def test_separate_login_address_and_forget(self):
        s = self.storage
        s.save_login(self.user, self.secret)
        s.write("camera.json", json.dumps({"host": "127.0.0.1", "stream": "stream2"}))
        s.write("camera.json", json.dumps({"host": "127.0.0.2", "stream": "stream2"}))
        self.assertEqual(s.load_login(), (self.user, self.secret))
        s.forget()
        self.assertEqual(s.load_login(), ("", ""))
        self.assertTrue(s.path("camera.json").exists())

    def test_permissions_set_before_secret_write(self):
        real_chmod = os.chmod
        def check(path, mode):
            self.assertEqual(Path(path).read_text(), "")
            self.assertEqual(mode, 0o600)
            real_chmod(path, mode)
        with patch("deckdrive.camera_storage.os.chmod", side_effect=check):
            self.storage.save_login(self.user, self.secret)

    def test_address_only_edit_does_not_rewrite_saved_login(self):
        self.storage.save_login(self.user, self.secret)
        with patch.object(self.storage, "write", side_effect=AssertionError("Login rewritten")):
            self.storage.save_login(self.user, self.secret)
        self.assertEqual(self.storage.load_login(), (self.user, self.secret))

    @unittest.skipIf(os.name == "nt", "POSIX permission enforcement requires Linux")
    def test_password_is_owner_only_and_rejects_loose_permissions(self):
        self.storage.save_login(self.user, self.secret)
        path = self.storage.path("camera-password.txt")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        path.chmod(0o644)
        with self.assertRaises(StorageError):
            self.storage.load_login()

    def test_failed_save_cannot_mix_accounts_or_leak(self):
        self.storage.save_login(self.user, self.secret)
        with patch("deckdrive.camera_storage.os.replace", side_effect=OSError(13, self.secret)):
            with self.assertRaises(StorageError) as raised:
                self.storage.save_login(uuid.uuid4().hex, uuid.uuid4().hex)
        self.assertNotIn(self.secret, str(raised.exception))
        self.assertEqual(self.storage.load_login(), ("", ""))
        self.assertFalse(list(Path(self.tmp.name).glob(".camera-*")))

    def test_refuses_app_folder(self):
        import deckdrive.camera_storage as module
        storage = CameraStorage(Path(module.__file__).parent)
        with self.assertRaises(StorageError):
            storage.save_login(self.user, self.secret)

    def test_forget_attempts_both_deletions_on_error(self):
        self.storage.save_login(self.user, self.secret)
        original = Path.unlink
        def unlink(path, **kwargs):
            if path.name == "camera-username.txt":
                raise PermissionError()
            return original(path, **kwargs)
        with patch.object(Path, "unlink", unlink), self.assertRaises(StorageError):
            self.storage.forget()
        self.assertFalse(self.storage.path("camera-password.txt").exists())
