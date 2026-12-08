/* ChronoCore register access in hand-written Thumb-2 (P5 gate).
 * Each function is a single LDR or STR to a memory-mapped register, so the
 * examiner can see exactly which instruction talks to the new hardware.
 *
 * ChronoCore base address on mps2-an385: 0x40030000 (see qemu/chronocore.c).
 */
    .syntax unified
    .thumb
    .text

    .equ CC_BASE, 0x40030000

/* uint32_t cc_read(uint32_t offset)  : r0 = offset -> r0 = register value */
    .global cc_read
    .type   cc_read, %function
cc_read:
    ldr     r1, =CC_BASE
    ldr     r0, [r1, r0]      @ one 32-bit bus read from ChronoCore
    bx      lr
    .size   cc_read, . - cc_read

/* void cc_write(uint32_t offset, uint32_t value) */
    .global cc_write
    .type   cc_write, %function
cc_write:
    ldr     r2, =CC_BASE
    str     r1, [r2, r0]      @ one 32-bit bus write to ChronoCore
    bx      lr
    .size   cc_write, . - cc_write

/* uint32_t cc_read_id(void) : the gate-1 read, a single LDR of register 0x00 */
    .global cc_read_id
    .type   cc_read_id, %function
cc_read_id:
    ldr     r1, =CC_BASE
    ldr     r0, [r1]          @ LDR ChronoCore.ID
    bx      lr
    .size   cc_read_id, . - cc_read_id

    .ltorg
