"""
Assembly workspace manager (P2-10).

Creates unique temp directory, validates artifact hashes, enforces
file count/size limits, uses safe filenames, and cleans up on all exit paths.
"""

from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path
from typing import NamedTuple


class DownloadedArtifact(NamedTuple):
    local_path: Path
    sha256: str
    size_bytes: int
    media_type: str


class WorkspaceError(Exception):
    """Raised for workspace policy violations."""


class AssemblyWorkspace:
    """
    Manages a temporary workspace for one assembly attempt.

    Path: <tmp_root>/oryn/<run_id>/<assembly_attempt_id>/
    """

    def __init__(
        self,
        tmp_root: Path,
        run_id: str,
        assembly_attempt_id: str,
        max_files: int = 10,
        max_bytes: int = 500 * 1024 * 1024,
    ) -> None:
        # Sanitize IDs — no path traversal
        safe_run = _safe_id(run_id)
        safe_attempt = _safe_id(assembly_attempt_id)
        self._dir = Path(tmp_root) / "oryn" / safe_run / safe_attempt
        self._max_files = max_files
        self._max_bytes = max_bytes
        self._files: list[Path] = []
        self._total_bytes = 0

    @property
    def directory(self) -> Path:
        return self._dir

    def create(self) -> None:
        """Create the workspace directory."""
        self._dir.mkdir(parents=True, exist_ok=True)

    def safe_path(self, name: str) -> Path:
        """Return a safe file path within the workspace (no user/provider filename leakage)."""
        safe = "".join(c for c in name if c.isalnum() or c in "_-.")
        if not safe:
            safe = str(uuid.uuid4())
        return self._dir / safe

    def write_artifact(
        self, safe_name: str, data: bytes, expected_sha256: str
    ) -> DownloadedArtifact:
        """
        Write artifact data after hash validation.

        Enforces max file count and aggregate bytes before writing.
        """
        if len(self._files) >= self._max_files:
            raise WorkspaceError(
                f"Workspace file count limit {self._max_files} reached"
            )
        actual_sha256 = hashlib.sha256(data).hexdigest()
        if actual_sha256 != expected_sha256.lower():
            raise WorkspaceError(
                f"Artifact hash mismatch for '{safe_name}': "
                f"expected={expected_sha256} computed={actual_sha256}"
            )
        if self._total_bytes + len(data) > self._max_bytes:
            raise WorkspaceError(
                f"Workspace byte limit {self._max_bytes} would be exceeded"
            )
        dest = self.safe_path(safe_name)
        dest.write_bytes(data)
        self._files.append(dest)
        self._total_bytes += len(data)
        return DownloadedArtifact(
            local_path=dest,
            sha256=actual_sha256,
            size_bytes=len(data),
            media_type="",
        )

    def cleanup(self) -> None:
        """Remove workspace directory (success, failure, or cancellation)."""
        if self._dir.exists():
            shutil.rmtree(self._dir, ignore_errors=True)

    def is_empty(self) -> bool:
        """True if workspace directory does not exist or contains no files."""
        if not self._dir.exists():
            return True
        return not any(self._dir.iterdir())

    def __enter__(self) -> "AssemblyWorkspace":
        self.create()
        return self

    def __exit__(self, *_) -> None:
        self.cleanup()


def _safe_id(value: str) -> str:
    """Strip dangerous characters from an ID used in a path component."""
    return "".join(c for c in value if c.isalnum() or c in "-_")[:64] or "unknown"


def reconcile_stale_workspaces(tmp_root: Path) -> None:
    """
    Remove any leftover workspace directories from a previous crash.

    Called on service startup.
    """
    oryn_root = Path(tmp_root) / "oryn"
    if not oryn_root.exists():
        return
    for run_dir in oryn_root.iterdir():
        if run_dir.is_dir():
            shutil.rmtree(run_dir, ignore_errors=True)
