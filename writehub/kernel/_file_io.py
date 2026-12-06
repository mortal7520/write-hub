"""Publish UTF-8 text files atomically while retaining their encoding and permission bits."""

from __future__ import annotations

import codecs
import os
import shutil
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Optional

_COMMIT_LOCK = threading.Lock()


def _replace_existing(staged: Path, path: Path) -> None:
    if os.name != "nt":
        source, destination = path.stat(), staged.stat()
        if (source.st_uid, source.st_gid) != (destination.st_uid, destination.st_gid):
            os.chown(staged, source.st_uid, source.st_gid)
        shutil.copystat(path, staged)
        os.utime(staged, ns=(source.st_atime_ns, destination.st_mtime_ns))
        os.replace(staged, path)
        return

    # ReplaceFile preserves the original DACL and alternate NTFS streams.
    import ctypes
    from ctypes import wintypes

    replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
    replace.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                        wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID)
    replace.restype = wintypes.BOOL
    backup = Path(tempfile.mkdtemp(dir=path.parent, prefix=".writehub-"), "original")
    try:
        if not replace(str(path), str(staged), str(backup), 0, None, None):
            error = ctypes.WinError(ctypes.get_last_error())
            if backup.exists() and not path.exists():
                backup.rename(path)
            raise error
        backup.unlink()
    finally:
        # Keep the recoverable original if restoration itself failed.
        if not backup.exists():
            backup.parent.rmdir()


def replace_text(path: Path, original: Optional[bytes], text: str) -> bool:
    encoding = "utf-8-sig" if original and original.startswith(codecs.BOM_UTF8) else "utf-8"
    data = text.encode(encoding)
    if data == original:
        return False
    staged = path.with_name(f".writehub-{uuid.uuid4().hex}.tmp")
    # The kernel applies the process umask (and default directory ACL) at creation.
    mode = 0o666 if original is None else 0o600
    fd = os.open(staged, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), mode)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
        with _COMMIT_LOCK:
            if original is None:
                # Publishing a new file must also fail if another writer created it.
                if os.name == "nt":
                    os.rename(staged, path)
                else:
                    os.link(staged, path)
            else:
                if path.resolve() != path:
                    raise OSError(f"File path changed during editing: {path}")
                with path.open("r+b") as current:
                    if current.read() != original:
                        raise OSError(f"File changed during editing: {path}")
                _replace_existing(staged, path)
    finally:
        staged.unlink(missing_ok=True)
    return True
