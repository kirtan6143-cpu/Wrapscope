/* WrapScope linker script for QEMU mps2-an385 (ARM Cortex-M3).
 * Code/read-only data live in the 4 MB region at 0x00000000,
 * RAM in the 4 MB region at 0x20000000. The stack starts at the top of RAM
 * and grows down. */
MEMORY
{
  FLASH (rx)  : ORIGIN = 0x00000000, LENGTH = 4M
  RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 4M
}

_estack = ORIGIN(RAM) + LENGTH(RAM);

SECTIONS
{
  .text :
  {
    KEEP(*(.isr_vector))      /* vector table must be first */
    *(.text*)
    *(.rodata*)
  } > FLASH

  _sidata = LOADADDR(.data);  /* where .data's initial values are stored in FLASH */

  .data :
  {
    _sdata = .;
    *(.data*)
    _edata = .;
  } > RAM AT > FLASH

  .bss (NOLOAD) :
  {
    _sbss = .;
    *(.bss*)
    *(COMMON)
    _ebss = .;
  } > RAM
}
