/* ChronoCore P6 driver and interrupt handler, hand-written Thumb-2.
 *
 *   int  cc_arm_pair(uint32_t d0, uint32_t d1)
 *        two STRs (DELAY0, DELAY1) + one STR (COMMIT = 3) -> both channels start
 *        from ONE counter sample. Returns the commit result code, STATUS[9:8].
 *   int  cc_commit(uint32_t mask)      one STR to COMMIT, returns STATUS[9:8]
 *   void ChronoCore_IRQHandler(void)   vector 47 (IRQ 31)
 *
 * Software only ever gives DURATIONS. The 64-bit deadline (start + duration,
 * with the carry into the high word) is computed by the peripheral, so the
 * B1 "start + timeout wraps" bug cannot be written against this interface.
 *
 * RAM written by the handler (read by cc_app.c / cc_p6test.c):
 *   cc_rec[4]       {ch0 lo, ch0 hi, ch1 lo, ch1 hi}  expiry ticks copied from DONEn_LO/HI
 *   cc_irq_now[2]   {lo, hi}  counter latched with SNAP on handler entry ("service time")
 *   cc_irq_count    number of handler entries
 *   cc_irq_mask     done mask seen (and acknowledged) by the LAST entry
 *   cc_irq_acked    OR of every mask the handler acknowledged
 */
    .syntax unified
    .thumb

    .equ CC_BASE,     0x40030000
    .equ CC_STATUS,   0x04
    .equ CC_COMMIT,   0x08
    .equ CC_ACK,      0x0C
    .equ CC_SNAP,     0x10
    .equ CC_SNAP_LO,  0x14
    .equ CC_SNAP_HI,  0x18
    .equ CC_DELAY0,   0x20
    .equ CC_DONE0_LO, 0x24
    .equ CC_DONE0_HI, 0x28
    .equ CC_DELAY1,   0x30
    .equ CC_DONE1_LO, 0x34
    .equ CC_DONE1_HI, 0x38

    .bss
    .align 3
    .global cc_rec, cc_irq_now, cc_irq_count, cc_irq_mask, cc_irq_acked
cc_rec:        .space 16
cc_irq_now:    .space 8
cc_irq_count:  .space 4
cc_irq_mask:   .space 4
cc_irq_acked:  .space 4

    .text

/* int cc_arm_pair(uint32_t d0, uint32_t d1)   d0 in r0, d1 in r1 */
    .global cc_arm_pair
    .type   cc_arm_pair, %function
    .thumb_func
cc_arm_pair:
    ldr     r2, =CC_BASE
    str     r0, [r2, #CC_DELAY0]      @ stage channel 0 duration
    str     r1, [r2, #CC_DELAY1]      @ stage channel 1 duration
    movs    r3, #3
    str     r3, [r2, #CC_COMMIT]      @ ONE write arms both: validate, sample, arm
    ldr     r0, [r2, #CC_STATUS]
    ubfx    r0, r0, #8, #2            @ r0 = STATUS[9:8] = commit result
    bx      lr
    .size   cc_arm_pair, . - cc_arm_pair

/* int cc_commit(uint32_t mask) */
    .global cc_commit
    .type   cc_commit, %function
    .thumb_func
cc_commit:
    ldr     r2, =CC_BASE
    str     r0, [r2, #CC_COMMIT]
    ldr     r0, [r2, #CC_STATUS]
    ubfx    r0, r0, #8, #2
    bx      lr
    .size   cc_commit, . - cc_commit

/* ChronoCore_IRQHandler: exception entry has already stacked r0-r3, r12, lr,
 * so the handler may use exactly those registers without saving anything.
 *   1. SNAP the counter (service time) and store it
 *   2. read the done mask from STATUS[3:2]
 *   3. copy each completed channel's {lo, hi} record to RAM
 *      (two LDRs are safe: DONE keeps the record stable until ACK)
 *   4. ACK only the channels it copied (write-1-to-clear) -> IRQ line drops
 *   5. DSB so the ACK reaches the peripheral before exception return,
 *      otherwise the still-high level could re-enter the handler.        */
    .global ChronoCore_IRQHandler
    .type   ChronoCore_IRQHandler, %function
    .thumb_func
ChronoCore_IRQHandler:
    ldr     r0, =CC_BASE
    movs    r1, #1
    str     r1, [r0, #CC_SNAP]        @ latch the whole 64-bit counter at once
    ldr     r2, [r0, #CC_SNAP_LO]
    ldr     r3, [r0, #CC_SNAP_HI]
    ldr     r12, =cc_irq_now
    strd    r2, r3, [r12]

    ldr     r1, [r0, #CC_STATUS]
    ubfx    r1, r1, #2, #2            @ r1 = done mask
    ldr     r12, =cc_rec

    tst     r1, #1                    @ channel 0 done?
    beq     1f
    ldr     r2, [r0, #CC_DONE0_LO]
    ldr     r3, [r0, #CC_DONE0_HI]
    strd    r2, r3, [r12, #0]
1:
    tst     r1, #2                    @ channel 1 done?
    beq     2f
    ldr     r2, [r0, #CC_DONE1_LO]
    ldr     r3, [r0, #CC_DONE1_HI]
    strd    r2, r3, [r12, #8]
2:
    str     r1, [r0, #CC_ACK]         @ acknowledge exactly the channels copied
    dsb

    ldr     r12, =cc_irq_count        @ bookkeeping for the tests
    ldr     r2, [r12]
    adds    r2, r2, #1
    str     r2, [r12]
    ldr     r12, =cc_irq_mask
    str     r1, [r12]
    ldr     r12, =cc_irq_acked
    ldr     r2, [r12]
    orrs    r2, r2, r1
    str     r2, [r12]
    bx      lr                        @ lr = EXC_RETURN: hardware unstacks
    .size   ChronoCore_IRQHandler, . - ChronoCore_IRQHandler

    .ltorg
