/* WrapScope mailbox: the RAM struct the harness reads and writes through GDB.
 * Layout is fixed by spec/INTERFACE.md section 7. The _Static_asserts make the
 * build fail if anyone changes the order or size of a field by accident. */
#ifndef WS_MAILBOX_H
#define WS_MAILBOX_H
#include <stdint.h>
#include <stddef.h>

#define WS_MAGIC    0x424D5357u   /* "WSMB" read as little-endian bytes */
#define WS_VERSION  1u

enum {
    WS_STATUS_FIRED       = 0,
    WS_STATUS_HANG        = 1,
    WS_STATUS_BAD_ROUTINE = 2,
    WS_STATUS_READ_OK     = 3,
};

typedef struct {
    uint32_t magic;        /* 0x424D5357 ("WSMB") set by firmware at boot   */
    uint32_t version;      /* 1                                              */
    uint32_t seq;          /* harness increments to request a new case       */
    uint32_t ack;          /* firmware sets ack = seq when the case is done  */
    uint32_t routine_id;   /* from spec section 6                            */
    uint32_t origin;       /* timeout api: counter start value               */
    uint32_t timeout;
    uint32_t poll_step;
    uint32_t max_ticks;
    uint32_t origin64_lo;  /* read64 api                                     */
    uint32_t origin64_hi;
    uint32_t inject;       /* read64 api: 1 = inject one tick between loads  */
    uint32_t status;       /* out: 0 FIRED, 1 HANG, 2 BAD_ROUTINE, 3 READ_OK */
    uint32_t fired_after;  /* out: timeout api                               */
    uint32_t value_lo;     /* out: read64 api                                */
    uint32_t value_hi;
} ws_mailbox_t;

_Static_assert(offsetof(ws_mailbox_t, magic)       ==  0, "spec 7: magic");
_Static_assert(offsetof(ws_mailbox_t, version)     ==  4, "spec 7: version");
_Static_assert(offsetof(ws_mailbox_t, seq)         ==  8, "spec 7: seq");
_Static_assert(offsetof(ws_mailbox_t, ack)         == 12, "spec 7: ack");
_Static_assert(offsetof(ws_mailbox_t, routine_id)  == 16, "spec 7: routine_id");
_Static_assert(offsetof(ws_mailbox_t, origin)      == 20, "spec 7: origin");
_Static_assert(offsetof(ws_mailbox_t, timeout)     == 24, "spec 7: timeout");
_Static_assert(offsetof(ws_mailbox_t, poll_step)   == 28, "spec 7: poll_step");
_Static_assert(offsetof(ws_mailbox_t, max_ticks)   == 32, "spec 7: max_ticks");
_Static_assert(offsetof(ws_mailbox_t, origin64_lo) == 36, "spec 7: origin64_lo");
_Static_assert(offsetof(ws_mailbox_t, origin64_hi) == 40, "spec 7: origin64_hi");
_Static_assert(offsetof(ws_mailbox_t, inject)      == 44, "spec 7: inject");
_Static_assert(offsetof(ws_mailbox_t, status)      == 48, "spec 7: status");
_Static_assert(offsetof(ws_mailbox_t, fired_after) == 52, "spec 7: fired_after");
_Static_assert(offsetof(ws_mailbox_t, value_lo)    == 56, "spec 7: value_lo");
_Static_assert(offsetof(ws_mailbox_t, value_hi)    == 60, "spec 7: value_hi");
_Static_assert(sizeof(ws_mailbox_t)                == 64, "spec 7: size");

extern volatile ws_mailbox_t ws_mb;

void ws_ready(void);      /* harness breakpoint: firmware booted, mailbox valid */
void ws_case_done(void);  /* harness breakpoint: one case finished              */

#endif
