/* Minimal ARM semihosting output (works under QEMU with -semihosting).
 * The CPU executes BKPT 0xAB; QEMU sees it and performs the request
 * (here: print a string, or exit) on the host. */
#ifndef WS_SEMIHOST_H
#define WS_SEMIHOST_H
#include <stdint.h>

void sh_puts(const char *s);                       /* print string            */
void sh_puthex(const char *label, uint32_t value); /* print "label0x%08X\n"   */
void sh_puthex64(const char *label, uint64_t value); /* "label0xHHHHHHHH_LLLLLLLL\n" (P6) */
void sh_putdec(const char *label, uint32_t value);   /* "label%u\n" (P6) */
void sh_exit(void);                                /* stop QEMU               */

#endif
