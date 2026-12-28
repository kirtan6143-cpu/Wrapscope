/* Timeout routines under test, in C (spec section 6).
 * Every routine answers: "has at least `timeout` ticks passed since `start`?"
 * It reads the simulated hardware counter ws_counter as "now".
 * Compiled at -O1; up32_b1_deadline must keep its add / cmp / ite hi pattern
 * because WrapFix (P4) searches for it.
 */
#include <stdint.h>
#include "../ws_routines.h"

/* ---------- 32-bit up-counter ---------- */

/* CORRECT: modular subtraction gives the true elapsed time across a wrap. */
int up32_ok(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return (uint32_t)(now - start) >= timeout;
}

/* B1: absolute deadline. start + timeout can wrap to a small number,
 * so "now >= deadline" becomes true immediately (premature timeout). */
int up32_b1_deadline(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return now >= start + timeout;
}

/* B2: equality deadline. Works only if the exact deadline tick is observed;
 * if polling steps over it, the timeout is missed until the counter wraps. */
int up32_b2_equality(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return now == start + timeout;
}

/* B3: half-range violation. Treats the difference and the timeout as signed;
 * a timeout >= 2^31 becomes negative, so the check is true at once. */
int up32_b3_signed(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return (int32_t)(now - start) >= (int32_t)timeout;
}

/* B8: off-by-one. Uses > instead of >=, so it fires one poll late. */
int up32_b8_offbyone(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return (uint32_t)(now - start) > timeout;
}

/* ---------- 16-bit up-counter (e.g. a 16-bit hardware timer) ---------- */

/* CORRECT: the subtraction happens in 32 bits, so mask back to 16 bits. */
int up16_ok(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return ((now - start) & 0xFFFFu) >= timeout;
}

/* B4: width mismatch. Without the mask, a 16-bit wrap gives a huge
 * 32-bit difference (e.g. 0x0010 - 0xFFF0 = 0xFFFF0020): instant expiry. */
int up16_b4_nomask(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return (now - start) >= timeout;
}

/* ---------- 24-bit down-counter (models ARM SysTick, RELOAD = 0xFFFFFF) ---------- */

/* CORRECT: a down-counter's elapsed time is start - now, masked to 24 bits. */
int down24_ok(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return ((start - now) & 0xFFFFFFu) >= timeout;
}

/* B5: direction error. Treats SysTick as if it counted up. */
int down24_b5_direction(uint32_t start, uint32_t timeout)
{
    uint32_t now = ws_counter;
    return ((now - start) & 0xFFFFFFu) >= timeout;
}
