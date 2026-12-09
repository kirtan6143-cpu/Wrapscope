# WrapScope Interface Specification v1.2

Changes in v1.2 (P4, P6): WrapFix command line, idiom and report (section 10); ChronoCore
channel behaviour, COMMIT result codes, IRQ and the vector table (section 9); P1 baseline
script accepts `ELF=` and `EXPECT_FIXED=1` (section 10.3). Sections 1–8 are unchanged, so
everything written against v1.1 is still valid. The ChronoCore register map is unchanged
from P5; section 9 only defines the registers P5 reserved.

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

---

## 9. ChronoCore peripheral (P5 + P6)

Virtual prototype of a rollover-safe timer, modelled in C inside QEMU 8.2.2
(`qemu/chronocore.c`), on the `mps2-an385` board at base **0x40030000**, NVIC line **31**
(exception number 47). All registers are 32-bit; byte or halfword access is a bus error.

### 9.1 Register map

| Off | Name | Access | Meaning |
|---|---|---|---|
| 0x00 | ID | RO | 0x31524843 ("CHR1") |
| 0x04 | STATUS | RO | [1:0] armed mask, [3:2] done mask, [5:4] staged mask, [9:8] result of the last COMMIT; other bits 0 |
| 0x08 | COMMIT | WO | channel mask, see 9.2 |
| 0x0C | ACK | WO | write 1 to bit n: channel n DONE → IDLE. Ignored for IDLE/ARMED channels (ACK never cancels) |
| 0x10 | SNAP | WO | write 1: copy the whole 64-bit counter into SNAP_HI:SNAP_LO in one step |
| 0x14 / 0x18 | SNAP_LO / SNAP_HI | RO | snapshot latch |
| 0x20 / 0x30 | DELAY0 / DELAY1 | WO | duration in ticks (0 … 0xFFFFFFFF); marks the channel *staged* |
| 0x24 / 0x28 | DONE0_LO / DONE0_HI | RO | channel 0 expiry tick (64-bit) |
| 0x34 / 0x38 | DONE1_LO / DONE1_HI | RO | channel 1 expiry tick (64-bit) |
| 0x40 / 0x44 | SEED_LO / SEED_HI | RW | test clock: value to load |
| 0x48 | LOAD | WO | test clock: write 1: counter = SEED_HI:SEED_LO |
| 0x4C | STEP | WO | test clock: advance the counter by the written number of ticks |

Reads of write-only or undefined offsets return 0 and log a guest error
(`-d guest_errors`); writes to read-only or undefined offsets are ignored and logged.

### 9.2 COMMIT (all-or-none)
The written value is the channel mask. Checks, **in this order**; the first that fails sets
the result code and **nothing else changes** (staged bits and durations are kept):

| Code | Name | Condition |
|---|---|---|
| 1 | bad mask | value is not 1, 2 or 3 (any other bit set also counts) |
| 2 | busy | a selected channel is not IDLE (ARMED or DONE-not-yet-acked) |
| 3 | missing duration | a selected channel is not staged |
| 0 | ok | — |

On **ok**: one counter sample S is taken for all selected channels; for each:
deadline = S + d computed as a 32-bit add on the low word whose carry (bit 32) goes into the
high word (mod 2^64); staged bit cleared; state → ARMED. A duration of 0 goes straight to
DONE with expiry tick S. The result code is always readable in STATUS[9:8].

### 9.3 Expiry, records, IRQ
- Channel states: IDLE → (COMMIT) → ARMED → (deadline reached) → DONE → (ACK) → IDLE.
- A deadline is reached on the **tick** that makes the counter equal to it. On that tick the
  channel becomes DONE (sticky) and DONEn_HI:LO = the deadline (the exact expiry tick).
- While DONE the record does not change, even if the counter rolls over, so two 32-bit
  LDRs read a consistent 64-bit value. After ACK the record keeps its last value but is no
  longer guaranteed (it changes on the next completion).
- IRQ line level = (channel 0 DONE) OR (channel 1 DONE), recomputed after every register
  write (`qemu_set_irq`). It is level-sensitive: the handler must ACK before returning.

### 9.4 Test clock (P6: the only way the counter moves)
- `STEP n` is equivalent to n single ticks: every ARMED channel whose deadline lies in
  (now, now + n] expires with its exact deadline as the record, even inside one big step
  (implemented as remaining = deadline − now, 64-bit, checked before adding).
- `LOAD` is a test-only jump, **not** a tick: it never expires a channel. Loading the counter
  exactly onto an armed deadline does not expire it (rule made explicit in v1.2 after the
  differential test `harness/cc_diff.py` found the two models disagreeing here).
- A free-running real-time clock mode is not part of v1.2 (stretch goal).

### 9.5 Firmware conventions
- Vector table: 48 entries (16 system + 32 IRQ); `ChronoCore_IRQHandler` at index 47; all
  other IRQ slots → `Default_Handler`. Firmware without the driver gets a weak default.
- Enable: set bit 31 of NVIC_ISER0 (0xE000E100).
- `firmware/chronocore/cc_driver.S`: `int cc_arm_pair(d0, d1)` (STR DELAY0, STR DELAY1,
  STR COMMIT=3, LDR STATUS → returns STATUS[9:8]); `int cc_commit(mask)`;
  `ChronoCore_IRQHandler` (SNAP → `cc_irq_now`; copy each DONE record → `cc_rec[4]`;
  ACK exactly the copied mask; DSB; bookkeeping `cc_irq_count`, `cc_irq_mask`, `cc_irq_acked`).
- Test-only fault injection (A2 only): `-global chronocore.fault-partial-commit=on` makes
  COMMIT arm whatever it can and report ok. Default off; never used outside the sabotage test.

## 10. WrapFix (P4)

### 10.1 Command line
```
python3 harness/wrapfix.py find  ELF [--json]
python3 harness/wrapfix.py patch ELF OUT [--json] [--report REPORT.json]
```
`OUT` and `REPORT` must not exist (never overwritten); the input ELF is never modified.
`patch` exits 0 when at least one site was repaired, 1 otherwise.

### 10.2 Idiom and repair (Thumb-2, all 16-bit encodings)

| | Faulty (B1) | Repaired |
|---|---|---|
| | `ldr rN, [..]` ← "now" (closest earlier write to rN must be an LDR) | unchanged |
| 1 | `add rD, rM` (ADD reg T2 `01000100 D mmmm ddd`; ADDS T1 accepted) | `subs rD, rN, rD` (`0001101 mmm nnn ddd`) |
| 2 | `cmp rD, rN` (`0100001010 mmm nnn`; T2 high-reg form accepted) | `cmp rD, rM` |
| 3 | `ite hi` (0xBF8C) | `ite cc` (0xBF34) |
| 4–5 | `movhi rD,#0` / `movls rD,#1` | unchanged (conditions come from IT) |

Search: every STT_FUNC symbol in `.text`; literal pools are skipped using the ARM mapping
symbols `$t`/`$d`. Address → file offset = `sh_offset + (addr − sh_addr)` of `.text`.
Limit: rD and rN must be r0–r7 (16-bit SUBS); otherwise the site is reported as
"needs a trampoline patch" and left unchanged.

Report (stdout and `--report` JSON): input/output SHA-256, `.text` sh_addr/sh_offset, and per
site: function, address, file offset, registers, old and new halfwords, bits flipped, and an
objdump listing before/after. For the project firmware: `up32_b1_deadline` (address depends
on the build; WrapFix never assumes it), `4408 4298 bf8c → 1a18 4288 bf34`, 11 bits.

### 10.3 Baseline script options (P4)
`ELF=<file> EXPECT_FIXED=1 ./harness/run_baseline.sh` runs a repaired baseline binary and
expects run 2 = (500, 500). Logs are named `results/baseline-fixed-<stamp>.*`.
