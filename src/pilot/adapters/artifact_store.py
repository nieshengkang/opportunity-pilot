"""Local filesystem delivery store for E09 (S3 stand-in behind ``PILOT_ARTIFACT_DIR``).

Staging-then-rename keeps partial renders invisible: all four files are written
under ``<root>/_staging/<package_id>/`` and the verified staging directory is
atomically renamed onto the formal revision directory ``<root>/{tenant}/{quote}/
r{rev}/`` once the DB rows are committed. (Renaming a directory onto a file path
is not portable — Windows turns the target into a directory — so the atomic unit
is the revision directory, matching the ``object_key`` layout.) All reads resolve
and confirm the path stays inside the store root (AC4/AC5 path-traversal
defense); responses and audits never carry absolute paths.
"""

import hashlib
import shutil
from pathlib import Path

from pilot.application.errors import unavailable
from pilot.domain import delivery

__all__ = [
    "ArtifactStore",
    "digest_of",
]

_STAGING_DIR = "_staging"


def digest_of(data: bytes) -> str:
    """Lowercase hex SHA-256 of rendered bytes."""
    return hashlib.sha256(data).hexdigest()


class ArtifactStore:
    """Atomic local storage for formal delivery artifacts."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    @property
    def root(self) -> Path:
        """Resolved store root; used only inside this module and tests."""
        return self._root

    def _ensure_root(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)

    def _resolve_inside(self, object_key: str) -> Path:
        """Resolve ``object_key`` under the root, rejecting traversal (AC4/AC5)."""
        try:
            delivery.validate_object_key(object_key)
        except ValueError:
            raise unavailable() from None
        candidate = (self._root / object_key).resolve()
        if not candidate.is_relative_to(self._root):
            raise unavailable()
        return candidate

    def _revision_dir(self, object_key: str) -> Path:
        """The formal revision directory that carries ``object_key``'s file."""
        file_path = self._resolve_inside(object_key)
        return file_path.parent

    def render_to_staging(self, package_id: str, payloads: list[tuple[str, bytes]]) -> Path:
        """Write all files into a fresh staging directory; verify before rename."""
        self._ensure_root()
        staging = (self._root / _STAGING_DIR / package_id).resolve()
        if not staging.is_relative_to(self._root):
            raise unavailable()
        if staging.exists():
            raise unavailable()
        staging.mkdir(parents=True)
        try:
            for filename, data in payloads:
                target = (staging / filename).resolve()
                if not target.is_relative_to(staging):
                    raise unavailable()
                target.write_bytes(data)
            for filename, data in payloads:
                stored = (staging / filename).read_bytes()
                if digest_of(stored) != digest_of(data):
                    raise unavailable()
        except OSError as exc:
            shutil.rmtree(staging, ignore_errors=True)
            raise unavailable() from exc
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        return staging

    def promote(self, staging: Path, object_key: str) -> None:
        """Atomically move the verified staging directory to the revision directory.

        The rename is refused when the formal revision directory already exists:
        duplicate/concurrent keys are resolved at the DB level before this call,
        and existing formal bytes are never overwritten.
        """
        revision_dir = self._revision_dir(object_key)
        if revision_dir.exists():
            raise unavailable()
        revision_dir.parent.mkdir(parents=True, exist_ok=True)
        staging.rename(revision_dir)

    def discard_staging(self, package_id: str) -> None:
        """Remove a staging directory (rollback path; best effort)."""
        staging = self._root / _STAGING_DIR / package_id
        shutil.rmtree(staging, ignore_errors=True)

    def discard_formal(self, object_key: str) -> None:
        """Remove the formal revision directory after a failed DB commit (best effort)."""
        try:
            revision_dir = self._revision_dir(object_key)
        except Exception:
            return
        shutil.rmtree(revision_dir, ignore_errors=True)

    def read_formal(self, object_key: str, expected_digest: str) -> bytes:
        """Read a formal artifact and verify its bytes against the DB digest (AC5)."""
        path = self._resolve_inside(object_key)
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise unavailable() from exc
        if not path.is_file() or digest_of(data) != expected_digest:
            raise unavailable()
        return data
