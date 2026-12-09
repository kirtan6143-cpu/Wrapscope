#!/usr/bin/env bash
# P1: reproduce the verified rollover experiment, log it, and check it.
#   Run 1: counter starts at 0            -> both routines wait 500 (0x1F4) ticks
#   Run 2: GDB sets counter to 0xFFFFFF00 -> buggy routine waits 0, correct waits 500
# Writes a NEW timestamped log in results/ every run (never overwrites, never deletes).
# Exit code: 0 = PASS, 1 = FAIL.
#
# P4 additions (WrapFix):
#   ELF=path/to/patched.elf  run a different baseline binary (e.g. one repaired by WrapFix)
#   EXPECT_FIXED=1           expect run 2 = (500, 500): the buggy routine has been repaired
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ELF="${ELF:-$ROOT/firmware/build/baseline.elf}"
EXPECT_FIXED="${EXPECT_FIXED:-0}"
QEMU="${QEMU:-qemu-system-arm}"   # P5: QEMU=qemu/build/qemu-system-arm
GDB="${GDB:-gdb-multiarch}"          # macOS: GDB=arm-none-eabi-gdb ./harness/run_baseline.sh
PORT="${PORT:-1234}"
ORIGIN="${ORIGIN:-0xFFFFFF00}"
STAMP="$(date +%Y%m%d-%H%M%S)"
TAG="baseline"; [ "$EXPECT_FIXED" = "1" ] && TAG="baseline-fixed"
# Two runs in the same second (e.g. verify_phase A1 then A2) must not reuse a name:
# add -2, -3, ... so an earlier log is never overwritten.
N=1; BASE="$STAMP"
while [ -e "$ROOT/results/$TAG-$STAMP.log" ]; do N=$((N+1)); STAMP="$BASE-$N"; done
LOG="$ROOT/results/$TAG-$STAMP.log"
RUN2="$ROOT/results/$TAG-$STAMP.run2.txt"

# 'timeout' is GNU coreutils; macOS has it as 'gtimeout' (brew install coreutils).
if command -v timeout >/dev/null; then TO="timeout"
elif command -v gtimeout >/dev/null; then TO="gtimeout"
else TO=""; echo "note: no timeout command found; running without time limits"; fi
limit() { if [ -n "$TO" ]; then "$TO" "$@"; else shift; "$@"; fi; }

for tool in arm-none-eabi-gcc "$QEMU" "$GDB" python3 make; do
  command -v "$tool" >/dev/null || { echo "FAIL: missing tool: $tool"; exit 1; }
done

make -C "$ROOT/firmware" baseline >/dev/null

{
  echo "# WrapScope P1 baseline  $(date)"
  echo "# firmware: $ELF"
  echo "# $(arm-none-eabi-gcc --version | head -1)"
  echo "# $("$QEMU" --version | head -1)"
  echo "# $($GDB --version | head -1)"
  echo
  echo "## Run 1: counter starts at 0"
  limit 20 "$QEMU" -M mps2-an385 -nographic -semihosting -kernel "$ELF" </dev/null 2>&1
  echo
  echo "## Run 2: GDB sets g_ticks = $ORIGIN before main() runs"
} > "$LOG"

# Start QEMU paused, waiting for GDB.
limit 30 "$QEMU" -M mps2-an385 -nographic -semihosting -kernel "$ELF" \
    -gdb "tcp::$PORT" -S > "$RUN2" 2>&1 </dev/null &
QPID=$!

# Wait (up to ~5 s) until QEMU's GDB port accepts connections, instead of guessing with sleep.
python3 - "$PORT" <<'PY' || { echo "FAIL: QEMU GDB port $PORT never opened"; exit 1; }
import socket, sys, time
port = int(sys.argv[1])
for _ in range(50):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close(); sys.exit(0)
    except OSError:
        time.sleep(0.1)
sys.exit(1)
PY

if ! limit 25 "$GDB" -q -batch "$ELF" \
      -ex "target remote :$PORT" \
      -ex "break main" -ex "continue" \
      -ex "set var g_ticks = $ORIGIN" \
      -ex "continue" > "$ROOT/results/$TAG-$STAMP.gdb.txt" 2>&1; then
  echo "warning: GDB exited with an error (see results/$TAG-$STAMP.gdb.txt)"
fi
wait "$QPID" || true
cat "$RUN2" >> "$LOG"

{
  echo
  echo "## Disassembly of the two routines"
  arm-none-eabi-objdump -d "$ELF" | sed -n '/<expired_bad>:/,/^$/p;/<expired_good>:/,/^$/p'
} >> "$LOG"

# ---- automatic check ----
STATUS=0
python3 - "$LOG" "$EXPECT_FIXED" <<'PY' || STATUS=$?
import re, sys
text = open(sys.argv[1]).read()
def vals(section):
    m = re.search(section + r".*?bad  waited = (0x[0-9A-F]+).*?good waited = (0x[0-9A-F]+)", text, re.S)
    return (int(m.group(1), 16), int(m.group(2), 16)) if m else None
r1, r2 = vals("## Run 1"), vals("## Run 2")
want2 = (500, 500) if sys.argv[2] == "1" else (0, 500)
ok = r1 == (500, 500) and r2 == want2
with open(sys.argv[1], "a") as f:
    f.write(f"\n## Check\nrun1 (bad, good) = {r1}  expected (500, 500)\n"
            f"run2 (bad, good) = {r2}  expected {want2}\nRESULT: {'PASS' if ok else 'FAIL'}\n")
sys.exit(0 if ok else 1)
PY

cat "$LOG"
echo
echo "Log saved to: $LOG"
exit $STATUS
