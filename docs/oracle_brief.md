You are writing ONE independent component of our student project WrapScope (RVCE, course CS234AI). Another engineer is building the firmware and test harness separately. Your job is the ORACLE: a small Python module that computes the CORRECT answer for each test case, purely from the specification below. It is written independently on purpose, so that if the harness and your oracle disagree, we know one of them has a bug.

## Rules
1. Implement ONLY from the specification below. Do not assume anything about the firmware or harness code. If any part of the spec is ambiguous or seems wrong, list it under "Spec questions" and state the assumption you used.
2. Deliver exactly two files:
   - `harness/oracle.py` with the three functions in section 5 (exact names and signatures).
   - `harness/test_oracle.py` using the standard `unittest` module.
3. Python 3.10+, standard library only. No third-party packages. No file or network access. Deterministic.
4. Validate every input exactly as section 2.2 / section 3 says and raise `ValueError` with a clear message for malformed cases. Reject `bool` where an `int` is required, and reject non-int numbers.
5. Tests must include: (a) every reference example E1–E16 from section 5.1; (b) a property test that, for many origins (including 0, 1, P-1, P-2, P/2), the expected result is identical for the same timeout/poll_step/max_ticks (origin independence) and identical for up and down; (c) boundary tests where F = P-1, F = P, F = max_ticks and F = max_ticks + 1; (d) verdict tests for every verdict value; (e) read64 at 0, 2**32-1, 2**64-1, with and without inject.
6. Keep the code simple and readable: short functions, comments that explain the arithmetic (ceil division, modular wrap, why origin does not matter). Students must explain it in a viva.
7. If you can run Python, run the tests and paste the REAL output. If you cannot, say so clearly and label any output as "EXPECTED (not run)". Never invent test results.

## Output format
1. `harness/oracle.py` (complete file)
2. `harness/test_oracle.py` (complete file)
3. Test run output (real, or clearly marked not run)
4. Spec questions / assumptions (or "none")
5. A short viva explanation: how the oracle decides FIRED / HANG / OUT_OF_CONTRACT, why correct behaviour does not depend on origin or direction, and 3 viva questions with model answers.

## Specification (WrapScope Interface Specification v1.0, sections 1–5)

## 1. Counters

A counter has a width `W` (16, 24 or 32 bits) and a period `P = 2**W`.
Its value is always in `0 .. P-1`.

- **Up-counter:** each tick, `value = (value + 1) mod P`.
- **Down-counter:** each tick, `value = (value - 1) mod P`
  (counts `P-1, P-2, ..., 1, 0, P-1, ...`; this models SysTick with RELOAD = `P-1`).

The firmware never waits for real time. It *simulates* time: it advances its
own counter variable by `poll_step` ticks between checks. The harness uses GDB
to set where the counter starts (`origin`).

## 2. The timeout case (API `"timeout"`)

Every routine under test answers one question:
"Has at least `timeout` ticks passed since `start`?"

The firmware runs this loop for one case (pseudo-code, exact):

```
counter = origin
start   = counter            # the routine's start sample
t       = 0                  # true ticks elapsed (never wraps; 64-bit)
loop:
    if routine_expired(start, timeout):       # reads counter itself
        status = FIRED; fired_after = t; stop
    if t + poll_step > max_ticks:
        status = HANG;  fired_after = t; stop  # gave up; t is last checked time
    advance counter by poll_step ticks (up or down, modulo P)
    t = t + poll_step
```

### 2.1 Correct behaviour (what the oracle computes)

Let `F` = the smallest multiple of `poll_step` that is `>= timeout`
(`F = 0` when `timeout = 0`). Formula: `F = ceil(timeout / poll_step) * poll_step`.

- If `F >= P`: the case is **OUT_OF_CONTRACT** (an n-bit counter cannot measure
  that interval; no routine is judged on it).
- Else if `F > max_ticks`: correct result is **HANG**.
- Else: correct result is **FIRED** with `fired_after = F`.

Correct behaviour does **not** depend on `origin` or on counter direction.
That is the whole point: a correct routine behaves the same wherever the
counter starts, including just before rollover.

### 2.2 Valid inputs

| Field | Type | Rule |
|---|---|---|
| `width_bits` | int | one of 16, 24, 32 |
| `direction` | str | `"up"` or `"down"` |
| `origin` | int | `0 <= origin < P` |
| `timeout` | int | `0 <= timeout < P` |
| `poll_step` | int | `1 <= poll_step < P` |
| `max_ticks` | int | `0 <= max_ticks < 2**31` |

Anything else is a malformed case: the oracle raises `ValueError`.

## 3. The 64-bit read case (API `"read64"`)

Tests routines that read a 64-bit time as two 32-bit halves.

| Field | Type | Rule |
|---|---|---|
| `origin64` | int | `0 <= origin64 < 2**64` (true time before the read) |
| `inject` | bool | `True` = exactly one tick happens between the routine's two loads |

Correct behaviour: the returned value must be a time that really existed while
the read was happening.
- `inject = False`: allowed values = `{origin64}`
- `inject = True`: allowed values = `{origin64, (origin64 + 1) mod 2**64}`

## 4. Verdicts

Compare the observed result with the oracle's expected result:

| Verdict | Meaning |
|---|---|
| `PASS` | observed equals expected (for read64: observed value is in the allowed set) |
| `FAIL_EARLY` | expected FIRED and observed FIRED with a smaller `fired_after`; or expected HANG and observed FIRED |
| `FAIL_LATE` | expected FIRED, observed FIRED with larger `fired_after` |
| `FAIL_HANG` | expected FIRED, observed HANG |
| `FAIL_TORN` | read64: observed value not in the allowed set |
| `OUT_OF_CONTRACT` | the case itself is out of contract; not counted as pass or fail |

For expected HANG: observed HANG is `PASS`; observed FIRED is `FAIL_EARLY`
(a correct routine could not have fired within `max_ticks`).
For expected OUT_OF_CONTRACT the verdict is always `OUT_OF_CONTRACT`, whatever was observed.

## 5. Oracle module (`harness/oracle.py`)

Pure Python 3.10+, standard library only. Must not import anything from the
harness or read firmware files.

```python
def expected_timeout(case: dict) -> dict:
    """case keys: width_bits, direction, origin, timeout, poll_step, max_ticks
    returns {"status": "FIRED" | "HANG" | "OUT_OF_CONTRACT",
             "fired_after": int | None}   # int only when status == "FIRED"
    raises ValueError on malformed input"""

def expected_read64(case: dict) -> dict:
    """case keys: origin64, inject
    returns {"allowed": sorted list of ints}
    raises ValueError on malformed input"""

def verdict(api: str, case: dict, observed: dict) -> str:
    """api: "timeout" or "read64"
    observed for timeout: {"status": "FIRED" | "HANG", "fired_after": int}
    observed for read64:  {"value": int}
    returns one of: PASS, FAIL_EARLY, FAIL_LATE, FAIL_HANG, FAIL_TORN, OUT_OF_CONTRACT"""
```

### 5.1 Reference examples (the oracle MUST reproduce these)

| # | api | case | expected / observed | result |
|---|---|---|---|---|
| E1 | timeout | W=32 up, origin=0xFFFFFF00, T=500, step=1, max=100000 | expected | FIRED, 500 |
| E2 | timeout | same as E1 but step=3 | expected | FIRED, 501 |
| E3 | timeout | W=32 up, origin=0, T=0, step=1, max=10 | expected | FIRED, 0 |
| E4 | timeout | W=16 up, origin=0, T=65535, step=1, max=100000 | expected | FIRED, 65535 |
| E5 | timeout | W=16 up, origin=0, T=65535, step=2, max=200000 | expected | OUT_OF_CONTRACT |
| E6 | timeout | W=32 up, origin=5, T=500, step=1, max=400 | expected | HANG, None |
| E7 | timeout | W=24 down, origin=10, T=100, step=7, max=1000 | expected | FIRED, 105 |
| E8 | timeout | E1 case, observed FIRED 0 | verdict | FAIL_EARLY |
| E9 | timeout | E1 case, observed FIRED 501 | verdict | FAIL_LATE |
| E10 | timeout | E1 case, observed HANG 100000 | verdict | FAIL_HANG |
| E11 | timeout | E6 case, observed HANG 400 | verdict | PASS |
| E12 | timeout | E6 case, observed FIRED 3 | verdict | FAIL_EARLY |
| E13 | read64 | origin64=0x00000000FFFFFFFF, inject=True | expected | allowed [0xFFFFFFFF, 0x100000000] |
| E14 | read64 | E13 case, observed 0 | verdict | FAIL_TORN |
| E15 | read64 | origin64=2**64-1, inject=True | expected | allowed [0, 2**64-1] |
| E16 | timeout | W=16 up, origin=0, T=70000, step=1, max=10 | expected | raises ValueError (T >= P) |
