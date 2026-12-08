/*
 * ChronoCore: a rollover-safe timer peripheral, modelled for QEMU
 * (WrapScope project, RVCE CS234AI). Virtual prototype of proposed hardware.
 *
 * P5 skeleton (this file): identity register, 64-bit counter split into two
 * 32-bit words with an atomic snapshot latch, and the deterministic test
 * clock (SEED / LOAD / STEP). The two deadline channels, COMMIT/ACK state
 * machine and the IRQ are phase P6 (see docs/HANDOFF.md).
 *
 * Register map (32-bit, little-endian), base 0x40030000 on mps2-an385:
 *   0x00 ID        RO  0x31524843 ("CHR1")
 *   0x04 STATUS    RO  [1:0] armed, [3:2] done, [5:4] staged, [9:8] last commit result
 *   0x08 COMMIT    WO  P6
 *   0x0C ACK       WO  P6
 *   0x10 SNAP      WO  write 1: copy the whole 64-bit counter into the snapshot latch
 *   0x14 SNAP_LO   RO  snapshot bits 31..0
 *   0x18 SNAP_HI   RO  snapshot bits 63..32
 *   0x20 DELAY0    WO  P6        0x24/0x28 DONE0_LO/HI RO  P6
 *   0x30 DELAY1    WO  P6        0x34/0x38 DONE1_LO/HI RO  P6
 *   0x40 SEED_LO   RW  test only: low word to load
 *   0x44 SEED_HI   RW  test only: high word to load
 *   0x48 LOAD      WO  test only: write 1: counter = SEED_HI:SEED_LO
 *   0x4C STEP      WO  test only: advance the counter by the written number of ticks
 *
 * Counter: two 32-bit words. Each tick increments the low word; the
 * carry-out of the low word increments the high word (wraps mod 2^64).
 */
#include "qemu/osdep.h"
#include "qemu/log.h"
#include "qemu/module.h"
#include "hw/sysbus.h"
#include "hw/irq.h"
#include "migration/vmstate.h"
#include "qom/object.h"

#define TYPE_CHRONOCORE "chronocore"
OBJECT_DECLARE_SIMPLE_TYPE(ChronoCoreState, CHRONOCORE)

#define CHRONOCORE_ID 0x31524843u   /* bytes 'C','H','R','1' in little-endian order */

enum {
    R_ID = 0x00, R_STATUS = 0x04, R_COMMIT = 0x08, R_ACK = 0x0C,
    R_SNAP = 0x10, R_SNAP_LO = 0x14, R_SNAP_HI = 0x18,
    R_DELAY0 = 0x20, R_DONE0_LO = 0x24, R_DONE0_HI = 0x28,
    R_DELAY1 = 0x30, R_DONE1_LO = 0x34, R_DONE1_HI = 0x38,
    R_SEED_LO = 0x40, R_SEED_HI = 0x44, R_LOAD = 0x48, R_STEP = 0x4C,
};

struct ChronoCoreState {
    SysBusDevice parent_obj;
    MemoryRegion iomem;
    qemu_irq irq;            /* wired to the NVIC; driven in P6 */

    uint32_t count_lo;       /* counter bits 31..0  */
    uint32_t count_hi;       /* counter bits 63..32 */
    uint32_t snap_lo;        /* snapshot latch      */
    uint32_t snap_hi;
    uint32_t seed_lo;        /* test-clock seed     */
    uint32_t seed_hi;
};

/* Advance by n ticks: 32-bit add on the low word, carry-out into the high word.
 * This is exactly a two-stage adder: (lo + n) produces a 33-bit result whose
 * bit 32 is the carry into the high word. */
static void chronocore_advance(ChronoCoreState *s, uint32_t n)
{
    uint64_t sum = (uint64_t)s->count_lo + n;   /* 33-bit result */
    s->count_lo = (uint32_t)sum;
    s->count_hi += (uint32_t)(sum >> 32);       /* carry 0 or 1, wraps mod 2^32 */
}

static uint64_t chronocore_read(void *opaque, hwaddr offset, unsigned size)
{
    ChronoCoreState *s = CHRONOCORE(opaque);

    switch (offset) {
    case R_ID:      return CHRONOCORE_ID;
    case R_STATUS:  return 0;                    /* no channels yet (P6) */
    case R_SNAP_LO: return s->snap_lo;
    case R_SNAP_HI: return s->snap_hi;
    case R_SEED_LO: return s->seed_lo;
    case R_SEED_HI: return s->seed_hi;
    case R_DONE0_LO: case R_DONE0_HI: case R_DONE1_LO: case R_DONE1_HI:
        qemu_log_mask(LOG_UNIMP, "chronocore: read 0x%02" HWADDR_PRIx
                      " (deadline channels are phase P6)\n", offset);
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
        chronocore_advance(s, v);
        break;
    case R_COMMIT: case R_ACK: case R_DELAY0: case R_DELAY1:
        qemu_log_mask(LOG_UNIMP, "chronocore: write 0x%02" HWADDR_PRIx
                      " (deadline channels are phase P6)\n", offset);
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
}

static void chronocore_init(Object *obj)
{
    ChronoCoreState *s = CHRONOCORE(obj);
    SysBusDevice *sbd = SYS_BUS_DEVICE(obj);

    memory_region_init_io(&s->iomem, obj, &chronocore_ops, s, TYPE_CHRONOCORE, 0x100);
    sysbus_init_mmio(sbd, &s->iomem);
    sysbus_init_irq(sbd, &s->irq);
}

static const VMStateDescription vmstate_chronocore = {
    .name = TYPE_CHRONOCORE,
    .version_id = 1,
    .minimum_version_id = 1,
    .fields = (VMStateField[]) {
        VMSTATE_UINT32(count_lo, ChronoCoreState),
        VMSTATE_UINT32(count_hi, ChronoCoreState),
        VMSTATE_UINT32(snap_lo, ChronoCoreState),
        VMSTATE_UINT32(snap_hi, ChronoCoreState),
        VMSTATE_UINT32(seed_lo, ChronoCoreState),
        VMSTATE_UINT32(seed_hi, ChronoCoreState),
        VMSTATE_END_OF_LIST()
    }
};

static void chronocore_class_init(ObjectClass *klass, void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);

    dc->reset = chronocore_reset;
    dc->vmsd = &vmstate_chronocore;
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
