"""Local camera files; never log account values or share them with profiles."""
import json
import os
from pathlib import Path
import stat
import tempfile


class StorageError(Exception):
    pass


class CameraStorage:
    def __init__(self, directory):
        self.directory = Path(directory)

    def path(self, name):
        return self.directory / name

    def write(self, name, text):
        # Refuse accidental persistence inside an application checkout.
        if self.directory.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise StorageError("Camera storage must be outside the application folder.")
        tmp = None
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.directory, prefix=".camera-")
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                os.chmod(tmp, 0o600)
                output.write(text)
                output.flush()
                os.fsync(output.fileno())
            os.replace(tmp, self.path(name))
        except OSError as exc:
            raise StorageError(f"Camera storage write failed (OS error {exc.errno}).") from None
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)

    def save_login(self, username, password):
        if self.directory.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise StorageError("Camera storage must be outside the application folder.")
        if not username or not password or any(ord(c) < 32 for c in username + password):
            raise StorageError("Camera login is empty or contains control characters.")
        try:
            if self.load_login() == (username, password):
                return  # Address-only edits must not rewrite or clear the saved login.
        except StorageError:
            pass
        try:
            self.write("camera-password.txt", password)
            self.write("camera-username.txt", username)
        except StorageError as exc:
            # Never leave a new password paired with an old username.
            try:
                self.forget()
            except StorageError:
                raise StorageError(str(exc) + " Could not remove incomplete login files.") from None
            raise

    def load_login(self):
        user, password = self.path("camera-username.txt"), self.path("camera-password.txt")
        if not user.exists() and not password.exists():
            return "", ""
        try:
            if user.is_symlink() or password.is_symlink():
                raise StorageError("Camera login files must not be symbolic links.")
            if os.name != "nt" and stat.S_IMODE(password.stat().st_mode) != 0o600:
                raise StorageError("Camera password permissions must be 0600; save the login again.")
            username, secret = user.read_text(encoding="utf-8"), password.read_text(encoding="utf-8")
            if not username or not secret or len(username) > 128 or len(secret) > 256:
                raise StorageError("Saved camera login is incomplete or invalid; save it again.")
            return username, secret
        except (OSError, UnicodeError) as exc:
            raise StorageError(f"Camera login read failed ({type(exc).__name__}); save it again.") from None

    def forget(self):
        failed = False
        for name in ("camera-username.txt", "camera-password.txt"):
            try:
                self.path(name).unlink(missing_ok=True)
            except OSError:
                failed = True
        if failed:
            raise StorageError("Could not delete both camera login files. Check folder permissions.")

    def save_rest(self, preset):
        self.write("camera-rest.json", json.dumps(preset, allow_nan=False))

    def load_rest(self):
        try:
            return json.loads(self.path("camera-rest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise StorageError("No readable local rest preset. Use Set rest first.") from None
