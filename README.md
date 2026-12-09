# WrapScope

**Detection, Binary Repair and Hardware Prevention of Counter-Rollover Faults in Cortex-M Firmware**
RVCE · CS234AI (ADLD) Experiential Learning · Team 5

Demo story: **Detect → Repair → Prevent**
- **Detect (WrapScope):** run firmware on an emulated ARM Cortex-M3, push timer counters to the edge of rollover with GDB, compare against an independent oracle.
- **Repair (WrapFix):** find a faulty Thumb-2 instruction pattern in the compiled binary, patch it in place, re-verify.
- **Prevent (ChronoCore):** a proposed timer peripheral, modelled in C inside QEMU (pending teacher approval).

## Status
| Phase | What | Owner | State |
|---|---|---|---|
| P1 | Toolchain + reproducible baseline (0 vs 500 ticks) | Kirtan | **PASS** (`verify_phase.sh p1`) |
| P2 | Mailbox + GDB harness + oracle judging | Kirtan | **PASS** 12/12 (`verify_phase.sh p2`) |
| P3 | Bug library B1–B6, B8 + assembly twins + 3,586-case campaign | Kirtan | **PASS** 35/35 (`verify_phase.sh p3`) |
| P4 | WrapFix: find + patch + re-verify | Teammate 1 | to do — see `docs/HANDOFF.md` Part 3 |
| P5 | ChronoCore skeleton in QEMU 8.2.2 (gate 1) | Kirtan | **PASS** 8/8 technical; teacher approval PENDING |
| P6 | ChronoCore channels + IRQ + assembly handler (gate 2) | Teammate 2 | to do — `docs/HANDOFF.md` Part 4 |
| P7 | Demo, report, slides | Both | to do — `docs/HANDOFF.md` Part 5 |

**Teammates: start with [`START_HERE.md`](START_HERE.md)**, then `docs/HANDOFF.md`. Definition of Done: **`docs/CHECKLIST.md`**.

## Setup (Ubuntu / WSL)
```
sudo apt-get update
sudo apt-get install -y qemu-system-arm gcc-arm-none-eabi gdb-multiarch make python3 git
```
macOS: `brew install qemu make coreutils` and `brew install --cask gcc-arm-embedded`, then run scripts with `GDB=arm-none-eabi-gdb`.

## P1: reproduce the baseline
```
./harness/run_baseline.sh
```
The script checks the result itself, prints `RESULT: PASS` or `RESULT: FAIL`, and exits 0 or 1. Expected: run 1 (counter starts at 0) both routines wait 0x1F4 (500) ticks; run 2 (GDB sets the counter to 0xFFFFFF00) the buggy routine waits **0x0** ticks and the correct one 0x1F4. A new log is written to `results/` each run.

## More commands
```
./tools/verify_phase.sh p2          # automated checks in a fresh clone (p1, p2, p3, p5)
python3 harness/campaign.py           # full campaign + results table
./tools/build_qemu.sh                 # QEMU 8.2.2 + ChronoCore -> qemu/build/qemu-system-arm
python3 harness/tests/p5_test.py      # ChronoCore gate 1
```

## Layout
```
firmware/   startup.c link.ld semihost.c/.h baseline.c Makefile
harness/    run_baseline.sh  (P2+: wrapscope.py, oracle.py, ...)
spec/       INTERFACE.md  -- the contract every part builds against
results/    logs (never overwritten)
docs/       prompts and notes
```

## Rules for this repo
- `spec/INTERFACE.md` is the contract. Change it on purpose, bump the version.
- Results only come from logs in `results/`; targets are labelled as targets.
- No script deletes files; new outputs always go to new files.
