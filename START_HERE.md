# START HERE — WrapScope team guide

Welcome! Kirtan has built the first half (P1, P2, P3, P5). This page tells you exactly
where to start. Read it top to bottom once.

## 1. Get the code (once)
```bash
git clone https://github.com/kirtan6143-cpu/wrapscope.git
cd wrapscope
git config user.name  "Your Name"
git config user.email "your-github-email"
```

## 2. Install the tools (once, Ubuntu / WSL)
```bash
sudo apt-get update
sudo apt-get install -y qemu-system-arm gcc-arm-none-eabi gdb-multiarch make python3 git \
     ninja-build libglib2.0-dev libpixman-1-dev libfdt-dev flex bison python3-venv \
     python3-distlib python3-setuptools pkg-config
```
(Mac: see `README.md`.)

## 3. Check everything works on YOUR laptop
```bash
./tools/verify_phase.sh p1     # must end with: ALL AUTOMATED CHECKS PASS
./tools/verify_phase.sh p2
./tools/verify_phase.sh p3
./tools/build_qemu.sh          # builds the QEMU with ChronoCore (10-40 min, ~1-2 GB)
python3 harness/tests/p5_test.py
```
If any of these fail, stop and tell Kirtan before changing anything.

## 4. Read, in this order
1. `docs/HANDOFF.md` — the full handoff guide (what is built, how it works, your task)
2. `docs/CHECKLIST.md` — the rules for when a phase counts as "done"
3. `spec/INTERFACE.md` — the contract every part follows

## 5. Status of the second half (done, 9 Dec 2026)
| Task | What | Check | Read |
|---|---|---|---|
| **P4 WrapFix** | Find the faulty instructions in the compiled binary, patch them, re-verify | `./tools/verify_phase.sh p4` | HANDOFF Part 3, spec §10 |
| **P6 ChronoCore channels** | Two timers, all-or-none commit, interrupt, assembly handler | `./tools/build_qemu.sh` then `./tools/verify_phase.sh p6` | HANDOFF Part 4, spec §9 |
| **P7 Demo + report** | 5-minute demo, report, slides | `./tools/demo.sh` | `docs/REPORT.md`, `docs/slides/`, `docs/VIVA.md` |

Phase report: `docs/REPORT_P4_P6.md`. Before the viva, every member should run
`./tools/demo.sh` on their own laptop and practise `docs/VIVA.md`.

## 6. How to work with Git (every time)
```bash
git pull                              # get the latest work first
git checkout -b p4-wrapfix            # your own branch (use p6-chronocore for P6)
# ... make changes, run your phase test ...
git add -A
git commit -m "P4: short description of what you did"
git push -u origin p4-wrapfix         # then open a Pull Request on GitHub
```

## 7. Rules (please follow)
- **Never delete or overwrite files**; no `rm`, `git reset --hard` or `git clean`.
- A phase is done only when its test prints **RESULT: PASS** and the sabotage test **FAILs**.
- Every number in the report must come from a log in `results/`.
- If you change an interface, update `spec/INTERFACE.md` and bump its version.
- Commit small and often, with clear messages.
- Everyone must be able to explain every part in the viva; practise explaining each other's work.
