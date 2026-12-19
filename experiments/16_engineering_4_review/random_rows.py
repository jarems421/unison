"""Deterministic prepared-row differential. Run with the kernel executable as sole argument."""
import itertools
import json
import random
import subprocess
import sys
from collections import Counter

from paired import python_loop

rng = random.Random(4516)


def exercise(case):
    n = rng.randrange(2, 6)
    k = rng.choice([0, 1, 3, 31, 32, 33, 65])
    beam = 25000 if case % 2 else rng.randrange(1, 6)
    durations = [rng.randrange(0, 100) for _ in range(k)]
    last = [0] * k
    layers = []
    for i in range(n):
        options = []
        for j in range(rng.randrange(1, 5)):
            hits = [(c, rng.randrange(1, 4)) for c in range(k) if rng.random() < 0.2]
            for c, _ in hits:
                last[c] = i
            options.append((j, hits, rng.randrange(40), rng.randrange(15) * 5,
                            rng.choice([0, 100, 300, 100000])))
        layers.append(options)
    lines = [f"{n} {k} {beam}"]
    lines.extend(f"{d} {end}" for d, end in zip(durations, last))
    for options in layers:
        lines.append(str(len(options)))
        for j, hits, local, delay, price in options:
            values = [j, local, delay, price, len(hits), *itertools.chain.from_iterable(hits)]
            lines.append(" ".join(map(str, values)))
    expected = python_loop([(None, None)] * n, layers, durations, last, beam)
    output = subprocess.check_output([sys.argv[1]], input="\n".join(lines).encode()).decode()
    sizes, result = output.split("|")
    score, tail = result.strip().split(" ", 1)
    indices = json.loads(tail.rsplit(" ", 1)[0])
    assert (list(map(int, sizes.split())), float(score), indices) == expected, case

    def full_value(assignment):
        counts = Counter()
        value = 0
        for _, hits, local, delay, fare in assignment:
            counts.update(dict(hits))
            value += local - 1.2 * delay - 0.5 * fare
        return value + sum(durations[c] * m for c, m in counts.items() if m >= 2)

    assert full_value(row[j] for row, j in zip(layers, indices)) == expected[1], case
    if beam == 25000:
        assert max(map(full_value, itertools.product(*layers))) == expected[1], case


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply the path to the compiled kernel")
    for case in range(128):
        exercise(case)
    print("128 matched including 64 checked against exhaustive products")
