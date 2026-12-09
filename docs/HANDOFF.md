# WrapScope — Team Handoff Guide

**Project:** WrapScope: Detection, Binary Repair and Hardware Prevention of Counter-Rollover Faults in Cortex-M Firmware
**Course:** RVCE CS234AI (ADLD) Experiential Learning · Team 5 · Kirtan Muralidhara, Khushi N, Nabhanya Agarwal
**Demo story:** Detect → Repair → Prevent

> **Status (9 Dec 2026):** P4, P6 and P7 are built and pass `tools/verify_phase.sh`; see
> `docs/REPORT_P4_P6.md` for evidence and `docs/VIVA.md` for the viva crib sheet covering
> the whole project. The task text below is kept as the original brief.

This guide is for the teammates who build the second half. Everything in Part 1 is
already built and verified; Part 2 gives each remaining task with exact files, rules,
hints and the pass test you must reach.

---

## Part 0 — The idea in one minute

Every microcontroller counts time in a fixed-width counter. When it reaches its maximum it
wraps to 0 (0xFFFFFFFF → 0x00000000). Firmware that compares times the wrong way works in
the lab and fails after days of uptime: the FAA ordered Boeing 787s to be power-cycled
because a counter in the generator control units overflowed after 248 days, and Windows
95/98 hung after 49.7 days (2^32 ms).

- **Detect (WrapScope, done):** run the firmware on an emulated ARM Cortex-M3 (QEMU), push
  the counter to the edge of rollover with GDB, and judge every result with an independent
  oracle.
- **Repair (WrapFix, P4):** find the faulty instruction pattern in the compiled binary and
  patch it in place, then prove the fix with WrapScope.
- **Prevent (ChronoCore, P5 done / P6 to do):** a new timer peripheral where software gives
  *durations*, never wrapping absolute deadlines. Modelled in C inside QEMU (virtual
  prototyping — industry practice before real silicon).

---

## Part 1 — What is already built (Kirtan's 50%)

| Phase | What | Evidence |
|---|---|---|
| P1 | Toolchain + reproducible baseline: buggy timeout waits 0 ticks instead of 500 when the counter starts at 0xFFFFFF00 | `harness/run_baseline.sh` → `RESULT: PASS` |
| P2 | Automation core: mailbox in firmware RAM, GDB driver, launcher, oracle judging, logs | `harness/tests/p2_test.py` → 12/12 |
| P3 | Bug library (B1–B6, B8), 3 assembly twins, 3,586-case campaign, results table | `harness/tests/p3_test.py` → 35/35 |
| P5 | ChronoCore skeleton in QEMU 8.2.2: ID register, 64-bit counter with carry, snapshot latch, test clock | `harness/tests/p5_test.py` |
| Oracle | Written independently from the spec; cross-checked on 20,000 random cases | `harness/test_oracle.py` |

### Setup (Ubuntu / WSL)
```
sudo apt-get update
sudo apt-get install -y qemu-system-arm gcc-arm-none-eabi gdb-multiarch make python3 git \
     ninja-build libglib2.0-dev libpixman-1-dev libfdt-dev flex bison python3-venv \
     python3-distlib python3-setuptools pkg-config
git config user.name "Your Name"; git config user.email "you@example.com"
```
macOS: `brew install qemu make coreutils ninja glib pixman dtc pkg-config meson` and
`brew install --cask gcc-arm-embedded`; run Python/GDB scripts with `GDB=arm-none-eabi-gdb`.

### Prove everything works on YOUR laptop first
```
./tools/verify_phase.sh p1      # expect: ALL AUTOMATED CHECKS PASS
./tools/verify_phase.sh p2
./tools/verify_phase.sh p3
./tools/build_qemu.sh           # builds qemu/build/qemu-system-arm (10-40 min, ~1-2 GB)
python3 harness/tests/p5_test.py
```

### Repository map
```
spec/INTERFACE.md        the contract every part builds against (v1.1)
spec/routines.json       routine table: single source of truth (firmware + harness)
firmware/                startup, linker script, semihosting, mailbox, runner
firmware/routines/       timeout_c.c (C routines), timeout_asm.S, read64.S (Thumb-2)
firmware/chronocore/     cc_regs.S (LDR/STR to ChronoCore), cc_probe.c (P5 gate)
harness/wrapscope.py     launcher: runs cases, asks the oracle, writes logs
harness/gdb_driver.py    runs inside GDB: mailbox read/write, tick injection
harness/oracle.py        independent reference (written from the spec only)
harness/campaign.py      deterministic campaign; harness/summarize.py results table
harness/tests/           p2_test.py, p3_test.py, p5_test.py (acceptance tests)
qemu/chronocore.c        ChronoCore device model; 0001-*.patch wires it into mps2-an385
tools/verify_phase.sh    automated Definition-of-Done checks (fresh clone)
tools/build_qemu.sh      pinned QEMU 8.2.2 + ChronoCore build
docs/CHECKLIST.md        Definition of Done (Part A all phases, Part B per phase)
results/                 logs (git-ignored; add chosen evidence with git add -f)
```

### How a test case flows (know this for the viva)
1. `wrapscope.py` turns a case into mailbox words and starts QEMU paused with a GDB server.
2. `gdb_driver.py` (inside GDB) waits at `ws_ready`, checks magic/version/layout, then for
   each case writes `routine_id..inject`, bumps `seq` last, and continues.
3. The firmware sees `seq != ack`, runs the routine with the exact loop of spec §2, writes
   `status`/`fired_after`, sets `ack = seq`, calls `ws_case_done()` → GDB breakpoint.
4. For read64 cases with `inject`, a one-shot breakpoint at `<routine>_inject` lets the
   driver add one tick between the two 32-bit loads.
5. `wrapscope.py` asks **only the oracle** for the expected answer and verdict, and writes
   `.jsonl` (spec §8), `.meta.json`, `.raw.jsonl`, `.job.json` — never overwriting anything.

### Campaign result (from `results/…summary.md`)
3,586 cases in about 9 s. All 7 correct routines (4 C, 3 assembly): **0 false alarms**.
Every bug caught: B1 FAIL_EARLY (and some FAIL_HANG), B2 FAIL_HANG, B3 FAIL_EARLY,
B4 FAIL_EARLY, B5 FAIL_EARLY, B6 FAIL_TORN, B8 FAIL_LATE. Assembly twins identical to C on
every case. Always quote numbers from the log of your own final run.

---

## Part 2 — Rules for the remaining work

1. **Checklist first.** A phase is done only when `docs/CHECKLIST.md` Part A and its Part B
   items pass. Add your phase to `tools/verify_phase.sh` (copy the p2/p3 blocks) with an
   A1 positive test and an A2 sabotage test that must FAIL.
2. **Never delete or overwrite.** Scripts write new files. No `rm`, `git reset`, `git clean`.
3. **Spec is the contract.** If you change an interface, edit `spec/INTERFACE.md` and bump
   the version.
4. **Numbers only from logs.** Targets are labelled as targets.
5. **Commit after each PASS.** Small commits with clear messages.
6. **Everyone can explain everything.** Practise explaining each other's part.

---

## Part 3 — Task P4: WrapFix (binary repair)  · owner: Teammate 1

**Goal:** a tool that finds the B1 faulty pattern in a compiled ELF **by itself**, rewrites
it in place at the same size, writes a **new** ELF, and proves the fix with WrapScope.

### What you start from (verified)
`up32_b1_deadline` in `firmware/build/wrapscope.elf` compiles (GCC 13.2.1, -O1) to:
```
ldr  r3, [pc, #12]   4b03     ; &ws_counter
ldr  r3, [r3, #0]    681b     ; now
add  r0, r1          4408     ; start + timeout       <- wraps!
cmp  r0, r3          4298     ; deadline vs now
ite  hi              bf8c
movhi r0, #0         2000
movls r0, #1         2001
bx   lr              4770
```
The fixed version (`up32_ok`) is `subs r0, r3, r0` (1a18), `cmp r0, r1` (4288), `ite cc` (bf34).
Rewriting those 3 halfwords fixed the bug (11 bits flipped). Your tool must do this
automatically, not with hard-coded addresses.

### Steps
1. `harness/wrapfix.py find ELF` — disassemble (`arm-none-eabi-objdump -d`) and search every
   function for the 5-instruction idiom: `add rD, rM` / `cmp rD, rN` / `ite hi` /
   `movhi rD,#0` / `movls rD,#1`, where rN was just loaded as "now". Print function name,
   address and registers. Use the encodings, not only text:
   - 16-bit ADD (register, T2): `0100 0100 D Rm Rdn` (bits: 01000100 D mmmm ddd)
   - 16-bit SUBS (register, T1): `0001101 Rm Rn Rd`
   - 16-bit CMP (register, T1): `0100001010 Rm Rn`
   - IT: `10111111 firstcond mask`; `ite hi` = 0xBF8C, `ite cc` = 0xBF34
2. `harness/wrapfix.py patch ELF OUT` — build the replacement halfwords from the registers
   you found: `subs rD, rN, rD`, `cmp rD, rM`, `ite cc` (the two IT-block MOVs stay the same:
   their conditions come from the IT instruction). Convert the instruction address to a
   file offset using the ELF section header of `.text` (`sh_addr`, `sh_offset`; parse with
   Python `struct` or read `arm-none-eabi-readelf -S`). Write a new file; never touch the input.
3. Report: function, address, old → new halfwords, and the number of bits flipped.
4. `harness/tests/p4_test.py`:
   - finds exactly 1 site in `wrapscope.elf` (the B1 routine) and 0 in `up32_ok`;
   - patched ELF: same size; byte diff confined to those 3 halfwords;
   - runs the P3 campaign on the patched ELF: `up32_b1_deadline` now **0 FAIL**, every other
     routine's observed results identical to the unpatched run;
   - sabotage (A2): patch with a wrong condition (e.g. `ite hi` kept) → test must FAIL.
5. Add `p4` to `tools/verify_phase.sh`; tick `docs/CHECKLIST.md` (add a P4 section).

### Viva points
- Why ADD→SUBS fixes it: modular subtraction gives true elapsed time across a wrap.
- Why HI→CC: after `cmp elapsed, timeout`, carry clear (CC/LO) means unsigned less-than.
- Why the patch is the same size: all three are 16-bit Thumb encodings.
- Limits: one idiom, one compiler setting; other patterns need a redirect (trampoline) patch.

---

## Part 4 — Task P6: ChronoCore channels + interrupt  · owner: Teammate 2

**Goal:** finish the peripheral so firmware can arm two timeouts with **durations** in one
commit and handle the expiries in a real interrupt handler. Gate 2: the handler
acknowledges both completions after a deliberate 20-tick service delay and computes
service delay = 20 for each channel.

### What exists (P5, verified)
`qemu/chronocore.c`: ID (0x31524843), 64-bit counter (low word carry into high word),
SNAP / SNAP_LO / SNAP_HI latch, test clock SEED_LO / SEED_HI / LOAD / STEP. Base
0x40030000, IRQ line 31 (checked free in `hw/arm/mps2.c`). `firmware/chronocore/cc_regs.S`
has `cc_read`, `cc_write`, `cc_read_id`.

### Specification to implement (register map unchanged)
- `DELAY0` (0x20) / `DELAY1` (0x30): write a 32-bit duration; marks that channel *staged*.
- `COMMIT` (0x08): write a channel mask in bits [1:0]. **All-or-none:** accept only if the
  mask is 1, 2 or 3, every selected channel is IDLE, and every selected channel is staged.
  Otherwise reject and change nothing. Result code in `STATUS[9:8]`: 0 ok, 1 bad mask,
  2 busy channel, 3 missing duration (check in that order).
- On accept: take **one** counter sample S for all selected channels; deadline = S + d
  (33-bit add on the low word, carry into the high word); channel → ARMED; staged bit cleared.
  Duration 0 → DONE immediately with expiry tick S.
- Expiry: when the counter reaches the deadline, set DONE (sticky) and store the expiry tick
  in `DONEn_LO/HI`. Keep it stable until acknowledged, even if the counter rolls over.
- `ACK` (0x0C): write-1-to-clear per channel; only a DONE channel goes back to IDLE.
- IRQ: level = DONE0 OR DONE1; recompute after every change (`qemu_set_irq`).
- `STATUS`: [1:0] armed mask, [3:2] done mask, [5:4] staged mask, [9:8] last commit result.
- Test clock: `STEP n` must advance through expiry, so a deadline crossed inside a big step
  still records the exact expiry tick (compute `remaining = deadline - now` per channel,
  64-bit, before adding). In P6 the counter moves **only** through STEP (deterministic tests);
  a real-time clock mode is optional stretch.

### Firmware to write
- `firmware/startup.c`: the vector table has only 16 entries. Extend it to 48 (16 system +
  32 IRQs) and put `ChronoCore_IRQHandler` at index 16 + 31 = 47.
- Enable the IRQ in the NVIC: set bit 31 of `NVIC_ISER0` at 0xE000E100.
- `firmware/chronocore/cc_driver.S` (Thumb-2): `cc_arm_pair(d0, d1)` = two STRs to DELAY0/1,
  one STR to COMMIT, read STATUS, return the result code.
- `ChronoCore_IRQHandler` in assembly: read the done mask, copy each completed
  `{lo, hi}` to RAM, then ACK only the channels it copied.
- `firmware/chronocore/cc_app.c` (embedded C): seed 0x00000000_FFFFFF00, arm 500/500,
  mask interrupts (`cpsid i`), STEP 500 (both DONE, IRQ pending), STEP 20 more, unmask
  (`cpsie i`); in the handler read the counter (SNAP) and compute
  `service_delay = now - expiry` → must print 20 for both channels.

### Pass tests (`harness/tests/p6_test.py`)
- Gate 2 scenario above: both records = 0x00000001_000000F4, both delays = 20, IRQ cleared
  after both ACKs.
- One channel still DONE (not acked) → a two-channel COMMIT is rejected (code 2) and the
  free channel does **not** start.
- Equal durations expire on the same step; unequal durations expire exactly their
  difference apart.
- Durations 0, 1, 0x80000000, 0xFFFFFFFF and a full 64-bit wrap behave as specified.
- Regression: `p5_test.py` and the P3 campaign still PASS.
- Sabotage (A2): break one rule (e.g. allow a partial commit) → test must FAIL.

### Viva points
- Why durations remove the bug class: software never builds a wrapping absolute deadline;
  the hardware adder handles the carry.
- What is atomic in COMMIT: validation, one shared counter sample, all selected channels.
- Why the stored expiry tick matters: it lets firmware measure interrupt service delay.
- Why a 64-bit record can be read with two LDRs safely: DONE keeps it stable until ACK.
- What is new vs prior art: RP2040 already latches its 64-bit timer and matches alarms on
  the low word; TI timers can start together (GPTMSYNC). Our claim is the combination:
  all-or-none admission + shared start sample + independently retained completions.

---

## Part 5 — Task P7: demo, report, slides  · owners: both

### 5-minute demo
| Time | Show | Command |
|---|---|---|
| 0:00–0:40 | Boeing 787 FAA AD 2015-09-07 + Windows 49.7 days | slide |
| 0:40–1:40 | **Detect:** baseline 0 vs 500; then the campaign table | `./harness/run_baseline.sh`, `python3 harness/campaign.py` |
| 1:40–2:40 | Disassembly: add → lost carry → cmp → HI | `make -C firmware disasm-baseline` |
| 2:40–3:30 | **Repair:** WrapFix finds and patches, campaign shows B1 now 0 FAIL | `python3 harness/wrapfix.py …` |
| 3:30–4:30 | **Prevent:** ChronoCore probe + gate-2 scenario (armed 0, pending 500, served 520) | `qemu/build/qemu-system-arm … cc_app.elf` |
| 4:30–5:00 | Results + limits | slide |

### Report outline
1. Abstract  2. Problem and real failures  3. Background: counters, modular arithmetic,
two's complement, flags, SysTick  4. Related work and gap (Linux `time_after`, FreeRTOS,
RP2040 timer, TI GPTMSYNC, firmware fuzzers, hotpatching research)  5. Design: WrapScope,
WrapFix, ChronoCore  6. Implementation  7. Evaluation (tables generated from logs)
8. ADLD syllabus mapping  9. Limitations  10. Conclusion and references.

### Honest claims
- Say "we did not find an open tool that does this end to end", never "world first".
- Bugs are **seeded** (written by us to represent real bug classes).
- QEMU is not cycle-accurate: report instruction counts and tool time, not hardware cycles.
- ChronoCore is a virtual prototype, not silicon.

---

## Part 6 — Viva crib sheet (Kirtan's part)

- **Why does `(now - start)` survive a wrap?** Registers compute modulo 2^n:
  now = (start + e) mod 2^n ⇒ (now − start) mod 2^n = e, for e < 2^n.
- **Why does `now >= start + timeout` fail?** `start + timeout` loses its carry out of bit 31
  and becomes small, so the unsigned compare is true at once.
- **Why the oracle is separate:** two independent implementations; disagreement exposes a bug.
- **Why one QEMU session:** speed (3,586 cases in ~9 s) and determinism.
- **How a torn read is reproduced:** one-shot breakpoint between the two loads, harness adds
  one tick, the old high word combines with the new low word.
- **SysTick:** 24-bit down-counter ⇒ elapsed = (start − now) & 0xFFFFFF.
- **ChronoCore carry:** low-word add produces a 33-bit result; bit 32 increments the high word
  (shown live: 0x00000000_FFFFFF00 + 500 = 0x00000001_000000F4).
