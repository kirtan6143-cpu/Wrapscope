/* ChronoCore P6 driver interface (implemented in cc_driver.S and cc_regs.S). */
#ifndef CC_DRIVER_H
#define CC_DRIVER_H
#include <stdint.h>

/* Register offsets (spec/INTERFACE.md section 9) */
enum {
    CC_ID = 0x00, CC_STATUS = 0x04, CC_COMMIT = 0x08, CC_ACK = 0x0C,
    CC_SNAP = 0x10, CC_SNAP_LO = 0x14, CC_SNAP_HI = 0x18,
    CC_DELAY0 = 0x20, CC_DONE0_LO = 0x24, CC_DONE0_HI = 0x28,
    CC_DELAY1 = 0x30, CC_DONE1_LO = 0x34, CC_DONE1_HI = 0x38,
    CC_SEED_LO = 0x40, CC_SEED_HI = 0x44, CC_LOAD = 0x48, CC_STEP = 0x4C,
};
/* COMMIT result codes, STATUS[9:8] */
enum { CC_OK = 0, CC_BAD_MASK = 1, CC_BUSY = 2, CC_MISSING = 3 };

#define CC_ST_ARMED(st)  ((st) & 3u)
#define CC_ST_DONE(st)   (((st) >> 2) & 3u)
#define CC_ST_STAGED(st) (((st) >> 4) & 3u)
#define CC_ST_RESULT(st) (((st) >> 8) & 3u)

#define CC_IRQ 31u
/* Cortex-M3 NVIC registers (ARMv7-M ARM, B3.4) */
#define NVIC_ISER0 (*(volatile uint32_t *)0xE000E100u)   /* set-enable    */
#define NVIC_ICER0 (*(volatile uint32_t *)0xE000E180u)   /* clear-enable  */
#define NVIC_ISPR0 (*(volatile uint32_t *)0xE000E200u)   /* set-pending   */
#define NVIC_ICPR0 (*(volatile uint32_t *)0xE000E280u)   /* clear-pending */

/* cc_regs.S (P5) */
uint32_t cc_read(uint32_t offset);
void     cc_write(uint32_t offset, uint32_t value);
uint32_t cc_read_id(void);

/* cc_driver.S (P6) */
int  cc_arm_pair(uint32_t d0, uint32_t d1);
int  cc_commit(uint32_t mask);
void ChronoCore_IRQHandler(void);
extern volatile uint32_t cc_rec[4];        /* {ch0 lo, ch0 hi, ch1 lo, ch1 hi} */
extern volatile uint32_t cc_irq_now[2];    /* counter at handler entry {lo, hi} */
extern volatile uint32_t cc_irq_count;
extern volatile uint32_t cc_irq_mask;
extern volatile uint32_t cc_irq_acked;

static inline uint64_t cc_join(uint32_t lo, uint32_t hi) { return ((uint64_t)hi << 32) | lo; }

/* Test clock helpers (deterministic: the counter moves only through STEP) */
static inline void cc_seed(uint64_t v)
{
    cc_write(CC_SEED_LO, (uint32_t)v);
    cc_write(CC_SEED_HI, (uint32_t)(v >> 32));
    cc_write(CC_LOAD, 1);
}
static inline uint64_t cc_now(void)
{
    cc_write(CC_SNAP, 1);
    return cc_join(cc_read(CC_SNAP_LO), cc_read(CC_SNAP_HI));
}
static inline uint64_t cc_done_tick(int ch)
{
    return ch == 0 ? cc_join(cc_read(CC_DONE0_LO), cc_read(CC_DONE0_HI))
                   : cc_join(cc_read(CC_DONE1_LO), cc_read(CC_DONE1_HI));
}
#endif
