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


ABI_VERSION = 2
VALUE_BOUND = 1 << 40  # as in the kernel: every row value and duration lies strictly inside +-this
load_error: str | None = None  # why the kernel is not in use, when it is not


def _reset() -> None:
    """Forget the loaded library (tests load missing, malformed and wrong-ABI files in turn)."""
    global _lib, _loaded, load_error
    _lib, _loaded, load_error = None, False, None


def _load():
    """The kernel, or None with `load_error` saying why: a missing file, a file that is not a
    library, a library without these symbols or with another interface version all fall back to
    Python; none of them escapes (review I3)."""
    global _lib, _loaded, load_error
    if _loaded:
        return _lib
    _loaded = True
    path = library_path()
    if not path.exists():
        load_error = f"no library at {path}"
        return None
    try:
        lib = ctypes.CDLL(str(path))
        lib.unison_dp_abi.restype = ctypes.c_uint32
        lib.unison_dp_abi.argtypes = []
        if lib.unison_dp_abi() != ABI_VERSION:
            load_error = f"library interface {lib.unison_dp_abi()} is not {ABI_VERSION}"
            return None
        lib.unison_token_new.restype = ctypes.c_void_p
        lib.unison_token_new.argtypes = []
        lib.unison_token_cancel.restype = None
        lib.unison_token_cancel.argtypes = [ctypes.c_void_p]
        lib.unison_token_free.restype = None
        lib.unison_token_free.argtypes = [ctypes.c_void_p]
        f = lib.unison_dp
    except (OSError, AttributeError) as exc:
        load_error = f"cannot use {path.name}: {type(exc).__name__}: {exc}"
        return None
    p64, pu32, pi64 = ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_int64)
    f.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint32,
                  pi64, pu32, p64, pu32, pi64, pi64, pi64, p64, pu32, pu32, ctypes.c_uint64, ctypes.c_void_p, pu32,
                  ctypes.POINTER(ctypes.c_double), p64]
    f.restype = ctypes.c_int32
    _lib = lib
    return lib


def library_digest() -> str | None:
    """SHA-256 of the library file in use (review M1: results name the exact binary)."""
    import hashlib  # noqa: PLC0415

    path = library_path()
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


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
    # Bounded before crossing the interface (review: 2**63 wrapped to a negative i64 and every
    # objective chose the wrong row): out-of-range input is refused, and the caller runs Python.
    if (nl == 0 or nl > 64 or not 0 < beam < 2**32 or any(not 0 <= x < 2**32 for x in (*oi, *cls, *cnt, *last_layer))
            or any(not -VALUE_BOUND < x < VALUE_BOUND for x in (*local, *delay, *fare, *dur_u))):
        raise NativeRejected("a value is outside the kernel's bounds")
    arr = lambda t, xs: (t * max(1, len(xs)))(*xs)  # noqa: E731
    token = lib.unison_token_new()
    canceller = (lambda: lib.unison_token_cancel(token))  # noqa: E731
    if budget is not None:
        budget.register_native(canceller)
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
        status = lib.unison_dp(nl, nc, len(oi), len(cls), beam, OBJECTIVES[objective], *args, remaining, token,
                               choices, ctypes.byref(score), stats)
    finally:
        # unregistered under the budget's lock before the token is freed: a concurrent cancel()
        # either reaches it while it lives or never sees it
        if budget is not None:
            budget.unregister_native(canceller)
        lib.unison_token_free(token)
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


def self_test() -> bool:
    """Startup parity check (review I3): the loaded kernel and the Python loop agree on a fixed set of
    prepared rows, every objective and several beams. A service runs this before relying on the
    kernel and disables it on any difference."""
    import random  # noqa: PLC0415

    from unison.routing import collective  # noqa: PLC0415

    if _load() is None:
        return False
    rng = random.Random(4600)
    for _ in range(12):
        nc, nl = rng.randint(1, 10), rng.randint(1, 6)
        rows = [[(oi, tuple(sorted({(c, rng.randint(1, 2)) for c in rng.sample(range(nc), rng.randint(0, min(3, nc)))})),
                  rng.randrange(900), rng.randrange(600), rng.randrange(500)) for oi in range(rng.randint(1, 8))]
                for _ in range(nl)]
        dur = [rng.randint(1, 300) for _ in range(nc)]
        last = [rng.randrange(nl) for _ in range(nc)]
        for objective in OBJECTIVES:
            for beam in (1, 4, 25_000):
                try:
                    native = combine(rows, dur, last, objective, beam)
                except NativeRejected:
                    return False
                python = collective._reference_transitions(rows, dur, last, objective, beam)
                if (native[0], native[3]) != python:
                    return False
    return True
