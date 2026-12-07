"""Project cards: a shared board where each project explains what it is and how to use it.

Your chats in different projects cannot see each other; the board lets them know.
Cards never accept secrets (checked by shape before saving).
"""
from __future__ import annotations

import time
from pathlib import Path

from .config import Config
from .guard import find_secrets
from .store import write_text

MAX_BYTES = 20_000


class Board:
    def __init__(self, cfg: Config):
        self.dir = cfg.data_path / "board"
        self.history = self.dir / "history"

    def _file(self, name: str) -> Path:
        clean = "".join(c for c in name.lower().strip() if c.isalnum() or c in "-_")
        if not clean:
            raise ValueError("Invalid card name")
        return self.dir / f"{clean}.md"

    def publish(self, name: str, text: str) -> str:
        size = len(text.encode("utf-8"))
        if size > MAX_BYTES:
            return f"REFUSED: the card has {size} bytes and the maximum is {MAX_BYTES}. Summarise it."
        problems = find_secrets(text)
        if problems:
            lines = "\n".join(f"- line {n}: {what} ({sample})" for n, what, sample in problems[:10])
            return ("REFUSED: the card seems to contain secrets. Write only WHERE they are stored, "
                    f"never the value:\n{lines}")
        file = self._file(name)
        if file.exists():
            stamp = time.strftime("%Y%m%d-%H%M%S")
            write_text(self.history / f"{file.stem}.{stamp}.md", file.read_text(encoding="utf-8"))
        write_text(file, text)
        return f"Card '{file.stem}' saved ({size} bytes). The previous one is kept in the history."

    def read(self, name: str = "") -> str:
        if not name.strip():
            if not self.dir.exists():
                return "There are no cards yet."
            items = []
            for f in sorted(self.dir.glob("*.md")):
                first = next((l.strip("# ").strip() for l in f.read_text(encoding="utf-8").splitlines()
                              if l.strip()), "")
                items.append(f"- {f.stem}: {first[:100]}")
            return "Cards:\n" + "\n".join(items) if items else "There are no cards yet."
        file = self._file(name)
        if not file.exists():
            return f"There is no card called '{file.stem}'. Call this tool without a name to list them."
        return file.read_text(encoding="utf-8")
