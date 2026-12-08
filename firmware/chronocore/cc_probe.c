/* P5 probe: proves the emulated Cortex-M3 can talk to the ChronoCore device.
 *
 *  1. Gate 1: read the ID register with an LDR (expects 0x31524843, "CHR1").
 *  2. Counter carry across the two 32-bit words, using the test clock:
 *       seed = 0x00000000_FFFFFF00, step 500 -> 0x00000001_000000F4
 *     (the same numbers as the 0-vs-500 rollover bug, now handled by hardware).
 *  3. Snapshot latch: SNAP copies both words at once; stepping afterwards
 *     must NOT change the snapshot until SNAP is written again.
 *  4. Undefined offset 0x5C reads as 0 (QEMU logs a guest error, no crash).
 * Prints "CC <name> = 0x...." lines and a final PROBE: PASS/FAIL line.
 */
#include <stdint.h>
#include "../semihost.h"

uint32_t cc_read(uint32_t offset);
void cc_write(uint32_t offset, uint32_t value);
uint32_t cc_read_id(void);

enum { R_ID = 0x00, R_STATUS = 0x04, R_SNAP = 0x10, R_SNAP_LO = 0x14, R_SNAP_HI = 0x18,
       R_SEED_LO = 0x40, R_SEED_HI = 0x44, R_LOAD = 0x48, R_STEP = 0x4C };

static int ok = 1;

static void expect(const char *label, uint32_t got, uint32_t want)
{
    sh_puthex(label, got);
    if (got != want) {
        sh_puthex("   MISMATCH, expected ", want);
        ok = 0;
    }
}

int main(void)
{
    expect("CC ID            = ", cc_read_id(), 0x31524843u);
    expect("CC STATUS        = ", cc_read(R_STATUS), 0u);

    /* Counter carry: 0x00000000_FFFFFF00 + 500 = 0x00000001_000000F4 */
    cc_write(R_SEED_LO, 0xFFFFFF00u);
    cc_write(R_SEED_HI, 0x00000000u);
    cc_write(R_LOAD, 1);
    cc_write(R_STEP, 500);
    cc_write(R_SNAP, 1);
    expect("CC SNAP_LO       = ", cc_read(R_SNAP_LO), 0x000000F4u);
    expect("CC SNAP_HI       = ", cc_read(R_SNAP_HI), 0x00000001u);

    /* The latch holds: stepping again must not change the snapshot. */
    cc_write(R_STEP, 7);
    expect("CC SNAP_LO held  = ", cc_read(R_SNAP_LO), 0x000000F4u);
    cc_write(R_SNAP, 1);
    expect("CC SNAP_LO new   = ", cc_read(R_SNAP_LO), 0x000000FBu);

    /* Full 64-bit wrap: 0xFFFFFFFF_FFFFFFFF + 1 = 0 */
    cc_write(R_SEED_LO, 0xFFFFFFFFu);
    cc_write(R_SEED_HI, 0xFFFFFFFFu);
    cc_write(R_LOAD, 1);
    cc_write(R_STEP, 1);
    cc_write(R_SNAP, 1);
    expect("CC 64-bit wrap LO= ", cc_read(R_SNAP_LO), 0u);
    expect("CC 64-bit wrap HI= ", cc_read(R_SNAP_HI), 0u);

    /* Undefined register: reads as 0, device logs a guest error. */
    expect("CC undefined 0x5C= ", cc_read(0x5C), 0u);

    sh_puts(ok ? "PROBE: PASS\n" : "PROBE: FAIL\n");
    sh_exit();
    return 0;
}
