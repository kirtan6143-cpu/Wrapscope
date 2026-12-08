/* Hand-written Thumb-2 assembly versions of the CORRECT timeout routines.
 * They must give exactly the same results as the C versions (checklist B3.7).
 *
 * Calling convention (AAPCS): r0 = start, r1 = timeout, result in r0 (1/0).
 * Key ADLD idea: SUBS sets the carry flag C = 1 when there is NO borrow,
 * so after "CMP elapsed, timeout" the condition HS (C = 1) means
 * elapsed >= timeout as UNSIGNED numbers.
 */
    .syntax unified
    .thumb
    .text

/* int up32_ok_asm(uint32_t start, uint32_t timeout) */
    .global up32_ok_asm
    .type   up32_ok_asm, %function
up32_ok_asm:
    ldr     r2, =ws_counter
    ldr     r2, [r2]          @ r2 = now
    subs    r2, r2, r0        @ r2 = now - start   (mod 2^32: survives the wrap)
    cmp     r2, r1            @ compare elapsed with timeout (sets N Z C V)
    ite     hs                @ HS = unsigned >= (carry set)
    movhs   r0, #1
    movlo   r0, #0
    bx      lr
    .size   up32_ok_asm, . - up32_ok_asm

/* int up16_ok_asm(uint32_t start, uint32_t timeout) */
    .global up16_ok_asm
    .type   up16_ok_asm, %function
up16_ok_asm:
    ldr     r2, =ws_counter
    ldr     r2, [r2]          @ r2 = now (16-bit value)
    subs    r2, r2, r0        @ 32-bit difference
    uxth    r2, r2            @ keep the low 16 bits = elapsed mod 2^16
    cmp     r2, r1
    ite     hs
    movhs   r0, #1
    movlo   r0, #0
    bx      lr
    .size   up16_ok_asm, . - up16_ok_asm

/* int down24_ok_asm(uint32_t start, uint32_t timeout) */
    .global down24_ok_asm
    .type   down24_ok_asm, %function
down24_ok_asm:
    ldr     r2, =ws_counter
    ldr     r2, [r2]          @ r2 = now (24-bit down-counter)
    subs    r2, r0, r2        @ down-counter: elapsed = start - now
    ubfx    r2, r2, #0, #24   @ keep bits 23..0 = elapsed mod 2^24
    cmp     r2, r1
    ite     hs
    movhs   r0, #1
    movlo   r0, #0
    bx      lr
    .size   down24_ok_asm, . - down24_ok_asm

    .ltorg
