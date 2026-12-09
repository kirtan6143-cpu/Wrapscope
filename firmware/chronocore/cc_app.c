/* P6 gate 2: ChronoCore application in embedded C (+ Thumb-2 driver/handler).
 *
 * The same numbers as the P1 rollover bug (start 0xFFFFFF00, timeout 500), but the
 * firmware never builds an absolute deadline: it hands the peripheral two DURATIONS.
 *
 *   1. seed the counter at 0x00000000_FFFFFF00, enable IRQ 31 in the NVIC
 *   2. cc_arm_pair(500, 500): both channels start from ONE counter sample
 *   3. cpsid i (mask interrupts), STEP 500 -> both DONE, IRQ 31 pending
 *   4. STEP 20 more (a deliberate 20-tick service delay), cpsie i
 *   5. the assembly handler SNAPs the counter, copies both records, ACKs both
 *   6. service delay = served - expiry = 20 for each channel; IRQ cleared
 * Prints "CC ..." lines and GATE2: PASS / FAIL.
 */
#include <stdint.h>
#include "../semihost.h"
#include "cc_driver.h"

static int ok = 1;

static void expect32(const char *label, uint32_t got, uint32_t want)
{
    sh_puthex(label, got);
    if (got != want) { sh_puthex("   MISMATCH, expected ", want); ok = 0; }
}

static void expect64(const char *label, uint64_t got, uint64_t want)
{
    sh_puthex64(label, got);
    if (got != want) { sh_puthex64("   MISMATCH, expected ", want); ok = 0; }
}

int main(void)
{
    const uint64_t start = 0x00000000FFFFFF00ull;
    const uint32_t timeout = 500, service_delay = 20;

    sh_puts("CC gate 2: two 500-tick timeouts armed across the 32-bit rollover\n");
    expect32("CC ID                 = ", cc_read_id(), 0x31524843u);

    cc_seed(start);
    NVIC_ICPR0 = 1u << CC_IRQ;          /* nothing stale pending        */
    NVIC_ISER0 = 1u << CC_IRQ;          /* enable ChronoCore IRQ 31     */

    uint64_t armed_at = cc_now();
    int rc = cc_arm_pair(timeout, timeout);
    expect64("CC armed at           = ", armed_at, start);
    expect32("CC commit result      = ", (uint32_t)rc, CC_OK);
    expect32("CC STATUS armed mask  = ", CC_ST_ARMED(cc_read(CC_STATUS)), 3u);

    __asm__ volatile ("cpsid i" ::: "memory");     /* mask interrupts (PRIMASK = 1) */
    cc_write(CC_STEP, timeout);                    /* both deadlines reached         */
    uint32_t st = cc_read(CC_STATUS);
    expect32("CC STATUS done mask   = ", CC_ST_DONE(st), 3u);
    expect32("CC IRQ 31 pending     = ", (NVIC_ISPR0 >> CC_IRQ) & 1u, 1u);
    expect32("CC handler entries    = ", cc_irq_count, 0u);   /* masked: not yet served */
    cc_write(CC_STEP, service_delay);              /* deliberate 20-tick service delay */
    __asm__ volatile ("cpsie i\n\tisb" ::: "memory");   /* unmask -> handler runs now */

    uint64_t rec0 = cc_join(cc_rec[0], cc_rec[1]);
    uint64_t rec1 = cc_join(cc_rec[2], cc_rec[3]);
    uint64_t served = cc_join(cc_irq_now[0], cc_irq_now[1]);
    expect32("CC handler entries    = ", cc_irq_count, 1u);
    expect32("CC handler acked mask = ", cc_irq_acked, 3u);
    expect64("CC record ch0         = ", rec0, 0x00000001000000F4ull);
    expect64("CC record ch1         = ", rec1, 0x00000001000000F4ull);
    expect64("CC served at          = ", served, 0x0000000100000108ull);

    uint32_t delay0 = (uint32_t)(served - rec0);   /* 64-bit subtract: no rollover issue */
    uint32_t delay1 = (uint32_t)(served - rec1);
    sh_putdec("CC service delay ch0  = ", delay0);
    sh_putdec("CC service delay ch1  = ", delay1);
    if (delay0 != service_delay || delay1 != service_delay) ok = 0;

    st = cc_read(CC_STATUS);
    expect32("CC STATUS after ACK   = ", st & 0xFFu, 0u);
    expect32("CC IRQ 31 pending now = ", (NVIC_ISPR0 >> CC_IRQ) & 1u, 0u);

    sh_putdec("CC timeline: armed +", 0);
    sh_putdec("CC timeline: pending +", (uint32_t)(rec0 - armed_at));
    sh_putdec("CC timeline: served +", (uint32_t)(served - armed_at));

    sh_puts(ok ? "GATE2: PASS\n" : "GATE2: FAIL\n");
    sh_exit();
    return 0;
}
