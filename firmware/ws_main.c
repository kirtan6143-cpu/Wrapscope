/* WrapScope test runner firmware.
 *
 * Boots, publishes the mailbox, then serves test cases forever:
 *   wait until the harness bumps ws_mb.seq
 *   -> run the requested routine using the exact loop in spec section 2
 *   -> write the result, set ack = seq, call ws_case_done()
 * The harness (GDB) stops at ws_case_done(), reads the result, writes the
 * next case and continues. QEMU is never restarted between cases.
 */
#include <stdint.h>
#include "ws_mailbox.h"
#include "ws_routines.h"
#include "ws_routines_gen.h"

volatile ws_mailbox_t ws_mb;
volatile uint32_t ws_counter;
volatile uint32_t ws_time_lo;
volatile uint32_t ws_time_hi;

/* Kept out-of-line so GDB can put breakpoints on them. */
__attribute__((noinline)) void ws_ready(void)     { __asm__ volatile ("nop"); }
__attribute__((noinline)) void ws_case_done(void) { __asm__ volatile ("nop"); }

static const ws_routine_t *find_routine(uint32_t id)
{
    for (uint32_t i = 0; i < WS_ROUTINE_COUNT; i++)
        if (ws_routines[i].id == id) return &ws_routines[i];
    return 0;
}

/* Spec section 2: the timeout case loop. t is the true elapsed time (never wraps). */
static void run_timeout_case(const ws_routine_t *r)
{
    const uint32_t mask    = r->mask;
    const uint32_t timeout = ws_mb.timeout;
    const uint32_t step    = ws_mb.poll_step;
    const uint64_t max     = ws_mb.max_ticks;

    ws_counter = ws_mb.origin & mask;
    const uint32_t start = ws_counter;
    uint64_t t = 0;

    for (;;) {
        if (r->timeout_fn(start, timeout)) {
            ws_mb.status = WS_STATUS_FIRED;
            ws_mb.fired_after = (uint32_t)t;
            return;
        }
        if (t + step > max) {
            ws_mb.status = WS_STATUS_HANG;
            ws_mb.fired_after = (uint32_t)t;
            return;
        }
        if (r->dir == WS_UP) ws_counter = (ws_counter + step) & mask;
        else                 ws_counter = (ws_counter - step) & mask;
        t += step;
    }
}

/* Spec section 3: the read64 case. The harness injects the tick (if asked)
 * through a breakpoint inside the routine; the firmware only sets the time. */
static void run_read64_case(const ws_routine_t *r)
{
    ws_time_lo = ws_mb.origin64_lo;
    ws_time_hi = ws_mb.origin64_hi;
    uint64_t v = r->read64_fn();
    ws_mb.value_lo = (uint32_t)v;
    ws_mb.value_hi = (uint32_t)(v >> 32);
    ws_mb.status = WS_STATUS_READ_OK;
}

int main(void)
{
    ws_mb.seq = 0;
    ws_mb.ack = 0;
    ws_mb.version = WS_VERSION;
    ws_mb.magic = WS_MAGIC;
    ws_ready();

    for (;;) {
        while (ws_mb.seq == ws_mb.ack) { /* wait for the harness */ }

#ifdef WS_TEST_NEVER_ANSWER
        for (;;) { }                    /* negative-test build: simulate a frozen device */
#endif
        const ws_routine_t *r = find_routine(ws_mb.routine_id);
        ws_mb.fired_after = 0;
        ws_mb.value_lo = 0;
        ws_mb.value_hi = 0;
        if (!r)                              ws_mb.status = WS_STATUS_BAD_ROUTINE;
        else if (r->api == WS_API_TIMEOUT)   run_timeout_case(r);
        else                                 run_read64_case(r);

        ws_mb.ack = ws_mb.seq;
        ws_case_done();
    }
}
