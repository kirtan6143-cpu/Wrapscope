# WrapScope: Detection, Binary Repair and Hardware Prevention of Counter-Rollover Faults in Cortex-M Firmware

RVCE · CS234AI (ADLD) Experiential Learning · Team 5 — Kirtan Muralidhara, Khushi N, Nabhanya Agarwal

> Every number in this report comes from a file in `results/`; the file is named next to the
> number. Before submission, re-run `tools/verify_phase.sh p1 … p6` and `tools/demo.sh` on the
> presenting laptop and update the file names if the numbers are quoted from the new logs.

---

## 1. Abstract

Firmware measures time with fixed-width counters that wrap from their maximum back to 0.
Code that compares absolute times (`now >= start + timeout`) works in the lab and fails after
long uptimes. We built a three-part tool chain on an emulated ARM Cortex-M3 (QEMU 8.2.2,
`mps2-an385`). **WrapScope** detects rollover faults by pushing counters to the edge of
rollover through GDB and judging every result with an independently written oracle: 3,586
cases run in about 9 s, every one of 7 seeded bug classes is caught with its expected failure
kind, and the 7 correct routines (C and hand-written Thumb-2) give 0 false alarms.
**WrapFix** finds the faulty absolute-deadline instruction idiom in a compiled ELF from its
Thumb-2 encodings and repairs it in place at the same size (3 halfwords, 11 bits); WrapScope
then shows the repaired routine going from 76 failing cases to 0 with every other routine
unchanged. **ChronoCore** is a proposed timer peripheral, modelled in C inside QEMU, to which
software gives durations instead of deadlines; it arms two channels with one all-or-none
commit from a single counter sample, keeps exact 64-bit expiry ticks until acknowledged and
raises an interrupt. An assembly interrupt handler measures a deliberate 20-tick service
delay exactly, and a second, independent model of the peripheral agrees with the QEMU model on
101,051 random register operations.

## 2. Problem and real failures

A W-bit counter holds values 0 … 2^W − 1; one tick after the maximum it reads 0. Correct
code measures **elapsed** time with modular subtraction, `(now − start) mod 2^W`, which is
right as long as the interval is shorter than 2^W ticks. Faulty code builds an **absolute
deadline** `start + timeout`, which loses its carry out of the top bit near the wrap, so the
deadline becomes a small number and the timeout fires at once (or never).

Real failures of this class:
- **Boeing 787** — FAA Airworthiness Directive 2015-09-07: a counter in the generator control
  units overflowed after 248 days of continuous power, which could cause loss of all AC power;
  operators were ordered to power-cycle the aircraft periodically.
- **Windows 95/98** — systems hung after 49.7 days of uptime, which is 2^32 milliseconds.

Our baseline reproduces the mechanism in two runs of the same firmware
(`results/evidence-baseline-20261209-225643.log`): with the counter starting at 0 both routines wait 500
ticks; with GDB setting it to 0xFFFFFF00 the buggy routine waits **0** ticks and the correct
one 500.

## 3. Background

- **Modular arithmetic.** Registers compute mod 2^32. If now = (start + e) mod 2^32 then
  (now − start) mod 2^32 = e for every e < 2^32. Addition has no such property for comparison:
  0xFFFFFF00 + 0x1F4 = 0x1_000000F4 is stored as 0x000000F4.
- **Two's complement and signedness.** The same bits compare differently as signed and
  unsigned; treating a timeout ≥ 2^31 as signed makes it negative (bug B3).
- **Flags.** `CMP a, b` computes a − b and sets N, Z, C, V. For unsigned comparisons C is
  NOT-borrow: C = 1 iff a ≥ b. HI = C ∧ ¬Z (a > b), CC/LO = ¬C (a < b).
- **Thumb-2 IT blocks.** `ite hi` makes the next instruction conditional on HI and the one
  after on the inverse (LS); the MOVs inside carry no condition bits of their own.
- **SysTick.** The Cortex-M system timer is a 24-bit *down*-counter, so elapsed time is
  (start − now) & 0xFFFFFF (bug B5 gets the direction wrong).
- **64-bit time from 32-bit halves.** Reading the high and low words with two loads can tear
  across a carry (bug B6) unless the hardware latches both halves.
- **Interrupts.** The NVIC pends a level-sensitive line while it is high; PRIMASK (`cpsid i`)
  masks it without losing the pending state; a handler must clear the source before return.

## 4. Related work and gap

- **Library idioms.** Linux `time_after()` / `time_before()` (include/linux/jiffies.h) compare
  jiffies by signed subtraction; FreeRTOS `xTaskCheckForTimeOut()` tracks tick-count overflows.
  These help only if developers use them; nothing checks a compiled binary for the mistake.
- **Timer hardware.** The RP2040 timer latches its 64-bit counter on a read of the low word and
  matches its four alarms against the low 32 bits; TI Tiva timers can be started together through
  GPTMSYNC. Neither combines all-or-none admission, one shared start sample and retained
  completion ticks.
- **Firmware testing and rehosting** (e.g. HALucinator, P2IM, Fuzzware) run firmware without the
  board to find crashes and memory bugs; they do not drive time to rollover with an oracle that
  knows the correct timeout behaviour.
- **Hotpatching for microcontrollers.** HERA (NDSS 2021) uses Cortex-M debug hardware to
  hotpatch real-time firmware; RapidPatch (USENIX Security 2022) runs patches in eBPF on
  embedded devices. They deliver patches written by developers; they do not find a rollover
  idiom in a binary or prove the repair against a timing oracle.

**Gap.** We did not find an open tool that does detection, binary repair and a hardware
alternative for rollover faults end to end and verifies each step against the same oracle.

## 5. Design

```
            Detect                     Repair                       Prevent
  case ─► WrapScope ─► oracle ─► verdict      ELF ─► WrapFix ─► ELF'      firmware ─► ChronoCore
          (QEMU+GDB)   (spec)                 find/patch   └─► WrapScope   durations   deadlines in HW
```

### 5.1 WrapScope
One QEMU session per campaign; a mailbox struct in firmware RAM; a GDB Python driver writes
each case, the firmware runs the routine with the exact loop of the spec, and GDB reads the
answer at a breakpoint. The oracle (`harness/oracle.py`) is written from the spec only and is
the only thing that decides expected values. Torn reads are produced with a one-shot breakpoint
between the two loads.

### 5.2 WrapFix
Input: an ARM ELF. The tool parses section headers and the symbol table with `struct`, walks
every function in `.text` (skipping literal pools via `$t`/`$d` mapping symbols) and matches

| | Faulty | Repaired |
|---|---|---|
| | `ldr rN, [..]` (now) | unchanged |
| | `add rD, rM` | `subs rD, rN, rD` |
| | `cmp rD, rN` | `cmp rD, rM` |
| | `ite hi` | `ite cc` |
| | `movhi rD,#0` / `movls rD,#1` | unchanged |

on the 16-bit encodings, then writes a **new** ELF with only those halfwords changed.
Correctness is not claimed by WrapFix: the patched ELF is re-run through the whole WrapScope
campaign.

### 5.3 ChronoCore
A memory-mapped peripheral at 0x40030000 on IRQ 31 with a 64-bit counter (two 32-bit words,
low-word carry into the high word), a snapshot latch, and two deadline channels.
Software writes **durations** (DELAY0/1) and one **COMMIT** mask; the peripheral validates
all selected channels, takes one counter sample S, computes each deadline S + d with a 33-bit
add, and arms them — or changes nothing and reports why (1 bad mask, 2 busy, 3 missing
duration). A channel becomes DONE on the tick where the counter reaches its deadline; its
expiry tick is kept in DONEn_HI:LO until ACK; the IRQ level is DONE0 OR DONE1. A test clock
(SEED/LOAD/STEP) moves the counter deterministically; a STEP crossing a deadline still records
the exact tick. Full contract: `spec/INTERFACE.md` §9.

## 6. Implementation

| Part | Language | Files |
|---|---|---|
| Firmware runner, routines, bugs | C + Thumb-2 assembly | `firmware/ws_main.c`, `routines/*.c`, `routines/*.S` |
| Harness, oracle, campaign | Python (+ GDB Python API) | `harness/wrapscope.py`, `gdb_driver.py`, `oracle.py`, `campaign.py` |
| WrapFix | Python (no third-party packages) | `harness/wrapfix.py` |
| ChronoCore device | C (QEMU 8.2.2 QOM device) | `qemu/chronocore.c`, `qemu/0001-*.patch`, `tools/build_qemu.sh` |
| ChronoCore driver + ISR | Thumb-2 assembly | `firmware/chronocore/cc_regs.S`, `cc_driver.S` |
| ChronoCore application/tests | embedded C | `cc_probe.c`, `cc_app.c`, `cc_p6test.c`, `cc_fuzz.c` |
| ChronoCore reference model | Python | `harness/cc_model.py`, `harness/cc_diff.py` |
| Verification | bash + Python | `tools/verify_phase.sh`, `harness/tests/p{2..6}_test.py`, `tools/demo.sh` |

Notable details:
- The vector table grew from 16 to 48 entries; `ChronoCore_IRQHandler` sits at index 47
  (16 + IRQ 31) and is a weak alias of `Default_Handler` in firmware that does not use it.
- `cc_arm_pair` is exactly `STR DELAY0; STR DELAY1; STR COMMIT; LDR STATUS`.
- The handler uses only the caller-saved registers the hardware already stacked (r0–r3, r12):
  SNAP the counter, copy each DONE record, ACK exactly what it copied, `DSB`, return.
- `fault-partial-commit` is a QEMU device property used only by the sabotage test.

## 7. Evaluation

### 7.1 Detection — full campaign (`results/evidence-p4-unpatched-20261209-225222.meta.json`)
3,586 cases in 9.0 s: 2,664 PASS, 398 FAIL_EARLY, 46 FAIL_HANG, 42 FAIL_LATE, 4 FAIL_TORN,
432 OUT_OF_CONTRACT, 0 ERROR (identical to Kirtan's 8 Dec run,
`results/evidence-campaign-20261208-084852.meta.json`).

| Routine | Bug | Cases | PASS | FAIL (kind) |
|---|---|---|---|---|
| `up32_ok`, `up32_ok_asm` | — | 246 each | 222 each | 0 |
| `up32_b1_deadline` | B1 absolute deadline | 246 | 146 | 72 EARLY + 4 HANG |
| `up32_b2_equality` | B2 equality | 246 | 180 | 42 HANG |
| `up32_b3_signed` | B3 signed half-range | 246 | 174 | 48 EARLY |
| `up32_b8_offbyone` | B8 off-by-one | 246 | 180 | 42 LATE |
| `up16_ok`, `up16_ok_asm` | — | 345 each | 297 each | 0 |
| `up16_b4_nomask` | B4 width mismatch | 345 | 247 | 50 EARLY |
| `down24_ok`, `down24_ok_asm` | — | 345 each | 297 each | 0 |
| `down24_b5_direction` | B5 direction | 345 | 69 | 228 EARLY |
| `read64_ok` | — | 20 | 20 | 0 |
| `read64_b6_torn` | B6 torn read | 20 | 16 | 4 TORN |

(Remaining cases per routine are OUT_OF_CONTRACT: timeouts the spec declares invalid.)

### 7.2 Repair (`results/evidence-p4-test-20261209-225221.txt`, `…report.json`, `…patched-20261209-225231.*`)

| | Before | After WrapFix |
|---|---|---|
| Halfwords at the site | `4408 4298 bf8c` | `1a18 4288 bf34` (11 bits) |
| File size | 20,716 B | 20,716 B; only the site's bytes differ |
| `up32_b1_deadline` FAIL | 76 | **0** (identical to `up32_ok` on all 246 cases) |
| Other 13 routines | — | identical observed results, case by case |
| Campaign totals | 2,664 PASS / 398 EARLY / 46 HANG | 2,740 PASS / 326 EARLY / 42 HANG |
| P1 baseline, counter 0xFFFFFF00 | (0, 500) | (500, 500) (`evidence-baseline-fixed-20261209-225240.log`) |

Sabotage: keeping `ite hi` leaves 201 FAIL in the "repaired" routine and the test fails
(`evidence-p4-sabotage-20261209-225221.txt`).

### 7.3 Prevention (`results/evidence-p6-20261209-225351.txt`)
Gate 2 (seed 0x00000000_FFFFFF00, both channels 500 ticks, interrupts masked for 520 ticks):

| Quantity | Value |
|---|---|
| Commit result / armed mask | 0 / 3 |
| IRQ 31 pending while masked | 1 (handler entries 0) |
| Records ch0, ch1 | 0x00000001_000000F4, 0x00000001_000000F4 |
| Served at (SNAP in handler) | 0x00000001_00000108 |
| Service delay ch0, ch1 | 20, 20 |
| Handler entries / acked mask / STATUS after / IRQ pending after | 1 / 3 / 0 / 0 |
| Timeline | armed +0, pending +500, served +520 |

16 scenario tests pass (validation order, busy-channel rejection without partial start,
equal/unequal expiry, durations 0, 1, 2^31, 2^32 − 1, deadline at exactly 2^64, records stable
across three low-word wraps, per-channel ACK, IRQ level, expiry only on a tick).
Differential test (`results/evidence-p6-cc-diff-20261209-225339.json`): 200 scripts, 101,051
operations, 27,076 reads compared, **0 mismatches**; coverage 839 accepted and 11,372 rejected
commits, 679 expiries (660 inside one STEP), 295 deadlines across a 2^32 boundary, 47 across
2^64. With the partial-commit fault injected, 4 of 20 checks fail
(`evidence-p6-sabotage-20261209-225337.txt`).

### 7.4 Engineering checks
All six phases pass `tools/verify_phase.sh` in a fresh clone — clean build with `-Werror`,
sabotage makes each test fail, repeated runs identical, no destructive commands
(`results/evidence-verify-p{1..6}-20261209-*.txt`). Tool time, not hardware time, is reported:
QEMU is not cycle-accurate.

## 8. ADLD syllabus mapping
*(Align the left column with the unit names of the current CS234AI syllabus before submission.)*

| Topic | Where it appears in the project |
|---|---|
| Number systems, two's complement, overflow | rollover itself; B3 signed bug; modular-arithmetic proof |
| Adders and carry propagation | ChronoCore 33-bit low-word add with carry into the high word; `add` losing the carry in B1 |
| Comparators and status flags | `cmp` + C/Z flags; why HI→CC fixes the compare |
| Registers, latches, atomic capture | SNAP latch; sticky DONE records; torn read (B6) vs latched read |
| Finite state machines | channel FSM IDLE → ARMED → DONE → IDLE; all-or-none COMMIT guard |
| Counters (up/down, width) | 16/24/32/64-bit counters; SysTick down-counter (B5); width mismatch (B4) |
| Memory-mapped I/O and buses | ChronoCore register map; 32-bit-only access; LDR/STR from assembly |
| Interrupts and the NVIC | vector 47, ISER/ISPR, PRIMASK, level-sensitive line, ACK before return |
| ARM Thumb-2 ISA and encodings | instruction encodings matched and rewritten by WrapFix; hand-written routines and ISR |
| Embedded C and toolchain | startup code, linker script, semihosting, `-O1` code generation |
| Verification methodology | independent oracles, differential testing, sabotage (mutation) tests |

## 9. Limitations
- Bugs are seeded (written by us to represent real bug classes); no third-party firmware yet.
- WrapFix repairs one idiom from one compiler at one optimisation level, with low registers;
  others need a trampoline patch.
- QEMU is not cycle-accurate; we report instruction-level behaviour and tool time.
- ChronoCore is a virtual prototype, not silicon; its counter moves only through the test clock;
  two channels only; interrupt nesting with other sources untested.
- Tested on Ubuntu 24.04; WSL/macOS commands reviewed but not run.
- Teacher approval for ChronoCore as the architecture contribution is pending.

## 10. Conclusion and references
The same rollover fault was **detected** in compiled firmware by an oracle-judged campaign,
**repaired** in the binary by changing 11 bits and re-verified by that campaign, and
**prevented by design** with a peripheral whose interface makes the faulty computation
impossible to write. Each step is reproducible from a fresh clone with one command and is
backed by a sabotage test that proves the check can fail.

References
1. FAA, Airworthiness Directive 2015-09-07, The Boeing Company Airplanes (787), 2015.
2. Microsoft, "Computer hangs after 49.7 days" (Windows 95/98), Knowledge Base article 216641.
3. ARM, *ARMv7-M Architecture Reference Manual* (Thumb-2 encodings, IT, NVIC, SysTick).
4. Raspberry Pi Ltd, *RP2040 Datasheet*, section "Timer".
5. Texas Instruments, *TM4C123GH6PM Microcontroller Datasheet*, General-Purpose Timers (GPTMSYNC).
6. Linux kernel, `include/linux/jiffies.h` (`time_after`, `time_before`).
7. FreeRTOS kernel, `tasks.c` (`vTaskSetTimeOutState`, `xTaskCheckForTimeOut`).
8. C. Niesler, S. Surminski, L. Davi, "HERA: Hotpatching of Embedded Real-time Applications", NDSS 2021, doi:10.14722/ndss.2021.24159.
9. Y. He et al., "RapidPatch: Firmware Hotpatching for Real-Time Embedded Devices", USENIX Security 2022, pp. 2225–2242.
10. A. Clements et al., "HALucinator: Firmware Re-hosting Through Abstraction Layer Emulation", USENIX Security 2020.
11. B. Feng, A. Mera, L. Lu, "P2IM: Scalable and Hardware-independent Firmware Testing via Automatic Peripheral Interface Modeling", USENIX Security 2020.
12. T. Scharnowski et al., "Fuzzware: Using Precise MMIO Modeling for Effective Firmware Fuzzing", USENIX Security 2022.
13. QEMU 8.2.2 source, `hw/arm/mps2.c`, `hw/intc/armv7m_nvic.c`.
