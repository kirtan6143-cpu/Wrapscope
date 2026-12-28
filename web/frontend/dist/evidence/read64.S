/* 64-bit time readers, hand-written Thumb-2 (spec section 3, bug B6).
 *
 * The 64-bit time lives in two 32-bit words, ws_time_hi : ws_time_lo, so a
 * 32-bit CPU needs two separate loads. If a tick happens between them, the
 * reader can combine an old half with a new half.
 *
 * Each routine has a global label "<name>_inject" on the instruction where
 * the harness injects one tick (a GDB breakpoint stops there BEFORE that
 * instruction runs, i.e. after the high word was already loaded).
 *
 * Return value (AAPCS): uint64_t in r0 (low word) and r1 (high word).
 */
    .syntax unified
    .thumb
    .text

/* B6: reads high then low, once. Torn if the low word wraps in between. */
    .global read64_b6_torn
    .global read64_b6_torn_inject
    .type   read64_b6_torn, %function
read64_b6_torn:
    ldr     r2, =ws_time_hi
    ldr     r3, =ws_time_lo
    ldr     r1, [r2]          @ r1 = high word
read64_b6_torn_inject:
    ldr     r0, [r3]          @ r0 = low word   (a tick may have happened just before this)
    bx      lr
    .size   read64_b6_torn, . - read64_b6_torn

/* CORRECT: high, low, high again; if the two highs differ, a carry from the
 * low word happened in between, so read again. */
    .global read64_ok
    .global read64_ok_inject
    .type   read64_ok, %function
read64_ok:
    ldr     r2, =ws_time_hi
    ldr     r3, =ws_time_lo
1:  ldr     r1, [r2]          @ r1  = high word (first read)
read64_ok_inject:
    ldr     r0, [r3]          @ r0  = low word
    ldr     r12, [r2]         @ r12 = high word (second read)
    cmp     r1, r12
    bne     1b                @ highs differ -> low word wrapped -> retry
    bx      lr
    .size   read64_ok, . - read64_ok

    .ltorg
