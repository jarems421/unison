"""Forward Experiment 17 flags while keeping its historical ledger untouched."""

import json
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

main = runpy.run_path("experiments/17_engineering_4_5/run.py")["main"]
scope = main.__globals__
reference = {}
with scope["LEDGER"].open(encoding="utf8") as f:
    for line in f:
        row = json.loads(line)
        if row["label"] == "e45-final":
            reference[row["group"]] = row

with TemporaryDirectory(dir=scope["LEDGER"].parent) as folder:
    scope["LEDGER"] = Path(folder) / "review.jsonl"
    main()
    with scope["LEDGER"].open(encoding="utf8") as f:
        for line in f:
            row = json.loads(line)
            old = reference[row["group"]]
            print(
                row["group"],
                row["wall_ms"],
                row["memory_after"],
                {k: v for k, v in row["counters"].items() if "native" in k},
                {
                    k: row[k] == old[k]
                    for k in ("graph_version", "source_sha256", "categories")
                },
            )
