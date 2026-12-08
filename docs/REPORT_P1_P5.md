# Phase report — Kirtan's 50% (P1, P2, P3, P5)

All numbers below come from files in `results/` named `evidence-*` and `baseline-*`,
produced on 8 Dec 2026 with arm-none-eabi-gcc 13.2.1, QEMU 8.2.2, GDB 15.1, Ubuntu 24.04.

## 1. What was built
| Phase | Files |
|---|---|
| P1 | `firmware/startup.c`, `link.ld`, `semihost.c/.h`, `baseline.c`, `Makefile`; `harness/run_baseline.sh` |
| P2 | `firmware/ws_mailbox.h`, `ws_main.c`, `ws_routines.h`; `tools/gen_routines.py`; `spec/routines.json`; `harness/gdb_driver.py`, `harness/wrapscope.py`; `harness/tests/p2_test.py` |
| P3 | `firmware/routines/timeout_c.c`, `timeout_asm.S`, `read64.S`; `harness/campaign.py`, `harness/summarize.py`; `harness/tests/p3_test.py` |
| P5 | `qemu/chronocore.c`, `qemu/0001-mps2-an385-add-chronocore.patch`, `tools/build_qemu.sh`; `firmware/chronocore/cc_regs.S`, `cc_probe.c`; `harness/tests/p5_test.py`; `docs/approvals.md` |
| All | `spec/INTERFACE.md` v1.1, `docs/CHECKLIST.md`, `tools/verify_phase.sh`, `docs/HANDOFF.md` |
| Oracle | `harness/oracle.py`, `harness/test_oracle.py` — written independently from the spec |

## 2. Part A (every phase) — `tools/verify_phase.sh` in a fresh clone
| Check | P1 | P2 | P3 | P5 |
|---|---|---|---|---|
| A1 self-check | PASS | PASS 12/12 | PASS 35/35 | PASS 8/8 technical |
| A2 sabotage makes the test FAIL | PASS (ORIGIN=0) | PASS (wrong expectation) | PASS (buggy routine declared correct) | PASS (stock QEMU, no ChronoCore) |
| A3 zero warnings (`-Werror`) | PASS | PASS | PASS | PASS |
| A4 fresh clone | PASS | PASS | PASS | PASS (QEMU build reused; `build_qemu.sh` itself run from scratch: 231 s, 199 MB source + 316 MB build) |
| A5 repeatable | PASS | PASS | PASS (two full campaigns identical) | PASS |
| A8 no destructive commands | PASS | PASS | PASS | PASS |

Evidence: `results/evidence-verify-p{1,2,3,5}-*.txt`.

## 3. Part B highlights
- **P1:** run 1 (counter 0) = (500, 500); run 2 (counter 0xFFFFFF00) = (0, 500). `expired_bad` compiles to `add r0,r1 / cmp r0,r3 / ite hi`.
- **P2:** mailbox layout checked twice (C `_Static_assert` at build time, GDB offsets at run time); spec examples E1, E2, E3, E6 pass through the real firmware; unknown routine → `ERROR_BAD_ROUTINE`; frozen firmware → `ERROR_NO_ANSWER` after 3 s; wrong firmware refused; two runs identical.
- **P3:** 3,586 cases in 9.4 s (`results/evidence-campaign-*.meta.json`): 2,664 PASS, 398 FAIL_EARLY, 46 FAIL_HANG, 42 FAIL_LATE, 4 FAIL_TORN, 432 OUT_OF_CONTRACT, 0 ERROR. Correct routines (C and assembly): 0 FAIL. Every seeded bug caught with its expected failure kind and also passes ordinary cases. Assembly twins identical to C on every case. Correct routines give the same result at every origin.
- **P5:** QEMU pinned to v8.2.2 (commit 11aa0b1f…), subprojects pinned to the commits in QEMU's own `.wrap` files. ChronoCore at 0x40030000 (inside the AN385 "RESERVED 4" hole) on IRQ 31 (unused). Guest `LDR` reads ID 0x31524843; counter carry 0x00000000_FFFFFF00 + 500 = 0x00000001_000000F4; snapshot latch holds; undefined offset reads 0 with a logged guest error; P1 and the full P3 campaign still pass on the patched QEMU.

## 4. Independent checks (A10)
- Oracle written independently from the spec only; checked against a separate brute-force simulator on 20,000 random cases (0 mismatches).
- Assembly twins vs C routines: identical on all 936 shared cases.
- P2 re-derives every verdict from the log with the oracle.

## 5. Known limits (not tested / not claimed)
- Tested on Ubuntu 24.04 only. WSL and macOS commands were reviewed line by line but not run; the Arm macOS GDB must have Python support for `gdb_driver.py`.
- Bugs are seeded (written by us to represent real bug classes); no third-party code tested yet.
- QEMU is not cycle-accurate; times reported are tool wall-clock times.
- ChronoCore P5 has no deadline channels or interrupt yet (P6). Its counter moves only through the test clock (STEP).
- `build_qemu.sh` fetches QEMU and subprojects from GitHub mirrors (official tarball host was not reachable in the build environment); integrity is by pinned git commit hashes.
- Teacher approval for ChronoCore (B5.0) is still pending.
- The first P1 log (`results/baseline-20261208-080956.log`) predates a logging fix and is missing run 1; kept for honesty, superseded by later logs.

## 6. Viva points for this part
See `docs/HANDOFF.md` Part 6.
