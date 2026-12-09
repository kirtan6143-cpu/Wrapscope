/* P6 differential test firmware: replays a register-operation script against
 * ChronoCore and prints every value it reads. harness/cc_model.py (an independent
 * Python model written from spec section 9) replays the same script; any difference
 * is a bug in one of the two.
 *
 * The script is placed in RAM by QEMU before reset:
 *   -device loader,file=ops.bin,addr=0x20200000,force-raw=on
 * Format (little-endian u32): 'CCFZ' magic, count, then count x {kind, offset, value}
 *   kind 0 = STR value -> ChronoCore[offset]
 *   kind 1 = LDR ChronoCore[offset] and print it as "R0x<value>"
 * Interrupts stay disabled in the NVIC; the IRQ path is tested by cc_app.c.
 */
#include <stdint.h>
#include "../semihost.h"
#include "cc_driver.h"

#define FUZZ_ADDR  0x20200000u
#define FUZZ_MAGIC 0x5A464343u    /* "CCFZ" */

int main(void)
{
    const volatile uint32_t *p = (const volatile uint32_t *)FUZZ_ADDR;
    if (p[0] != FUZZ_MAGIC) {
        sh_puthex("FUZZ: no script at 0x20200000, magic = ", p[0]);
        sh_exit();
        return 0;
    }
    uint32_t n = p[1];
    p += 2;
    for (uint32_t i = 0; i < n; i++, p += 3) {
        if (p[0] == 0) cc_write(p[1], p[2]);
        else           sh_puthex("R", cc_read(p[1]));
    }
    sh_putdec("FUZZ: done ops = ", n);
    sh_exit();
    return 0;
}
