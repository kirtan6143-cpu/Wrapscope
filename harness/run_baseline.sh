#!/usr/bin/env bash
# P1: reproduce the verified rollover experiment and log the result.
#   Run 1: counter starts at 0           -> both routines wait 500 ticks
#   Run 2: GDB sets counter to 0xFFFFFF00 -> buggy routine fires after 0 ticks
# Writes a new timestamped log in results/ (never overwrites an old one).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ELF="$ROOT/firmware/build/baseline.elf"
GDB="${GDB:-gdb-multiarch}"          # macOS: GDB=arm-none-eabi-gdb ./harness/run_baseline.sh
PORT="${PORT:-1234}"
ORIGIN="${ORIGIN:-0xFFFFFF00}"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$ROOT/results/baseline-$STAMP.log"

make -C "$ROOT/firmware" baseline >/dev/null

{
  echo "# WrapScope P1 baseline  $(date)"
  echo "# $(arm-none-eabi-gcc --version | head -1)"
  echo "# $(qemu-system-arm --version | head -1)"
  echo "# $($GDB --version | head -1)"
  echo
  echo "## Run 1: counter starts at 0"
  timeout 20 qemu-system-arm -M mps2-an385 -nographic -semihosting -kernel "$ELF" 2>&1
  echo
  echo "## Run 2: GDB sets g_ticks = $ORIGIN before main() runs"
} > "$LOG"

QOUT="$(mktemp)"
timeout 30 qemu-system-arm -M mps2-an385 -nographic -semihosting -kernel "$ELF" \
    -gdb "tcp::$PORT" -S > "$QOUT" 2>&1 &
QPID=$!
sleep 1
timeout 25 "$GDB" -q -batch "$ELF" \
    -ex "target remote :$PORT" \
    -ex "break main" -ex "continue" \
    -ex "set var g_ticks = $ORIGIN" \
    -ex "continue" > /dev/null 2>&1 || true
wait "$QPID" || true
cat "$QOUT" >> "$LOG"

echo >> "$LOG"
echo "## Disassembly of the two routines" >> "$LOG"
make -s -C "$ROOT/firmware" disasm-baseline >> "$LOG"

cat "$LOG"
echo
echo "Log saved to: $LOG"
