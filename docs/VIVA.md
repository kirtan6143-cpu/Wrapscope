# Viva crib sheet — whole project

Everyone should be able to answer every line. Kirtan's part (P1–P3, P5) is in
`docs/HANDOFF.md` Part 6; this page adds P4, P6 and questions that cut across parts.

## Detect (P1–P3) in one breath
GDB pushes the counter to just before rollover; the firmware runs the routine with the exact
loop of spec §2; the independent oracle decides PASS/FAIL. 3,586 cases in about 9 s, every
seeded bug caught, 0 false alarms.

## Repair — WrapFix (P4)
- **What it looks for:** `add rD, rM` / `cmp rD, rN` / `ite hi` / `movhi rD,#0` / `movls rD,#1`,
  where rN was just loaded (an LDR) as "now". Matched on the 16-bit encodings
  (`0x4400|D<<7|Rm<<3|Rdn`, `0x4280|Rm<<3|Rn`, `0xBF8C`), not on objdump text.
- **Why ADD→SUBS fixes it:** registers compute mod 2^32. `start + timeout` loses the carry
  (0xFFFFFF00 + 0x1F4 → 0xF4), so "now ≥ deadline" is true at once. `now − start` is the true
  elapsed time even across the wrap, because (start + e) − start ≡ e (mod 2^32).
- **Why HI→CC:** after `cmp elapsed, timeout`, the carry flag is the NOT-borrow:
  C = 0 exactly when elapsed < timeout (unsigned). So `ite cc` gives 0 ("not yet") in that
  case and `movcs` gives 1. The MOVs are unchanged — their conditions come from the IT.
- **Why same size:** SUBS T1, CMP T1 and IT are all 16-bit, so nothing moves; no branch,
  literal or symbol needs fixing.
- **Address → file offset:** `.text` section header: offset = sh_offset + (addr − sh_addr).
- **Literal pools:** ARM ELF mapping symbols `$t` (code) / `$d` (data) tell WrapFix where data
  is, so it never decodes a `.word` as an instruction.
- **11 bits:** 4408→1a18, 4298→4288, bf8c→bf34; the tool counts popcount(old XOR new).
- **How we know the fix is right:** not by WrapFix — the unchanged oracle on the full campaign:
  B1 76 FAIL → 0 FAIL, identical to `up32_ok` on all 246 cases, every other routine unchanged.
- **Sabotage:** keep `ite hi` → the test FAILs (the patched routine now says "expired" while
  elapsed ≤ timeout).
- **Limits:** one idiom, one compiler setting; high registers or other code shapes need a
  trampoline (branch to a patch area and back).
- **Prior art:** binary hotpatching for MCUs exists (e.g. RapidPatch, HERA); our point is
  *finding a rollover idiom* and *proving the fix with an oracle-judged campaign*.

## Prevent — ChronoCore (P5, P6)
- **Why durations remove the bug class:** software never adds start + timeout; the
  peripheral computes deadline = S + d with a 33-bit add whose carry goes into the high word.
  0x00000000_FFFFFF00 + 500 = 0x00000001_000000F4.
- **What is atomic in COMMIT:** validation of every selected channel, one shared counter
  sample S, and arming all selected channels — or nothing changes at all.
- **Result codes, checked in order:** 1 bad mask, 2 busy (not IDLE), 3 missing duration, 0 ok.
- **Why the stored expiry tick matters:** firmware can measure its own interrupt latency:
  service delay = served − expiry = 0x1_00000108 − 0x1_000000F4 = 20.
- **Why two LDRs are safe for the 64-bit record:** DONE is sticky; the record cannot change
  until ACK, so lo and hi always belong together (contrast with the B6 torn read).
- **Why the handler ACKs before returning (and DSB):** the IRQ is level-sensitive. If the line
  is still high at exception return, the NVIC pends it again and the handler re-enters.
  DSB makes sure the ACK write has reached the peripheral first. Gate 2 checks exactly one
  handler entry.
- **Vector 47:** 16 system exceptions + IRQ 31. The table grew from 16 to 48 words.
- **cpsid i / cpsie i:** PRIMASK masks the interrupt; the NVIC still records it as pending
  (we read ISPR bit 31 = 1), and it is taken the moment we unmask.
- **Big STEP:** remaining = deadline − now (64-bit) is computed before adding, so a deadline
  inside one large step still records its exact tick (scenario T08: 100 and 250 inside a
  1,000-tick step → records exactly 150 apart).
- **Second implementation:** `harness/cc_model.py` (Python) vs the C model on 101,051 random
  register operations: 0 mismatches. It found one real ambiguity (LOAD onto a deadline);
  the spec now says expiry happens only on a tick.
- **What is new vs prior art:** RP2040 latches its 64-bit timer and matches alarms on the low
  32 bits; TI Tiva timers can be started together (GPTMSYNC). Our claim is the combination:
  all-or-none admission + one shared start sample + independently retained completion ticks.
  Say "we did not find an open design that does this", never "world first".
- **Honesty:** virtual prototype in QEMU, not silicon; QEMU is not cycle-accurate; the counter
  moves only via the test clock; teacher approval pending.

## Cross-cutting questions
- *Why not just fix the C source?* Field firmware is often binary-only (vendor blobs, old builds);
  WrapFix shows the repair is possible at the instruction level and is verified the same way.
- *Could the oracle be wrong?* It was written from the spec only and checked against a
  brute-force simulator on 20,000 random cases; WrapScope and ChronoCore each have two
  independent implementations.
- *What would you do next?* Trampoline patches for other idioms; a real-time clock mode and
  more channels in ChronoCore; run WrapScope on third-party firmware.
