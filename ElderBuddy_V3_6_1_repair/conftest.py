"""Shared test setup.

A few sandboxed Windows environments deny Python-created files under the
platform temp directory, while the repository itself is writable. The fallback
below keeps the full regression suite runnable (nothing is skipped) by using a
pre-created project-local case directory. In a normal environment the standard
tempfile implementation is used unchanged.
"""
from __future__ import annotations

import shutil
import tempfile
import uuid
from pathlib import Path

import pytest

_TMP = Path(__file__).resolve().parent / ".pytest_tmp"
_TMP.mkdir(exist_ok=True)
tempfile.tempdir = str(_TMP)


def _write_probe() -> bool:
    probe_dir = None
    try:
        probe_dir = Path(tempfile.mkdtemp(prefix="probe_", dir=_TMP))
        probe = probe_dir / "write_probe.txt"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        probe_dir.rmdir()
        return True
    except OSError:
        if probe_dir is not None:
            shutil.rmtree(probe_dir, ignore_errors=True)
        return False


if not _write_probe():
    _CASE = _TMP / "case"
    _CASE.mkdir(exist_ok=True)

    class _RestrictedTemporaryDirectory:
        """Minimal stand-in that reuses one pre-created, writable directory."""

        def __init__(self, suffix=None, prefix=None, dir=None, ignore_cleanup_errors=False, delete=True):
            self.name = str(_CASE)

        def cleanup(self) -> None:
            for child in list(Path(self.name).iterdir()):
                try:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)
                except OSError:
                    pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            self.cleanup()
            return False

    tempfile.TemporaryDirectory = _RestrictedTemporaryDirectory


@pytest.fixture()
def isolated_db():
    """Give each pytest test a fresh SQLite file without using platform temp."""
    import db

    case_dir = _TMP / "case"
    case_dir.mkdir(exist_ok=True)
    path = case_dir / f"pytest_{uuid.uuid4().hex}.db"
    old_path = db.DB_PATH
    db.DB_PATH = path
    db.init_db()
    try:
        yield path
    finally:
        db.DB_PATH = old_path
        for suffix in ("", "-journal", "-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)
