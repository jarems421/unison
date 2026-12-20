"""Build the optional native combination kernel (Engineering 4.5, P9).

Compiles `native/unison_dp.rs` (no dependencies, no Cargo) into a shared library next to the
planner, where `unison.routing.native_dp` looks for it. Without it the planner uses the Python
implementation, which stays the reference. Set UNISON_NATIVE_DP=0 to disable a built kernel.

Usage (repository root):
    python native/build.py                 # rustc from PATH or $RUSTC
    RUSTC=/path/to/rustc python native/build.py
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "src/unison/routing/_native"


def library_name() -> str:
    return {"win32": "unison_dp.dll", "darwin": "libunison_dp.dylib"}.get(sys.platform, "libunison_dp.so")


def main() -> None:
    rustc = os.environ.get("RUSTC") or shutil.which("rustc")
    if not rustc:
        raise SystemExit("rustc not found: install Rust or set RUSTC; the planner works without the kernel")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / library_name()
    cmd = [rustc, "-O", "--edition", "2021", "--crate-type", "cdylib", "-C", "strip=symbols",
           "-C", "target-feature=+crt-static", str(ROOT / "native/unison_dp.rs"), "-o", str(out)]
    subprocess.run(cmd, check=True)
    version = subprocess.run([rustc, "--version"], capture_output=True, text=True).stdout.strip()
    (OUT_DIR / "BUILD.txt").write_text(f"{version}\n{' '.join(cmd[1:-3])}\n", encoding="utf-8")
    print(f"built {out} with {version}")


if __name__ == "__main__":
    main()
