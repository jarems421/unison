"""Reads keys from the gitignored `.env` in the working directory. The real environment wins."""

from __future__ import annotations

import os
from pathlib import Path


def load_env(path: Path = Path(".env")) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, found, value = line.strip().partition("=")
        name, value = name.strip(), value.strip().strip("\"'")
        if found and value and not name.startswith("#") and not os.environ.get(name):
            os.environ[name] = value
