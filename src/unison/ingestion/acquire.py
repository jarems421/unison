"""Download the raw inputs listed in data/sources.txt into gitignored data/raw/.

Existing files are left untouched, so a dated snapshot is never silently replaced; delete
a file to refetch it. Requests send an explicit User-Agent (TfL's CDN rejects the Python
default) and pause between files. Check provider terms and quotas before fetching.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import time
import urllib.request

USER_AGENT = "UnisonTransitResearch/0.3 (+https://github.com/jarems421/unison)"
PINNED_RELEASE = re.compile(r"/releases/download/feed-[0-9-]+/")


def read_sources(path: Path) -> list[tuple[str, str]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            name, url = line.split(maxsplit=1)
            out.append((name, url))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sources", type=Path, default=Path("data/sources.txt"))
    ap.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    ap.add_argument("--refresh", action="store_true", help="Download again even when a file exists")
    ap.add_argument("--latest-rail", action="store_true",
                    help="Take the newest gb-transit release instead of the one pinned in the sources file")
    args = ap.parse_args(argv)
    args.raw_dir.mkdir(parents=True, exist_ok=True)
    for name, url in read_sources(args.sources):
        dest = args.raw_dir / name
        if args.latest_rail:
            url = PINNED_RELEASE.sub("/releases/latest/download/", url)
        if not args.refresh and dest.exists() and dest.stat().st_size > 0:
            print(f"keep  {name}")
            continue
        print(f"fetch {name}")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        tmp = dest.with_suffix(dest.suffix + ".part")
        with urllib.request.urlopen(req, timeout=300) as r, tmp.open("wb") as fh:
            while chunk := r.read(1 << 20):
                fh.write(chunk)
        tmp.replace(dest)
        time.sleep(2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
