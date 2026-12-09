/*
 * ChronoCore: a rollover-safe timer peripheral, modelled for QEMU
 * (WrapScope project, RVCE CS234AI). Virtual prototype of proposed hardware.
 *
 * P5 (gate 1): identity register, 64-bit counter split into two 32-bit words
 * with an atomic snapshot latch, and the deterministic test clock
 * (SEED / LOAD / STEP).
 * P6 (gate 2): two deadline channels armed by DURATION (never by an absolute
 * deadline), an all-or-none COMMIT, sticky DONE records that keep the exact
 * expiry tick until acknowledged, write-1-to-clear ACK, and a level IRQ.
 * Full behaviour: spec/INTERFACE.md section 9.
 *
 * Register map (32-bit, little-endian), base 0x40030000 on mps2-an385, IRQ 31:
 *   0x00 ID        RO  0x31524843 ("CHR1")
 *   0x04 STATUS    RO  [1:0] armed mask, [3:2] done mask, [5:4] staged mask,
 *                      [9:8] result of the last COMMIT (0 ok, 1 bad mask, 2 busy, 3 missing duration)
 *   0x08 COMMIT    WO  channel mask (1, 2 or 3): arm the selected channels together
 *   0x0C ACK       WO  write 1 to bit n: channel n DONE -> IDLE (other states ignored)
 *   0x10 SNAP      WO  write 1: copy the whole 64-bit counter into the snapshot latch
 *   0x14 SNAP_LO   RO  snapshot bits 31..0
 *   0x18 SNAP_HI   RO  snapshot bits 63..32
 *   0x20 DELAY0    WO  channel 0 duration in ticks; marks channel 0 staged
 *   0x24 DONE0_LO  RO  channel 0 expiry tick bits 31..0  (stable while DONE)
 *   0x28 DONE0_HI  RO  channel 0 expiry tick bits 63..32
 *   0x30 DELAY1    WO  channel 1 duration; marks channel 1 staged
 *   0x34 DONE1_LO  RO  channel 1 expiry tick bits 31..0
 *   0x38 DONE1_HI  RO  channel 1 expiry tick bits 63..32
 *   0x40 SEED_LO   RW  test only: low word to load
 *   0x44 SEED_HI   RW  test only: high word to load
 *   0x48 LOAD      WO  test only: write 1: counter = SEED_HI:SEED_LO
 *   0x4C STEP      WO  test only: advance the counter by the written number of ticks
 *
 * Counter: two 32-bit words. Each tick increments the low word; the
 * carry-out of the low word increments the high word (wraps mod 2^64).
 *
 * Test-only fault injection (for the P6 sabotage test, checklist A2):
 *   -global chronocore.fault-partial-commit=on   COMMIT arms the channels it can and
 *   reports success instead of rejecting the whole request. Default off.
 */
#include "qemu/osdep.h"
#include "qemu/log.h"
#include "qemu/module.h"
#include "hw/sysbus.h"
#include "hw/irq.h"
#include "hw/qdev-properties.h"
#include "migration/vmstate.h"
#include "qom/object.h"

#define TYPE_CHRONOCORE "chronocore"
OBJECT_DECLARE_SIMPLE_TYPE(ChronoCoreState, CHRONOCORE)

#define CHRONOCORE_ID 0x31524843u   /* bytes 'C','H','R','1' in little-endian order */
#define CC_CHANNELS   2

enum {
    R_ID = 0x00, R_STATUS = 0x04, R_COMMIT = 0x08, R_ACK = 0x0C,
    R_SNAP = 0x10, R_SNAP_LO = 0x14, R_SNAP_HI = 0x18,
    R_DELAY0 = 0x20, R_DONE0_LO = 0x24, R_DONE0_HI = 0x28,
    R_DELAY1 = 0x30, R_DONE1_LO = 0x34, R_DONE1_HI = 0x38,
    R_SEED_LO = 0x40, R_SEED_HI = 0x44, R_LOAD = 0x48, R_STEP = 0x4C,
};

/* Channel states */
enum { CH_IDLE = 0, CH_ARMED = 1, CH_DONE = 2 };

/* COMMIT result codes, STATUS[9:8]; checked in this order */
enum { CR_OK = 0, CR_BAD_MASK = 1, CR_BUSY = 2, CR_MISSING = 3 };

typedef struct {
    uint32_t state;          /* CH_IDLE / CH_ARMED / CH_DONE                   */
    uint32_t staged;         /* 1 = a duration was written since the last commit */
    uint32_t delay;          /* staged duration                                */
    uint32_t dl_lo, dl_hi;   /* absolute deadline, computed by HARDWARE        */
    uint32_t done_lo, done_hi; /* expiry tick record, stable until ACK         */
} ChronoChannel;

struct ChronoCoreState {
    SysBusDevice parent_obj;
    MemoryRegion iomem;
    qemu_irq irq;            /* NVIC line 31: level = DONE0 | DONE1 */

    uint32_t count_lo;       /* counter bits 31..0  */
    uint32_t count_hi;       /* counter bits 63..32 */
    uint32_t snap_lo;        /* snapshot latch      */
    uint32_t snap_hi;
    uint32_t seed_lo;        /* test-clock seed     */
    uint32_t seed_hi;
    uint32_t last_commit;    /* STATUS[9:8]         */
    ChronoChannel ch[CC_CHANNELS];

    bool fault_partial_commit;   /* test-only fault injection (sabotage) */
};

static inline uint64_t cc_count64(ChronoCoreState *s)
{
    return ((uint64_t)s->count_hi << 32) | s->count_lo;
}

/* Advance by n ticks: 32-bit add on the low word, carry-out into the high word.
 * This is exactly a two-stage adder: (lo + n) produces a 33-bit result whose
 * bit 32 is the carry into the high word. */
static void chronocore_add_carry(uint32_t *lo, uint32_t *hi, uint32_t n)
{
    uint64_t sum = (uint64_t)*lo + n;           /* 33-bit result */
    *lo = (uint32_t)sum;
    *hi += (uint32_t)(sum >> 32);               /* carry 0 or 1, wraps mod 2^32 */
}

static void chronocore_update_irq(ChronoCoreState *s)
{
    int level = 0;
    for (int i = 0; i < CC_CHANNELS; i++) {
        level |= (s->ch[i].state == CH_DONE);
    }
    qemu_set_irq(s->irq, level);
}

static uint32_t chronocore_status(ChronoCoreState *s)
{
    uint32_t armed = 0, done = 0, staged = 0;
    for (int i = 0; i < CC_CHANNELS; i++) {
        armed  |= (s->ch[i].state == CH_ARMED) << i;
        done   |= (s->ch[i].state == CH_DONE) << i;
        staged |= (s->ch[i].staged ? 1u : 0u) << i;
    }
    return armed | (done << 2) | (staged << 4) | ((s->last_commit & 3) << 8);
}

static void chronocore_expire(ChronoChannel *c, uint32_t lo, uint32_t hi)
{
    c->state = CH_DONE;          /* sticky until ACK */
    c->done_lo = lo;
    c->done_hi = hi;
}

/* COMMIT: validation, ONE counter sample shared by all selected channels,
 * and the state change happen together, or nothing changes at all. */
static void chronocore_commit(ChronoCoreState *s, uint32_t v)
{
    uint32_t mask = v;
    uint32_t result = CR_OK;

    if (mask < 1 || mask > 3) {
        result = CR_BAD_MASK;
    } else {
        for (int i = 0; i < CC_CHANNELS && result == CR_OK; i++) {
            if ((mask >> i & 1) && s->ch[i].state != CH_IDLE) {
                result = CR_BUSY;
            }
        }
        for (int i = 0; i < CC_CHANNELS && result == CR_OK; i++) {
            if ((mask >> i & 1) && !s->ch[i].staged) {
                result = CR_MISSING;
            }
        }
    }

    if (result != CR_OK && s->fault_partial_commit && result != CR_BAD_MASK) {
        /* SABOTAGE (test only): arm whatever can be armed and claim success. */
        uint32_t ok_mask = 0;
        for (int i = 0; i < CC_CHANNELS; i++) {
            if ((mask >> i & 1) && s->ch[i].state == CH_IDLE && s->ch[i].staged) {
                ok_mask |= 1u << i;
            }
        }
        mask = ok_mask;
        result = CR_OK;
    }

    s->last_commit = result;
    if (result != CR_OK) {
        qemu_log_mask(LOG_GUEST_ERROR, "chronocore: COMMIT 0x%x rejected (code %u)\n", v, result);
        return;
    }

    const uint32_t S_lo = s->count_lo, S_hi = s->count_hi;   /* the shared start sample */
    for (int i = 0; i < CC_CHANNELS; i++) {
        ChronoChannel *c = &s->ch[i];
        if (!(mask >> i & 1)) {
            continue;
        }
        c->staged = 0;
        c->dl_lo = S_lo;
        c->dl_hi = S_hi;
        chronocore_add_carry(&c->dl_lo, &c->dl_hi, c->delay);  /* deadline = S + d, 33-bit add */
        if (c->delay == 0) {
            chronocore_expire(c, S_lo, S_hi);                  /* duration 0: done at S */
        } else {
            c->state = CH_ARMED;
        }
    }
    chronocore_update_irq(s);
}

/* STEP n: move the counter through every deadline it crosses, so a deadline
 * inside a big step still records its exact expiry tick. */
static void chronocore_step(ChronoCoreState *s, uint32_t n)
{
    const uint64_t now = cc_count64(s);
    for (int i = 0; i < CC_CHANNELS; i++) {
        ChronoChannel *c = &s->ch[i];
        if (c->state != CH_ARMED) {
            continue;
        }
        uint64_t deadline = ((uint64_t)c->dl_hi << 32) | c->dl_lo;
        /* Ticks until the counter equals the deadline (64-bit modular). Expiry
         * happens on a TICK: remaining == 0 means the test-only LOAD jumped the
         * counter exactly onto the deadline, which is not a tick, so the channel
         * waits for the next time a tick reaches it (spec 9.4; found by cc_diff). */
        uint64_t remaining = deadline - now;
        if (remaining != 0 && remaining <= n) {
            chronocore_expire(c, c->dl_lo, c->dl_hi);
        }
    }
    chronocore_add_carry(&s->count_lo, &s->count_hi, n);
    chronocore_update_irq(s);
}

static void chronocore_ack(ChronoCoreState *s, uint32_t v)
{
    for (int i = 0; i < CC_CHANNELS; i++) {
        if ((v >> i & 1) && s->ch[i].state == CH_DONE) {
            s->ch[i].state = CH_IDLE;         /* record stays readable, no longer guaranteed */
        }
    }
    chronocore_update_irq(s);
}

static uint64_t chronocore_read(void *opaque, hwaddr offset, unsigned size)
{
    ChronoCoreState *s = CHRONOCORE(opaque);

    switch (offset) {
    case R_ID:       return CHRONOCORE_ID;
    case R_STATUS:   return chronocore_status(s);
    case R_SNAP_LO:  return s->snap_lo;
    case R_SNAP_HI:  return s->snap_hi;
    case R_SEED_LO:  return s->seed_lo;
    case R_SEED_HI:  return s->seed_hi;
    case R_DONE0_LO: return s->ch[0].done_lo;
    case R_DONE0_HI: return s->ch[0].done_hi;
    case R_DONE1_LO: return s->ch[1].done_lo;
    case R_DONE1_HI: return s->ch[1].done_hi;
    case R_COMMIT: case R_ACK: case R_SNAP: case R_DELAY0: case R_DELAY1:
    case R_LOAD: case R_STEP:
        qemu_log_mask(LOG_GUEST_ERROR, "chronocore: read from write-only offset 0x%02"
                      HWADDR_PRIx "\n", offset);
        return 0;
    default:
        qemu_log_mask(LOG_GUEST_ERROR, "chronocore: read from undefined offset 0x%02"
                      HWADDR_PRIx "\n", offset);
        return 0;
    }
}

static void chronocore_write(void *opaque, hwaddr offset, uint64_t value, unsigned size)
{
    ChronoCoreState *s = CHRONOCORE(opaque);
    uint32_t v = (uint32_t)value;

    switch (offset) {
    case R_SNAP:
        if (v & 1) {                 /* both words copied in one bus transaction */
            s->snap_lo = s->count_lo;
            s->snap_hi = s->count_hi;
        }
        break;
    case R_SEED_LO: s->seed_lo = v; break;
    case R_SEED_HI: s->seed_hi = v; break;
    case R_LOAD:
        if (v & 1) {
            s->count_lo = s->seed_lo;
            s->count_hi = s->seed_hi;
        }
        break;
    case R_STEP:
        chronocore_step(s, v);
        break;
    case R_DELAY0:
    case R_DELAY1: {
        ChronoChannel *c = &s->ch[offset == R_DELAY0 ? 0 : 1];
        c->delay = v;
        c->staged = 1;
        break;
    }
    case R_COMMIT:
        chronocore_commit(s, v);
        break;
    case R_ACK:
        chronocore_ack(s, v);
        break;
    default:
        qemu_log_mask(LOG_GUEST_ERROR, "chronocore: write to read-only or undefined offset 0x%02"
                      HWADDR_PRIx "\n", offset);
        break;
    }
}

static const MemoryRegionOps chronocore_ops = {
    .read = chronocore_read,
    .write = chronocore_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 4,      /* 32-bit registers only */
    .valid.max_access_size = 4,
};

static void chronocore_reset(DeviceState *dev)
{
    ChronoCoreState *s = CHRONOCORE(dev);

    s->count_lo = s->count_hi = 0;
    s->snap_lo = s->snap_hi = 0;
    s->seed_lo = s->seed_hi = 0;
    s->last_commit = CR_OK;
    memset(s->ch, 0, sizeof(s->ch));
    chronocore_update_irq(s);
}

static void chronocore_init(Object *obj)
{
    ChronoCoreState *s = CHRONOCORE(obj);
    SysBusDevice *sbd = SYS_BUS_DEVICE(obj);

    memory_region_init_io(&s->iomem, obj, &chronocore_ops, s, TYPE_CHRONOCORE, 0x100);
    sysbus_init_mmio(sbd, &s->iomem);
    sysbus_init_irq(sbd, &s->irq);
}

static const VMStateDescription vmstate_chronocore_channel = {
    .name = TYPE_CHRONOCORE "-channel",
    .version_id = 1,
    .minimum_version_id = 1,
    .fields = (VMStateField[]) {
        VMSTATE_UINT32(state, ChronoChannel),
        VMSTATE_UINT32(staged, ChronoChannel),
        VMSTATE_UINT32(delay, ChronoChannel),
        VMSTATE_UINT32(dl_lo, ChronoChannel),
        VMSTATE_UINT32(dl_hi, ChronoChannel),
        VMSTATE_UINT32(done_lo, ChronoChannel),
        VMSTATE_UINT32(done_hi, ChronoChannel),
        VMSTATE_END_OF_LIST()
    }
};

static const VMStateDescription vmstate_chronocore = {
    .name = TYPE_CHRONOCORE,
    .version_id = 2,
    .minimum_version_id = 2,
    .fields = (VMStateField[]) {
        VMSTATE_UINT32(count_lo, ChronoCoreState),
        VMSTATE_UINT32(count_hi, ChronoCoreState),
        VMSTATE_UINT32(snap_lo, ChronoCoreState),
        VMSTATE_UINT32(snap_hi, ChronoCoreState),
        VMSTATE_UINT32(seed_lo, ChronoCoreState),
        VMSTATE_UINT32(seed_hi, ChronoCoreState),
        VMSTATE_UINT32(last_commit, ChronoCoreState),
        VMSTATE_STRUCT_ARRAY(ch, ChronoCoreState, CC_CHANNELS, 1,
                             vmstate_chronocore_channel, ChronoChannel),
        VMSTATE_END_OF_LIST()
    }
};

static Property chronocore_properties[] = {
    DEFINE_PROP_BOOL("fault-partial-commit", ChronoCoreState, fault_partial_commit, false),
    DEFINE_PROP_END_OF_LIST()
};

static void chronocore_class_init(ObjectClass *klass, void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);

    dc->reset = chronocore_reset;
    dc->vmsd = &vmstate_chronocore;
    device_class_set_props(dc, chronocore_properties);
}

static const TypeInfo chronocore_info = {
    .name = TYPE_CHRONOCORE,
    .parent = TYPE_SYS_BUS_DEVICE,
    .instance_size = sizeof(ChronoCoreState),
    .instance_init = chronocore_init,
    .class_init = chronocore_class_init,
};

static void chronocore_register_types(void)
{
    type_register_static(&chronocore_info);
}

type_init(chronocore_register_types)
