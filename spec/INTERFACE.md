# WrapScope Interface Specification v1.1

Changes in v1.1: harness-level ERROR verdicts (section 4.1); assembly twin routines and the
`routines.json` single source of truth (section 6); `ws_ready`, inject labels and symbol
conventions (section 7.1); raw/meta log files (section 8). Sections 1–5 are unchanged, so the
oracle written against v1.0 is still valid.

This document fixes how the parts of WrapScope talk to each other, so that
different people (or tools) can build parts independently and plug them
together without rewrites. If code and this document disagree, this document
wins until it is changed on purpose (bump the version number).

Parts:
- **Firmware** (C + Thumb-2 assembly) runs on an emulated Cortex-M3 (QEMU `mps2-an385`).
- **Harness** (Python inside GDB) loads test cases into the firmware and reads results.
- **Oracle** (`harness/oracle.py`, pure Python) computes the *correct* answer for a case
  without looking at the firmware. It is written independently on purpose.
- **Logs** (`results/*.jsonl`) record every case, the observed result, the expected
  result and the verdict.

---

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

### 4.1 Harness-level verdicts (not produced by the oracle)
The harness reports these before calling the oracle, and counts them as failures:

| Verdict | Meaning |
|---|---|
| `ERROR_BAD_ROUTINE` | firmware does not know the routine id |
| `ERROR_NO_ANSWER` | firmware did not finish the case within the per-case time limit |
| `ERROR_NO_ACK` | firmware finished but `ack != seq` |
| `ERROR_BAD_STATUS` | status code not valid for that api |
| `ERROR_NOT_INJECTED` | read64 case asked for a tick injection but the inject point was never reached |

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

## 6. Firmware routine table

The table lives in **`spec/routines.json`** (single source of truth). The firmware header
`firmware/build/ws_routines_gen.h` is generated from it by `tools/gen_routines.py`, and the
harness reads the same file, so ids, widths and directions can never disagree.

| id | name | api | W | dir | correct? | bug class |
|---|---|---|---|---|---|---|
| 0x10 | `up32_ok` | timeout | 32 | up | yes | — |
| 0x11 | `up32_b1_deadline` | timeout | 32 | up | no | B1 absolute deadline compare |
| 0x12 | `up32_b2_equality` | timeout | 32 | up | no | B2 equality deadline |
| 0x13 | `up32_b3_signed` | timeout | 32 | up | no | B3 half-range (signed timeout) |
| 0x14 | `up32_b8_offbyone` | timeout | 32 | up | no | B8 `>` instead of `>=` |
| 0x18 | `up32_ok_asm` | timeout | 32 | up | yes | — (assembly twin of `up32_ok`) |
| 0x20 | `up16_ok` | timeout | 16 | up | yes | — |
| 0x21 | `up16_b4_nomask` | timeout | 16 | up | no | B4 width mismatch (no mask) |
| 0x28 | `up16_ok_asm` | timeout | 16 | up | yes | — (assembly twin of `up16_ok`) |
| 0x30 | `down24_ok` | timeout | 24 | down | yes | — |
| 0x31 | `down24_b5_direction` | timeout | 24 | down | no | B5 down-counter direction |
| 0x38 | `down24_ok_asm` | timeout | 24 | down | yes | — (assembly twin of `down24_ok`) |
| 0x40 | `read64_ok` | read64 | — | — | yes | — |
| 0x41 | `read64_b6_torn` | read64 | — | — | no | B6 torn read |

## 7. Mailbox (firmware RAM struct, read/written by the harness through GDB)

```c
typedef struct {
    uint32_t magic;        /* 0x424D5357 ("WSMB") set by firmware at boot   */
    uint32_t version;      /* 1                                              */
    uint32_t seq;          /* harness increments to request a new case       */
    uint32_t ack;          /* firmware sets ack = seq when the case is done  */
    uint32_t routine_id;   /* from section 6                                 */
    uint32_t origin;       /* timeout api: counter start value               */
    uint32_t timeout;
    uint32_t poll_step;
    uint32_t max_ticks;
    uint32_t origin64_lo;  /* read64 api                                     */
    uint32_t origin64_hi;
    uint32_t inject;       /* read64 api: 1 = inject one tick between loads  */
    uint32_t status;       /* out: 0 FIRED, 1 HANG, 2 BAD_ROUTINE, 3 READ_OK */
    uint32_t fired_after;  /* out: timeout api                               */
    uint32_t value_lo;     /* out: read64 api                                */
    uint32_t value_hi;
} ws_mailbox_t;

volatile ws_mailbox_t ws_mb;    /* symbol name the harness looks up */
void ws_case_done(void);        /* harness puts a breakpoint here   */
```

### 7.1 Symbol conventions (found by the harness with `arm-none-eabi-nm`)
- `ws_mb`, `ws_ready` (breakpoint once after boot), `ws_case_done` (breakpoint after each case)
- `ws_counter` (timeout routines read it as "now"), `ws_time_lo`, `ws_time_hi` (read64 routines)
- every routine function has exactly its name from section 6
- every read64 routine has a global label `<name>_inject` on the instruction where one tick is
  injected (the harness puts a one-shot breakpoint there)
- protocol: write fields `routine_id..inject` first, then increment `seq` last

## 8. Result log (`results/campaign-<timestamp>.jsonl`, one JSON object per line)

```json
{"case_id": 17, "routine_id": 17, "routine": "up32_b1_deadline", "api": "timeout",
 "case": {"width_bits": 32, "direction": "up", "origin": 4294967040, "timeout": 500,
          "poll_step": 1, "max_ticks": 100000},
 "observed": {"status": "FIRED", "fired_after": 0},
 "expected": {"status": "FIRED", "fired_after": 500},
 "verdict": "FAIL_EARLY"}
```
Alongside each `.jsonl` the harness writes `.meta.json` (tool versions, firmware SHA-256, git commit,
verdict counts, errors), `.raw.jsonl` (raw mailbox readings) and `.job.json` (exact requests sent),
so any run can be audited or replayed.
New runs always write new files; old logs are never overwritten.
