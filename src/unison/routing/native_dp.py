"""Optional native kernel for the combination DP (Engineering 4.5, P9).

`combine` runs the transition loop of `collective._combine_layers_dp` in the compiled kernel
(`native/unison_dp.rs`, built by `python native/build.py`) on rows the Python code has already
prepared, and returns the same choices, score and counters. The Python loop stays the reference and
the fallback: with no library, with UNISON_NATIVE_DP=0, or if the kernel rejects its input, the
caller runs Python. Inputs are copied into owned ctypes arrays; ctypes releases the GIL for the
call, so other Python threads keep running; a cancellation reaches the kernel through a flag.
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
import sys
import time

_HERE = Path(__file__).resolve().parent / "_native"
_NAME = {"win32": "unison_dp.dll", "darwin": "libunison_dp.dylib"}.get(sys.platform, "libunison_dp.so")
OBJECTIVES = {"balanced": 0, "fastest": 1, "cheapest": 2, "max_together": 3}
_lib = None
_loaded = False
FORCE: bool | None = None  # tests: True requires the kernel, False forbids it, None follows the environment


class NativeRejected(Exception):
    """The kernel refused its input (a defect in preparation): the caller falls back to Python."""


def library_path() -> Path:
    return Path(os.environ.get("UNISON_NATIVE_DP_PATH", _HERE / _NAME))


def _load():
    global _lib, _loaded
    if _loaded:
        return _lib
    _loaded = True
    path = library_path()
    if not path.exists():
        return None
    lib = ctypes.CDLL(str(path))
    f = lib.unison_dp
    p64, pu32, pi64 = ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_int64)
    f.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_uint32, pi64, pu32, p64, pu32, pi64,
                  pi64, pi64, p64, pu32, pu32, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint8), pu32,
                  ctypes.POINTER(ctypes.c_double), p64]
    f.restype = ctypes.c_int32
    _lib = lib
    return lib


def enabled() -> bool:
    if FORCE is not None:
        return FORCE and _load() is not None
    return os.environ.get("UNISON_NATIVE_DP", "1") != "0" and _load() is not None


def combine(rows_by_layer, dur_u, last_layer, objective: str, beam: int, budget=None):
    """Run the kernel. Returns (choices or None, score, stats, truncated); raises BudgetExceeded
    when it stopped on time or cancellation, NativeRejected when it refused the input."""
    from unison.routing.budget import BudgetExceeded  # noqa: PLC0415

    lib = _load()
    t0 = time.perf_counter()
    nl, nc = len(rows_by_layer), len(dur_u)
    offsets, oi, local, delay, fare, count_off, cls, cnt = [0], [], [], [], [], [0], [], []
    for rows in rows_by_layer:
        for o, sig, li, de, fa in rows:
            oi.append(o)
            local.append(li)
            delay.append(de)
            fare.append(fa)
            for c, n in sig:
                cls.append(c)
                cnt.append(n)
            count_off.append(len(cls))
        offsets.append(len(oi))
    arr = lambda t, xs: (t * max(1, len(xs)))(*xs)  # noqa: E731
    flag = ctypes.c_uint8(1 if budget is not None and budget.cancelled else 0)
    if budget is not None:
        budget.native_flags.append(flag)
    remaining = 0
    if budget is not None and budget.deadline is not None:
        remaining = max(1, int((budget.deadline - budget.clock()) * 1000))
    choices = (ctypes.c_uint32 * max(1, nl))()
    score = ctypes.c_double()
    stats = (ctypes.c_uint64 * 4)()
    args = (arr(ctypes.c_int64, dur_u), arr(ctypes.c_uint32, last_layer), arr(ctypes.c_uint64, offsets),
            arr(ctypes.c_uint32, oi), arr(ctypes.c_int64, local), arr(ctypes.c_int64, delay), arr(ctypes.c_int64, fare),
            arr(ctypes.c_uint64, count_off), arr(ctypes.c_uint32, cls), arr(ctypes.c_uint32, cnt))
    t1 = time.perf_counter()
    try:
        status = lib.unison_dp(nl, nc, beam, OBJECTIVES[objective], *args, remaining, ctypes.byref(flag), choices,
                               ctypes.byref(score), stats)
    finally:
        if budget is not None:
            budget.native_flags.remove(flag)
    t2 = time.perf_counter()
    # preparation and copying are reported apart from the kernel, so a kernel speed-up is never
    # mistaken for an end-to-end one
    st = {"dp_transitions": stats[0], "dp_states_max": stats[1], "dp_states_cut": stats[2],
          "dp_native_prep_ms": (t1 - t0) * 1000, "dp_native_kernel_ms": (t2 - t1) * 1000}
    if status == 0:
        return list(choices[:nl]), score.value, st, bool(stats[3])
    if status == 1:
        return None, None, st, bool(stats[3])
    if status in (2, 3):
        raise BudgetExceeded(budget.current if budget is not None else "combination",
                             "time" if status == 2 else "cancelled")
    raise NativeRejected(f"kernel status {status}")
