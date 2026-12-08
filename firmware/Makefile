# WrapScope firmware build. Outputs go to build/ (created if missing).
CC      := arm-none-eabi-gcc
OBJDUMP := arm-none-eabi-objdump
SIZE    := arm-none-eabi-size
QEMU    := qemu-system-arm
PYTHON  := python3

CFLAGS  := -mcpu=cortex-m3 -mthumb -O1 -g -std=c11 -Wall -Wextra \
           -ffreestanding -nostdlib
CFLAGS  += $(CFLAGS_EXTRA)   # e.g. make CFLAGS_EXTRA=-Werror
ASFLAGS := -mcpu=cortex-m3 -mthumb -g -Wa,--fatal-warnings
LDFLAGS := -T link.ld -nostdlib

BUILD   := build
COMMON  := startup.c semihost.c
ROUTINES_C := routines/timeout_c.c
ROUTINES_S := routines/timeout_asm.S routines/read64.S
GEN_H   := $(BUILD)/ws_routines_gen.h
WS_SRC  := $(COMMON) ws_main.c $(ROUTINES_C) $(ROUTINES_S)
WS_HDRS := ws_mailbox.h ws_routines.h $(GEN_H)

.PHONY: all baseline wrapscope wrapscope-hang cc-probe run-baseline debug-baseline disasm-baseline disasm-wrapscope

all: baseline wrapscope wrapscope-hang cc-probe

# ---------------- P1 baseline ----------------
baseline: $(BUILD)/baseline.elf

$(BUILD)/baseline.elf: $(COMMON) baseline.c semihost.h link.ld
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) $(LDFLAGS) $(COMMON) baseline.c -o $@
	$(SIZE) $@

run-baseline: $(BUILD)/baseline.elf
	$(QEMU) -M mps2-an385 -nographic -semihosting -kernel $<

debug-baseline: $(BUILD)/baseline.elf
	$(QEMU) -M mps2-an385 -nographic -semihosting -kernel $< -s -S

disasm-baseline: $(BUILD)/baseline.elf
	$(OBJDUMP) -d $< | sed -n '/<expired_bad>:/,/^$$/p;/<expired_good>:/,/^$$/p'

# ---------------- P2/P3 WrapScope runner ----------------
$(GEN_H): ../spec/routines.json ../tools/gen_routines.py
	mkdir -p $(BUILD)
	$(PYTHON) ../tools/gen_routines.py $< $@

wrapscope: $(BUILD)/wrapscope.elf
wrapscope-hang: $(BUILD)/wrapscope_hang.elf

$(BUILD)/wrapscope.elf: $(WS_SRC) $(WS_HDRS) link.ld
	$(CC) $(CFLAGS) $(ASFLAGS) -I. -I$(BUILD) $(LDFLAGS) $(WS_SRC) -o $@
	$(SIZE) $@

# Negative-test build: firmware that never answers a case (checklist B2.8).
$(BUILD)/wrapscope_hang.elf: $(WS_SRC) $(WS_HDRS) link.ld
	$(CC) $(CFLAGS) $(ASFLAGS) -DWS_TEST_NEVER_ANSWER -I. -I$(BUILD) $(LDFLAGS) $(WS_SRC) -o $@

disasm-wrapscope: $(BUILD)/wrapscope.elf
	$(OBJDUMP) -d $<

# ---------------- P5 ChronoCore probe (needs the patched QEMU to run) ----------------
cc-probe: $(BUILD)/cc_probe.elf

$(BUILD)/cc_probe.elf: $(COMMON) chronocore/cc_probe.c chronocore/cc_regs.S semihost.h link.ld
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) $(ASFLAGS) -I. $(LDFLAGS) $(COMMON) chronocore/cc_probe.c chronocore/cc_regs.S -o $@
	$(SIZE) $@
