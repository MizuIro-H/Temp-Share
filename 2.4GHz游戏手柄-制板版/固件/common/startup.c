/* 向量表与启动代码 */
#include <stdint.h>
#ifdef R4_USE_FREERTOS
#include "regs.h"
#endif

extern uint32_t _estack, _sidata, _sdata, _edata, _sbss, _ebss;
int main(void);
void SysTick_Handler(void);
#ifdef R4_USE_FREERTOS
void SVC_Handler(void);
void PendSV_Handler(void);
static void (*const vectors[16])(void);
#endif

void Reset_Handler(void)
{
    uint32_t *s = &_sidata, *d = &_sdata;
    while (d < &_edata) *d++ = *s++;
    for (d = &_sbss; d < &_ebss; ) *d++ = 0;
#ifdef R4_USE_FREERTOS
    SCB_VTOR = (uint32_t)(uintptr_t)vectors;
    __asm volatile ("dsb\nisb" ::: "memory");
#endif
    main();
    for (;;) {}
}

static void Default_Handler(void) { for (;;) {} }

/* -nostdlib 下编译器仍可能生成对这两个函数的调用 */
void *memset(void *d, int c, unsigned n) { unsigned char *p = d; while (n--) *p++ = (unsigned char)c; return d; }
void *memcpy(void *d, const void *s, unsigned n) { unsigned char *p = d; const unsigned char *q = s; while (n--) *p++ = *q++; return d; }

__attribute__((section(".isr_vector"), used))
static void (*const vectors[16])(void) = {
    (void (*)(void))&_estack,
    Reset_Handler,
    Default_Handler,   /* NMI */
    Default_Handler,   /* HardFault */
    Default_Handler,   /* MemManage */
    Default_Handler,   /* BusFault */
    Default_Handler,   /* UsageFault */
    0, 0, 0, 0,
#ifdef R4_USE_FREERTOS
    SVC_Handler,
#else
    Default_Handler,   /* SVCall */
#endif
    Default_Handler,   /* DebugMon */
    0,
#ifdef R4_USE_FREERTOS
    PendSV_Handler,
#else
    Default_Handler,   /* PendSV */
#endif
    SysTick_Handler,
};
