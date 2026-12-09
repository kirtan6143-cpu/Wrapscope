/* WrapScope startup code for ARM Cortex-M3 (QEMU mps2-an385).
 *
 * On reset the CPU loads the stack pointer from vector[0] and jumps to
 * vector[1] (Reset_Handler). Reset_Handler copies initialised data from
 * FLASH to RAM, zeroes .bss, then calls main().
 */
#include <stdint.h>

extern uint32_t _estack, _sidata, _sdata, _edata, _sbss, _ebss;
int main(void);

void Reset_Handler(void)
{
    uint32_t *src = &_sidata;
    uint32_t *dst = &_sdata;
    while (dst < &_edata) *dst++ = *src++;      /* copy .data */
    for (dst = &_sbss; dst < &_ebss; ) *dst++ = 0; /* zero .bss */
    main();
    for (;;) { }                                /* main should never return */
}

void Default_Handler(void) { for (;;) { } }

/* Weak so a test program can provide its own tick handler. */
void SysTick_Handler(void) __attribute__((weak, alias("Default_Handler")));

/* P6: ChronoCore is wired to external interrupt line 31 on mps2-an385, so its
 * handler sits at vector index 16 + 31 = 47. Weak: firmware that does not link
 * firmware/chronocore/cc_driver.S keeps the default handler. */
void ChronoCore_IRQHandler(void) __attribute__((weak, alias("Default_Handler")));

#define WS_NUM_IRQS     32            /* external lines 0..31 used on this board */
#define WS_CC_IRQ       31            /* ChronoCore line (see qemu/0001-*.patch) */

/* 16 system exception entries + 32 external interrupt entries = 48 words.
 * Unused IRQ slots point at Default_Handler (a hang makes a stray IRQ obvious). */
__attribute__((section(".isr_vector"), used))
const void *const vector_table[16 + WS_NUM_IRQS] = {
    &_estack,          /*  0: initial stack pointer   */
    Reset_Handler,     /*  1: reset                   */
    Default_Handler,   /*  2: NMI                     */
    Default_Handler,   /*  3: HardFault               */
    Default_Handler,   /*  4: MemManage               */
    Default_Handler,   /*  5: BusFault                */
    Default_Handler,   /*  6: UsageFault              */
    0, 0, 0, 0,        /*  7-10: reserved             */
    Default_Handler,   /* 11: SVCall                  */
    Default_Handler,   /* 12: DebugMonitor            */
    0,                 /* 13: reserved                */
    Default_Handler,   /* 14: PendSV                  */
    SysTick_Handler,   /* 15: SysTick                 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, /* 16-19: IRQ 0..3 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, /* 20-23: IRQ 4..7 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, /* 24-27: IRQ 8..11 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, /* 28-31: IRQ 12..15 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, /* 32-35: IRQ 16..19 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, /* 36-39: IRQ 20..23 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler, /* 40-43: IRQ 24..27 */
    Default_Handler, Default_Handler, Default_Handler, ChronoCore_IRQHandler, /* 44-47: IRQ 28..31 (31 = ChronoCore) */
};

_Static_assert(sizeof(vector_table) == 48 * 4, "vector table must have 48 entries");
_Static_assert(16 + WS_CC_IRQ == 47, "ChronoCore handler must be vector 47");
