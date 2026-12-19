"""Apply one mutation from mutations.py to a temporary copy of src/ and run chosen tests.

For diagnosing a surviving mutation: shows whether the named tests notice it.

Usage (repository root):
    python experiments/07_integrity_closure/one_mutation.py M62 test_safe_reachability
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    spec = importlib.util.spec_from_file_location("m", ROOT / "experiments/07_integrity_closure/mutations.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    mid, tests = sys.argv[1], sys.argv[2:]
    _, rule, rel, old, new = next(m for m in mod.MUTATIONS if m[0] == mid)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        shutil.copytree(ROOT / "src", src, ignore=shutil.ignore_patterns("__pycache__"))
        target = src / "unison" / rel
        text = target.read_text(encoding="utf-8")
        assert text.count(old) == 1, f"{mid}: target not found exactly once"
        target.write_text(text.replace(old, new), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(src), str(ROOT / "tests")]))
        proc = subprocess.run([sys.executable, "-m", "unittest", *tests], capture_output=True, text=True, env=env,
                              cwd=ROOT)
        print(f"{mid} ({rule}):", "killed" if proc.returncode else "SURVIVED")
        print(proc.stderr[-3000:])


if __name__ == "__main__":
    main()
