#include "semihost.h"

#define SYS_WRITE0           0x04u
#define SYS_EXIT             0x18u
#define ADP_STOPPED_APP_EXIT 0x20026u

static void sh_call(uint32_t op, const void *arg)
{
    register uint32_t r0 __asm__("r0") = op;
    register const void *r1 __asm__("r1") = arg;
    __asm__ volatile ("bkpt 0xAB" : "+r"(r0) : "r"(r1) : "memory");
}

void sh_puts(const char *s) { sh_call(SYS_WRITE0, s); }

void sh_puthex(const char *label, uint32_t value)
{
    char buf[96];
    int i = 0;
    while (*label && i < 80) buf[i++] = *label++;
    buf[i++] = '0';
    buf[i++] = 'x';
    for (int k = 7; k >= 0; k--) {
        uint32_t nib = (value >> (k * 4)) & 0xFu;
        buf[i++] = (char)(nib < 10 ? '0' + nib : 'A' + nib - 10);
    }
    buf[i++] = '\n';
    buf[i] = '\0';
    sh_puts(buf);
}

static int put_hex32(char *buf, int i, uint32_t value)
{
    for (int k = 7; k >= 0; k--) {
        uint32_t nib = (value >> (k * 4)) & 0xFu;
        buf[i++] = (char)(nib < 10 ? '0' + nib : 'A' + nib - 10);
    }
    return i;
}

void sh_puthex64(const char *label, uint64_t value)
{
    char buf[112];
    int i = 0;
    while (*label && i < 80) buf[i++] = *label++;
    buf[i++] = '0';
    buf[i++] = 'x';
    i = put_hex32(buf, i, (uint32_t)(value >> 32));
    buf[i++] = '_';
    i = put_hex32(buf, i, (uint32_t)value);
    buf[i++] = '\n';
    buf[i] = '\0';
    sh_puts(buf);
}

void sh_putdec(const char *label, uint32_t value)
{
    char buf[112], digits[11];
    int i = 0, n = 0;
    while (*label && i < 80) buf[i++] = *label++;
    do { digits[n++] = (char)('0' + value % 10u); value /= 10u; } while (value);
    while (n) buf[i++] = digits[--n];
    buf[i++] = '\n';
    buf[i] = '\0';
    sh_puts(buf);
}

void sh_exit(void) { sh_call(SYS_EXIT, (const void *)ADP_STOPPED_APP_EXIT); }
