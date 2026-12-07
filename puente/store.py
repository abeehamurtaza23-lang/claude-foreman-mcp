"""Tiny JSON storage with atomic writes. Everything Puente remembers lives in data_dir."""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

_lock = threading.RLock()


def read_json(path: Path, default):
    with _lock:
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return default
        except json.JSONDecodeError:
            # Keep the broken file for inspection and start clean.
            os.replace(path, str(path) + ".broken")
            return default


def write_json(path: Path, data) -> None:
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise


def write_text(path: Path, text: str) -> None:
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
