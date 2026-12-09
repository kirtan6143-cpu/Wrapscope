#!/usr/bin/env bash
# Runs the automatable Definition-of-Done checks (docs/CHECKLIST.md, Part A)
# for one phase, in a FRESH git clone of this repo.
#   usage: tools/verify_phase.sh p1
# Creates a new folder under ${TMPDIR:-/tmp}; never deletes anything.
set -uo pipefail

PHASE="${1:-}"
[ -n "$PHASE" ] || { echo "usage: $0 <phase>   (p1, p2, p3, p4, p5, p6)"; exit 2; }

SRC="$(cd "$(dirname "$0")/.." && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
WORK="${TMPDIR:-/tmp}/wrapscope-verify-$PHASE-$STAMP"
FAILS=0
pass() { echo "  [PASS] $1"; }
fail() { echo "  [FAIL] $1"; FAILS=$((FAILS+1)); }

echo "== Verifying phase $PHASE in a fresh clone: $WORK"

# A4: fresh copy (committed files only)
if git clone -q "$SRC" "$WORK"; then pass "A4 fresh clone"; else fail "A4 fresh clone"; exit 1; fi
cd "$WORK"

# A3: clean build with warnings treated as errors
if make -s -C firmware -B all CFLAGS_EXTRA=-Werror > "$WORK/a3-build.txt" 2>&1; then
  pass "A3 clean build (-Werror)"
else
  fail "A3 clean build (see $WORK/a3-build.txt)"
fi

# A8: scan scripts and Python for deleting / destructive commands
PAT='(^|[;&| ])rm( |$)|git (reset|clean)|rmdir|unlink|os\.remove|shutil\.rmtree'
if grep -nE "$PAT" harness/*.sh harness/*.py harness/tests/*.py tools/*.py tools/demo.sh tools/build_qemu.sh firmware/Makefile 2>/dev/null \
     > "$WORK/a8-scan.txt"; then
  fail "A8 destructive command found (see $WORK/a8-scan.txt)"
else
  pass "A8 no destructive commands in scripts"
fi

# Phase tests: A1 (must PASS) and A2 (broken input must FAIL)
case "$PHASE" in
  p1)
    if ./harness/run_baseline.sh > "$WORK/a1.txt" 2>&1; then pass "A1 self-check PASS"; else fail "A1 self-check (see $WORK/a1.txt)"; fi
    if ORIGIN=0 ./harness/run_baseline.sh > "$WORK/a2.txt" 2>&1; then
      fail "A2 negative test did NOT fail"
    else
      grep -q "RESULT: FAIL" "$WORK/a2.txt" && pass "A2 negative test fails as it should" || fail "A2 negative test failed for the wrong reason (see $WORK/a2.txt)"
    fi
    # B1.4: pattern WrapFix needs
    if make -s -C firmware disasm-baseline | grep -A6 '<expired_bad>:' | tr -s ' \t' ' ' \
         | grep -q 'add r0, r1' && make -s -C firmware disasm-baseline | grep -A6 '<expired_bad>:' | grep -q 'ite	hi'; then
      pass "B1.4 expired_bad compiles to add / cmp / ite hi"
    else
      fail "B1.4 expired_bad pattern changed"
    fi
    ;;
  p2)
    if python3 harness/tests/p2_test.py > "$WORK/a1.txt" 2>&1; then pass "A1 P2 acceptance test PASS ($(grep "^RESULT" "$WORK/a1.txt"))"
    else fail "A1 P2 acceptance test (see $WORK/a1.txt)"; fi
    if WS_SABOTAGE=1 python3 harness/tests/p2_test.py > "$WORK/a2.txt" 2>&1; then
      fail "A2 sabotaged test did NOT fail"
    else
      grep -q "RESULT: FAIL" "$WORK/a2.txt" && pass "A2 sabotaged expectation makes the test FAIL" || fail "A2 failed for the wrong reason (see $WORK/a2.txt)"
    fi
    if python3 -B -m unittest -q harness.test_oracle > "$WORK/oracle.txt" 2>&1; then pass "oracle unit tests"; else fail "oracle unit tests (see $WORK/oracle.txt)"; fi
    ;;
  p3)
    if python3 harness/tests/p3_test.py > "$WORK/a1.txt" 2>&1; then pass "A1 P3 acceptance test PASS ($(grep "^RESULT" "$WORK/a1.txt"))"
    else fail "A1 P3 acceptance test (see $WORK/a1.txt)"; fi
    if WS_SABOTAGE=1 python3 harness/tests/p3_test.py > "$WORK/a2.txt" 2>&1; then
      fail "A2 sabotaged test did NOT fail"
    else
      grep -q "RESULT: FAIL" "$WORK/a2.txt" && pass "A2 sabotage (buggy routine declared correct) makes the test FAIL" || fail "A2 failed for the wrong reason (see $WORK/a2.txt)"
    fi
    # A5: run the campaign test twice, compare observed results
    python3 harness/tests/p3_test.py > "$WORK/a5.txt" 2>&1
    L1=$(grep '^log:' "$WORK/a1.txt" | cut -d' ' -f2); L2=$(grep '^log:' "$WORK/a5.txt" | cut -d' ' -f2)
    if python3 -c "import json,sys;o=lambda p:[json.loads(l)['observed'] for l in open(p)];sys.exit(0 if o(sys.argv[1])==o(sys.argv[2]) else 1)" "$L1" "$L2"; then
      pass "A5 two full campaigns give identical observed results"
    else fail "A5 campaigns differ ($L1 vs $L2)"; fi
    ;;
  p4)
    if python3 harness/tests/p4_test.py > "$WORK/a1.txt" 2>&1; then pass "A1 P4 acceptance test PASS ($(grep "^RESULT" "$WORK/a1.txt"))"
    else fail "A1 P4 acceptance test (see $WORK/a1.txt)"; fi
    if WS_SABOTAGE=1 python3 harness/tests/p4_test.py > "$WORK/a2.txt" 2>&1; then
      fail "A2 sabotaged test did NOT fail"
    else
      grep -q "RESULT: FAIL" "$WORK/a2.txt" && pass "A2 wrong repair (ite hi kept) makes the test FAIL" || fail "A2 failed for the wrong reason (see $WORK/a2.txt)"
    fi
    # A5: a second run must produce a byte-identical patched ELF and identical observed results
    python3 harness/tests/p4_test.py > "$WORK/a5.txt" 2>&1
    E1=$(grep '^patched:' "$WORK/a1.txt" | cut -d' ' -f2); E2=$(grep '^patched:' "$WORK/a5.txt" | cut -d' ' -f2)
    L1=$(grep '^log:' "$WORK/a1.txt" | cut -d' ' -f2); L2=$(grep '^log:' "$WORK/a5.txt" | cut -d' ' -f2)
    if cmp -s "$E1" "$E2" && python3 -c "import json,sys;o=lambda p:[json.loads(l)['observed'] for l in open(p)];sys.exit(0 if o(sys.argv[1])==o(sys.argv[2]) else 1)" "$L1" "$L2"; then
      pass "A5 two runs: identical patched ELF and identical campaign results"
    else fail "A5 runs differ ($E1 vs $E2, $L1 vs $L2)"; fi
    ;;
  p5)
    # Reuse the QEMU build from the source repo (building again takes 10-40 min).
    # Set REBUILD_QEMU=1 to rebuild from scratch inside the fresh clone instead.
    if [ "${REBUILD_QEMU:-0}" = "1" ]; then
      ./tools/build_qemu.sh > "$WORK/build_qemu.txt" 2>&1 && pass "B5.2 build_qemu.sh from fresh clone" || fail "B5.2 build_qemu.sh (see $WORK/build_qemu.txt)"
    else
      mkdir -p qemu && ln -s "$SRC/qemu/src" qemu/src && ln -s "$SRC/qemu/build" qemu/build \
        && pass "using QEMU build from $SRC/qemu (REBUILD_QEMU=1 to rebuild)" || fail "no QEMU build in $SRC/qemu (run tools/build_qemu.sh)"
    fi
    if python3 harness/tests/p5_test.py > "$WORK/a1.txt" 2>&1; then pass "A1 P5 acceptance test PASS ($(grep "^RESULT" "$WORK/a1.txt" | cut -c1-60))"
    else fail "A1 P5 acceptance test (see $WORK/a1.txt)"; fi
    grep -q "PENDING\] B5.0" "$WORK/a1.txt" && echo "  [NOTE] B5.0 teacher approval still PENDING (docs/approvals.md)"
    if WS_SABOTAGE=1 python3 harness/tests/p5_test.py > "$WORK/a2.txt" 2>&1; then
      fail "A2 sabotaged test did NOT fail"
    else
      grep -q "RESULT: FAIL" "$WORK/a2.txt" && pass "A2 probe on stock QEMU (no ChronoCore) makes the test FAIL" || fail "A2 failed for the wrong reason (see $WORK/a2.txt)"
    fi
    ;;
  p6)
    if [ "${REBUILD_QEMU:-0}" = "1" ]; then
      ./tools/build_qemu.sh > "$WORK/build_qemu.txt" 2>&1 && pass "build_qemu.sh from fresh clone" || fail "build_qemu.sh (see $WORK/build_qemu.txt)"
    else
      # The QEMU build in the source repo must contain THIS chronocore.c (P6), not the P5 one.
      if cmp -s "$SRC/qemu/chronocore.c" "$SRC/qemu/src/hw/timer/chronocore.c"; then
        mkdir -p qemu && ln -s "$SRC/qemu/src" qemu/src && ln -s "$SRC/qemu/build" qemu/build \
          && pass "using QEMU build from $SRC/qemu (same chronocore.c; REBUILD_QEMU=1 to rebuild)" || fail "no QEMU build in $SRC/qemu"
      else
        fail "QEMU build in $SRC/qemu is stale: run tools/build_qemu.sh first"
      fi
    fi
    if python3 harness/tests/p6_test.py > "$WORK/a1.txt" 2>&1; then pass "A1 P6 acceptance test PASS ($(grep "^RESULT" "$WORK/a1.txt"))"
    else fail "A1 P6 acceptance test (see $WORK/a1.txt)"; fi
    if WS_SABOTAGE=1 python3 harness/tests/p6_test.py > "$WORK/a2.txt" 2>&1; then
      fail "A2 sabotaged test did NOT fail"
    else
      grep -q "RESULT: FAIL" "$WORK/a2.txt" && pass "A2 partial-commit fault injected into ChronoCore makes the test FAIL" || fail "A2 failed for the wrong reason (see $WORK/a2.txt)"
    fi
    # A5: gate 2 and the scenario firmware print identical output twice
    Q=qemu/build/qemu-system-arm
    R1=$($Q -M mps2-an385 -nographic -semihosting -kernel firmware/build/cc_app.elf 2>&1; $Q -M mps2-an385 -nographic -semihosting -kernel firmware/build/cc_p6test.elf 2>&1)
    R2=$($Q -M mps2-an385 -nographic -semihosting -kernel firmware/build/cc_app.elf 2>&1; $Q -M mps2-an385 -nographic -semihosting -kernel firmware/build/cc_p6test.elf 2>&1)
    [ -n "$R1" ] && [ "$R1" = "$R2" ] && pass "A5 gate 2 + scenarios: identical output on two runs" || fail "A5 outputs differ"
    ;;
  *)
    echo "  (no phase tests registered yet for $PHASE)"; FAILS=$((FAILS+1)) ;;
esac

echo
if [ "$FAILS" -eq 0 ]; then echo "VERIFY $PHASE: ALL AUTOMATED CHECKS PASS"; exit 0
else echo "VERIFY $PHASE: $FAILS CHECK(S) FAILED"; exit 1; fi
