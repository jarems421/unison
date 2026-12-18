"""Small exact menu experiment. Synthetic times in minutes. No product weights."""
from collections import Counter
from itertools import product
from random import Random


def menus(k, seed):
    # Three dated trains, each with three successive five-minute segments.
    # Each traveller has a private direct option and private connectors
    # to and from a variable continuous stretch of each train.
    rng = Random(seed)
    out = []
    for i in range(k):
        row = [(0, ())]
        for train in range(3):
            left = rng.randrange(2)
            right = rng.randrange(left+1, 4)
            atoms = tuple(3*train+x for x in range(left, right))
            row.append((rng.randrange(1, 10), atoms))
        out.append(sorted(row))
    return out


def brute(rows, paired):
    best = None
    for assignment in product(*rows):
        if paired and not set(assignment[0][1]).intersection(assignment[1][1]):
            continue
        count = Counter(a for _, atoms in assignment for a in atoms)
        score = 5*sum(c for c in count.values() if c >= 2)-sum(d for d, _ in assignment)
        if best is None or score > best:
            best = score
    return best


def solve(rows, paired=False):
    # When requested, travellers 0 and 1 must share at least one movement.
    # At i=1 only traveller 0 contributes to occupancy, so this test is exact.
    states = {(0,)*9: 0}
    peak = 1
    transitions = 0
    for i, row in enumerate(rows):
        nxt = {}
        for occ, score in states.items():
            for delay, atoms in row:
                transitions += 1
                if paired and i == 1 and not any(occ[a] for a in atoms):
                    continue
                new = list(occ)
                val = score-delay
                for a in atoms:
                    val += (0, 10, 5)[occ[a]]
                    new[a] = min(2, new[a]+1)
                key = tuple(new)
                if key not in nxt or val > nxt[key]:
                    nxt[key] = val
        states = nxt
        peak = max(peak, len(states))
    return max(states.values(), default=None), peak, transitions


if __name__ == '__main__':
    assert solve([[(0,(0,))],[(0,(1,))]], True)[0] is None
    assert solve([[(0,(0,1))],[(0,(0,))],[(0,(1,))]])[0] == 20
    assert solve([[(0,()), (3,(0,))]]*2)[0] == 4  # neither benefits by moving alone
    assert solve([[(0,(0,))]]*12)[0] == 60
    print('k assignments peak_states max_transitions top2_losses paired_false_infeasible')
    checks = 0
    for k in range(2,13):
        peaks, steps, losses, false = [], [], 0, 0
        for seed in range(10):
            rows = menus(k, seed)
            best, peak, transitions = solve(rows)
            forced = solve(rows, True)[0]
            if k <= 6:
                assert best == brute(rows, False)
                assert forced == brute(rows, True)
                checks += 2
            limited = [row[:2] for row in rows]
            losses += solve(limited)[0] < best
            false += forced is not None and solve(limited, True)[0] is None
            peaks.append(peak)
            steps.append(transitions)
        print(k, 4**k, max(peaks), max(steps), losses, false)
    print('independent comparisons', checks)
