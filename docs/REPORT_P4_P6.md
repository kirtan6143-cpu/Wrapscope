# Phase report — second half (P4, P6, P7)

All numbers below come from files in `results/` named `evidence-*` and `baseline-fixed-*`,
produced on 9 Dec 2026 with arm-none-eabi-gcc 13.2.1, QEMU 8.2.2 (system build for P1–P4,
ChronoCore build from `tools/build_qemu.sh` for P5/P6), GDB 15.0.50, Python 3, Ubuntu 24.04.
**Re-run `tools/verify_phase.sh` on the presenting laptop and quote your own logs** (rule 4).

## 1. What was built
| Phase | Files |
|---|---|
| P4 WrapFix | `harness/wrapfix.py` (ELF parser + Thumb-2 idiom finder + same-size patcher), `harness/tests/p4_test.py`; `harness/run_baseline.sh` gained `ELF=` and `EXPECT_FIXED=1` |
| P6 ChronoCore | `qemu/chronocore.c` (channels, COMMIT, ACK, records, IRQ, fault-injection property); `firmware/startup.c` (48-entry vector table); `firmware/chronocore/cc_driver.S` (`cc_arm_pair`, `cc_commit`, `ChronoCore_IRQHandler`), `cc_driver.h`, `cc_app.c` (gate 2), `cc_p6test.c` (16 scenarios), `cc_fuzz.c`; `harness/cc_model.py` (independent model), `harness/cc_diff.py` (differential test), `harness/tests/p6_test.py`; `firmware/semihost.c` (`sh_puthex64`, `sh_putdec`) |
| P7 | `tools/demo.sh`, `docs/REPORT.md`, `docs/VIVA.md`, `docs/slides/WrapScope_slides.pptx` |
| All | `spec/INTERFACE.md` v1.2 (sections 9, 10), `docs/CHECKLIST.md` v1.1 (P4, P6, P7), `tools/verify_phase.sh` (p4, p6), `.gitattributes` (LF endings for WSL) |

## 2. Part A — `tools/verify_phase.sh` in a fresh clone
| Check | P1 | P2 | P3 | P4 | P5 | P6 |
|---|---|---|---|---|---|---|
| A1 self-check | PASS | PASS | PASS | PASS 16/16 | PASS 8/8 | PASS 20/20 |
| A2 sabotage → FAIL | PASS | PASS | PASS | PASS (repair keeps `ite hi`) | PASS | PASS (`fault-partial-commit=on`) |
| A3 `-Werror` | PASS | PASS | PASS | PASS | PASS | PASS |
| A4 fresh clone | PASS | PASS | PASS | PASS | PASS | PASS (QEMU build reused, same `chronocore.c` checked) |
| A5 repeatable | — | — | PASS | PASS (byte-identical patched ELF, identical campaign) | — | PASS (identical output twice) |
| A8 no destructive commands | PASS | PASS | PASS | PASS | PASS | PASS |

Evidence: `results/evidence-verify-p{1..6}-20261209-*.txt`. P1–P3 and P5 were re-verified
because P6 changed `startup.c` (vector table) and `semihost.c`, which moves every address.

## 3. Part B highlights
**P4** (`evidence-p4-test-*.txt`, `evidence-p4-wrapscope-patched-*.report.json`)
- WrapFix finds exactly one site in `wrapscope.elf`: `up32_b1_deadline`, rD=r0, rM=r1, rN=r3
  (now loaded by the preceding `ldr r3, [r3, #0]`), and `expired_bad` in `baseline.elf` — from
  the encodings, with no hard-coded address (the site moved from 0x270 to 0x43c when P6
  grew the vector table; WrapFix found it in both).
- Repair `4408 4298 bf8c → 1a18 4288 bf34`, 11 bits flipped; same size; diff confined to
  the 6 bytes of the site; input SHA-256 unchanged; 0 sites left in the output.
- Campaign, 3,586 cases each, 9.0 s each (`evidence-p4-{unpatched,patched}-*.meta.json`):
  unpatched 2,664 PASS / 398 FAIL_EARLY / 46 FAIL_HANG; patched 2,740 PASS / 326 FAIL_EARLY /
  42 FAIL_HANG. The whole difference is `up32_b1_deadline`: 76 FAIL (72 FAIL_EARLY + 4
  FAIL_HANG) → 0, and it now matches `up32_ok` on all 246 cases. The other 13 routines are
  identical case by case.
- Repaired baseline: run 2 (counter 0xFFFFFF00) = (500, 500) (`evidence-baseline-fixed-*.log`).

**P6** (`evidence-p6-*.txt`, `evidence-p6-cc-diff-*.json`)
- Gate 2: both records 0x00000001_000000F4, served at 0x00000001_00000108, service delay
  20 and 20, one handler entry, acked mask 3, STATUS 0 and IRQ 31 not pending afterwards.
- 16 scenario tests pass, including: busy channel → code 2 and the free channel does not
  start; bad mask / missing / busy order; durations 0, 1, 0x80000000, 0xFFFFFFFF; a deadline at
  exactly 2^64; records stable across three low-word wraps; per-channel ACK.
- Differential test (A10): 200 seeded scripts, 101,051 register operations, 27,076 reads
  compared with the independent Python model: 0 mismatches. Coverage in the same file
  (839 accepted commits, 11,372 rejected, 679 expiries of which 660 inside a big STEP,
  295 deadlines across a 2^32 boundary, 47 across 2^64).
- Regression on the ChronoCore QEMU: P5 gate 1, P1 baseline and the full P3 campaign PASS.

## 4. Independent checks (A10)
- **WrapFix is judged by WrapScope's oracle**, not by itself: the fix is accepted only because
  the independent oracle gives 0 FAIL on the patched binary.
- **ChronoCore has two implementations**: C in QEMU and Python in `harness/cc_model.py`,
  written from spec section 9 in a different style. On the first run the differential test
  found a real disagreement: if the test-only LOAD put the counter exactly on an armed
  deadline, the C model expired the channel on the next STEP (even STEP 0) and the Python
  model did not. The spec was ambiguous; v1.2 now says expiry happens only on a tick
  (LOAD is not a tick), the C model was fixed, and scenario T16 pins the rule down.
- Sabotage runs prove the tests can fail: P4 with a wrong condition code, P6 with a
  partial-commit fault injected into the device.

## 5. Known limits (not tested / not claimed)
- Tested on Ubuntu 24.04 only (same as P1–P5). `.gitattributes` forces LF line endings so the
  scripts also run in WSL when the repo is cloned on Windows.
- WrapFix handles one idiom (GCC 13.2.1, -O1, low registers). Other compilers/levels or a
  site needing more bytes need a trampoline patch (not built).
- The P6 counter moves only through the test clock (STEP); no real-time mode.
- The IRQ path is tested with one handler and one priority; nesting and tail-chaining with
  other interrupts are not tested.
- `fault-partial-commit` exists only for the sabotage test (default off).
- Teacher approval for ChronoCore (B5.0) is still pending in `docs/approvals.md`.

## 6. Viva points
See `docs/VIVA.md`.
