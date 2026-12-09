#!/usr/bin/env bash
# WrapScope 5-minute demo: Detect -> Repair -> Prevent (docs/HANDOFF.md Part 5).
#
#   ./tools/demo.sh            run every step straight through
#   PAUSE=1 ./tools/demo.sh    wait for Enter before each step (live presentation)
#
# Needs: firmware toolchain, gdb-multiarch, system qemu-system-arm, and the ChronoCore
# QEMU from tools/build_qemu.sh (for step 4). All outputs are NEW files in results/
# (demo-<stamp>-*); nothing is deleted or overwritten.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
STAMP="$(date +%Y%m%d-%H%M%S)"
CCQ="${CC_QEMU:-$ROOT/qemu/build/qemu-system-arm}"
PAUSE="${PAUSE:-0}"
STATUS=0
mkdir -p results

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
step() {
  bold "== [$1] $2"
  if [ "$PAUSE" = "1" ]; then read -r -p "   (press Enter) " _; fi
}
ok()  { printf '   \033[32m%s\033[0m\n' "$*"; }
bad() { printf '   \033[31m%s\033[0m\n' "$*"; STATUS=1; }

make -s -C firmware all >/dev/null || { echo "firmware build failed"; exit 1; }

# 0:00-0:40 -------------------------------------------------------------------
step "0:00" "Why it matters"
echo "   Boeing 787 (FAA AD 2015-09-07): power-cycle every 248 days, a GCU counter overflows."
echo "   Windows 95/98: hang after 49.7 days = 2^32 ms."
echo "   Same root cause: 'now >= start + timeout' loses the carry out of bit 31."

# 0:40-1:40 -------------------------------------------------------------------
step "0:40" "DETECT: baseline (counter 0 vs 0xFFFFFF00) and the full campaign"
OUT=$(./harness/run_baseline.sh 2>&1); echo "$OUT" | grep -E "^run[12]|RESULT"
echo "$OUT" | grep -q "RESULT: PASS" && ok "bug reproduced: buggy routine waits 0 ticks instead of 500" || bad "baseline did not reproduce"
python3 harness/campaign.py --tag "demo-$STAMP-campaign" > "results/demo-$STAMP-campaign.txt" 2>&1
grep -E "^\| |Totals" "results/demo-$STAMP-campaign.txt" | head -18
grep -q "Totals reconcile.*OK" "results/demo-$STAMP-campaign.txt" && ok "campaign done, totals reconcile" || bad "campaign problem (see results/demo-$STAMP-campaign.txt)"

# 1:40-2:40 -------------------------------------------------------------------
step "1:40" "WHY: the compiled instructions (add -> lost carry -> cmp -> HI)"
make -s -C firmware disasm-baseline
echo "   expired_bad: add r0, r1 computes start+timeout = 0xFFFFFF00+0x1F4 = 0x1_000000F4 -> r0 = 0xF4"
echo "                cmp r0, r3 (0xF4 vs now 0xFFFFFF00): not HI -> returns 1 'expired' at once"

# 2:40-3:30 -------------------------------------------------------------------
step "2:40" "REPAIR: WrapFix finds and patches the binary, WrapScope re-verifies"
python3 harness/wrapfix.py find firmware/build/wrapscope.elf
FIX_WS="results/demo-$STAMP-wrapscope-fixed.elf"
FIX_BL="results/demo-$STAMP-baseline-fixed.elf"
python3 harness/wrapfix.py patch firmware/build/wrapscope.elf "$FIX_WS" --report "results/demo-$STAMP-wrapfix.json"
python3 harness/wrapfix.py patch firmware/build/baseline.elf "$FIX_BL" > /dev/null
OUT=$(ELF="$FIX_BL" EXPECT_FIXED=1 ./harness/run_baseline.sh 2>&1); echo "$OUT" | grep -E "^run2|RESULT"
echo "$OUT" | grep -q "RESULT: PASS" && ok "repaired baseline waits 500 ticks across the wrap" || bad "repaired baseline wrong"
python3 harness/campaign.py --elf "$FIX_WS" --tag "demo-$STAMP-fixed" > "results/demo-$STAMP-fixed.txt" 2>&1
grep -E "^\| Routine|^\|---|up32_b1_deadline|up32_ok\`" "results/demo-$STAMP-fixed.txt"
grep -E "^\| \`up32_b1_deadline\`" "results/demo-$STAMP-fixed.txt" | grep -q "| 0 | 0 | 0 | 0 |" \
  && ok "patched binary: up32_b1_deadline now 0 FAIL ('Caught? NO' = WrapScope finds no bug left)" || bad "patched B1 still fails"

# 3:30-4:30 -------------------------------------------------------------------
step "3:30" "PREVENT: ChronoCore (virtual prototype) - gate 1 probe and gate 2 interrupt scenario"
if [ -x "$CCQ" ]; then
  "$CCQ" -M mps2-an385 -nographic -semihosting -kernel firmware/build/cc_probe.elf 2>&1 | grep -E "ID|PROBE"
  OUT=$("$CCQ" -M mps2-an385 -nographic -semihosting -kernel firmware/build/cc_app.elf 2>&1)
  echo "$OUT" | tee "results/demo-$STAMP-gate2.txt" | grep -E "record|served|delay|timeline|GATE2"
  echo "$OUT" | grep -q "GATE2: PASS" && ok "gate 2: armed +0, pending +500, served +520, delay 20 on both channels" || bad "gate 2 failed"
  make -s -C firmware disasm-cc | head -12
else
  bad "ChronoCore QEMU not built ($CCQ): run ./tools/build_qemu.sh"
fi

# 4:30-5:00 -------------------------------------------------------------------
step "4:30" "Results and limits"
echo "   Detect : every seeded bug caught, 0 false alarms on correct C and assembly routines"
echo "   Repair : one idiom, same size, 3 halfwords; B1 0 FAIL after patch, others unchanged"
echo "   Prevent: durations not deadlines; all-or-none commit; exact expiry ticks; IRQ"
echo "   Limits : seeded bugs, one compiler idiom, QEMU not cycle-accurate, ChronoCore is not silicon"
echo
[ "$STATUS" -eq 0 ] && bold "DEMO: ALL STEPS PASS   (outputs: results/demo-$STAMP-*)" || bold "DEMO: SOME STEP FAILED"
exit $STATUS
