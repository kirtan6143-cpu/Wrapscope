/* Real-world timeout code from open-source embedded projects, ported into the
 * WrapScope routine form: return 1 when the code under test would stop waiting.
 * Each port keeps the original comparison exactly; only millis()/board_millis()
 * is replaced by the simulated counter ws_counter (a 32-bit up-counter, like millis()).
 *
 * Sources (upstream commits):
 *   TinyUSB hw/bsp/board.h board_delay()
 *     before fix : parent of 73c7db3 (2019-05-21)  while( board_millis() < start_ms + ms) {}
 *     first fix  : 73c7db3 "fix #72 address overflow with board_delay"
 *     final fix  : ce6976f "better fix for #72 millis overthrow"
 *   ArduinoCore-renesas libraries/Wire/Wire.cpp TwoWire::read_from()/write_to()
 *     before fix : d0354d4   timeout_ms = millis() + timeout_ms; while(millis() < timeout_ms ...
 *     fix        : 8c7071f (2023-11-26) "fixing millis rollover bug x2" (issue #195)
 *   Marlin src/core/millis_t.h (40a9575, 2026-12-19)
 *     ELAPSED(now, when)            = !(int32_t(when - now) > 0)
 *     ELAPSED(now, start, interval) = !((now - start) < interval)
 */
#include <stdint.h>
#include "ws_routines.h"
#include "ws_mailbox.h"

/* TinyUSB, before the fix: the loop runs while now < start + ms. */
int tinyusb_delay_2019(uint32_t start, uint32_t ms)
{
    uint32_t now = ws_counter;
    return !(now < start + ms);
}

/* TinyUSB, first fix (73c7db3). The original is a blocking function with two
 * loops; it is replayed here one poll at a time, with its state reset at the
 * start of every WrapScope case (new ws_mb.seq). */
int tinyusb_delay_fix1(uint32_t start, uint32_t ms)
{
    static uint32_t seen_seq = 0xFFFFFFFFu;
    static int phase;            /* 1: waiting for the overflow, 2: final wait */
    static uint64_t end_ms;
    uint32_t now = ws_counter;

    if (ws_mb.seq != seen_seq) {             /* function entry for this case */
        seen_seq = ws_mb.seq;
        if (ms == 0) { phase = 3; return 1; } /* if ( ms == 0 ) return;      */
        end_ms = (uint64_t)start;            /* end_ms = board_millis();     */
        end_ms += ms;
        if (end_ms > UINT32_MAX) {           /* about to overflow            */
            phase = 1;
            end_ms -= UINT32_MAX;            /* (applied after the first loop in the
                                                original; it does not depend on it) */
        } else {
            phase = 2;
        }
    }
    if (phase == 3) return 1;
    if (phase == 1) {
        if (now > ms) return 0;              /* while( board_millis() > ms ) {} */
        phase = 2;
    }
    return !((uint64_t)now < end_ms);        /* while( board_millis() < end_ms ) {} */
}

/* TinyUSB, final fix (ce6976f). */
int tinyusb_delay_fix2(uint32_t start, uint32_t ms)
{
    uint32_t now = ws_counter;
    return !(now - start < ms);
}

/* Arduino Renesas core Wire, before the fix: absolute deadline. */
int renesas_wire_2023(uint32_t start, uint32_t timeout_ms)
{
    uint32_t deadline = start + timeout_ms;  /* timeout_ms = millis() + timeout_ms; */
    uint32_t now = ws_counter;
    return !(now < deadline);                /* while(millis() < timeout_ms && ...) */
}

/* Arduino Renesas core Wire, after the fix (8c7071f). */
int renesas_wire_fixed(uint32_t start, uint32_t timeout_ms)
{
    uint32_t now = ws_counter;
    return !((now - start) < timeout_ms);
}

/* Marlin, two-argument form used as ELAPSED(now, next_ms) with next_ms = start + interval. */
int marlin_elapsed_when(uint32_t start, uint32_t interval)
{
    uint32_t when = start + interval;
    uint32_t now = ws_counter;
    return !((int32_t)(when - now) > 0);
}

/* Marlin, three-argument form ELAPSED(now, start, interval). */
int marlin_elapsed_interval(uint32_t start, uint32_t interval)
{
    uint32_t now = ws_counter;
    return !((now - start) < interval);
}
