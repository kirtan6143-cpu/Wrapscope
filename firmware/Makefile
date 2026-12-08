# WrapScope firmware build. Outputs go to build/ (created if missing).
CC      := arm-none-eabi-gcc
OBJDUMP := arm-none-eabi-objdump
SIZE    := arm-none-eabi-size
QEMU    := qemu-system-arm

CFLAGS  := -mcpu=cortex-m3 -mthumb -O1 -g -std=c11 -Wall -Wextra \
           -ffreestanding -nostdlib
CFLAGS  += $(CFLAGS_EXTRA)   # e.g. make CFLAGS_EXTRA=-Werror
LDFLAGS := -T link.ld -nostdlib

COMMON  := startup.c semihost.c
BUILD   := build

.PHONY: all baseline run-baseline debug-baseline disasm-baseline

all: baseline

baseline: $(BUILD)/baseline.elf

$(BUILD)/baseline.elf: $(COMMON) baseline.c semihost.h link.ld
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) $(LDFLAGS) $(COMMON) baseline.c -o $@
	$(SIZE) $@

# Normal run: counter starts at 0.
run-baseline: $(BUILD)/baseline.elf
	$(QEMU) -M mps2-an385 -nographic -semihosting -kernel $<

# Start paused, waiting for GDB on port 1234.
debug-baseline: $(BUILD)/baseline.elf
	$(QEMU) -M mps2-an385 -nographic -semihosting -kernel $< -s -S

disasm-baseline: $(BUILD)/baseline.elf
	$(OBJDUMP) -d $< | sed -n '/<expired_bad>:/,/^$$/p;/<expired_good>:/,/^$$/p'
