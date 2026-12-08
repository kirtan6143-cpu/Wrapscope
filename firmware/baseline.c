/* P1 baseline: the verified 0-vs-500 rollover experiment.
 *
 * g_ticks plays the role of a 32-bit tick counter. Normally it starts at 0.
 * The WrapScope baseline script uses GDB to set it to 0xFFFFFF00 (just
 * before rollover) before main() runs the two timeout routines.
 *
 * Built at -O1 so the compiled instructions match the pattern WrapFix
 * will later search for.
 */
#include <stdint.h>
#include "semihost.h"

volatile uint32_t g_ticks = 0;

/* BUGGY (bug class B1): compares absolute times; start + timeout can wrap. */
int expired_bad(uint32_t start, uint32_t timeout)
{
    uint32_t now = g_ticks;
    return now >= start + timeout;
}

/* CORRECT: modular subtraction gives true elapsed time across a wrap. */
int expired_good(uint32_t start, uint32_t timeout)
{
    uint32_t now = g_ticks;
    return (uint32_t)(now - start) >= timeout;
}

/* Advance simulated time one tick per check and count how long we waited.
 * Stops after 100000 ticks so a hang is reported instead of looping forever. */
static uint32_t ticks_waited(int (*expired)(uint32_t, uint32_t), uint32_t timeout)
{
    uint32_t start = g_ticks;
    uint32_t waited = 0;
    while (!expired(start, timeout) && waited < 100000u) {
        g_ticks++;
        waited++;
    }
    g_ticks = start;            /* restore so both routines see the same start */
    return waited;
}

int main(void)
{
    sh_puthex("start tick  = ", g_ticks);
    sh_puthex("bad  waited = ", ticks_waited(expired_bad, 500));
    sh_puthex("good waited = ", ticks_waited(expired_good, 500));
    sh_exit();
    return 0;
}
