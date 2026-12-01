#include "sys.h"
#include "gpio.h"
#include "regs.h"
#include <stdatomic.h>

volatile uint32_t ms_ticks;
#ifndef R4_USE_FREERTOS
void SysTick_Handler(void) { ms_ticks++; }
#endif

int sys_clock_init(void)
{
    RCC_CR |= 1u << 16;                                   /* HSEON */
    for (uint32_t i = 0; !(RCC_CR & (1u << 17)); i++)     /* HSERDY */
        if (i > 200000u) return 0;
    FLASH_ACR = 0x10u | 2u;                               /* 预取 + 2 等待 */
    RCC_CFGR = (7u << 18)        /* PLL ×9 → 72MHz */
             | (1u << 16)        /* PLL 源 HSE */
             | (0u << 22)        /* USB = PLL/1.5 = 48MHz */
             | (2u << 14)        /* ADC = 72/6 = 12MHz */
             | (4u << 8);        /* APB1 = 36MHz */
    RCC_CR |= 1u << 24;                                   /* PLLON */
    while (!(RCC_CR & (1u << 25))) {}
    RCC_CFGR |= 2u;                                       /* SW = PLL */
    while (((RCC_CFGR >> 2) & 3u) != 2u) {}
    return 1;
}

void sys_tick_init(uint32_t hclk)
{
    SYST_RVR = hclk / 1000u - 1u;
    SYST_CVR = 0;
    SYST_CSR = 7u;
}

void sys_delay_ms(uint32_t ms)
{
    uint32_t t0 = ms_ticks;
    while (ms_ticks - t0 < ms) {}
}

const char *sys_reset_cause(void)
{
    uint32_t f = RCC_CSR;
    RCC_CSR |= 1u << 24;                                  /* RMVF 清标志 */
    if (f & (1u << 29)) return "WATCHDOG";
    if (f & (1u << 28)) return "SOFT";
    if (f & (1u << 31)) return "LOW-POWER";
    if (f & (1u << 27)) return "POWER";
    if (f & (1u << 26)) return "PIN";
    return "?";
}

void sys_watchdog_init(uint32_t timeout_ms)
{
    DBGMCU_CR |= 1u << 8;                                 /* DBG_IWDG_STOP：断点时不复位 */
    uint32_t rl = timeout_ms * 40u / 64u;                 /* 预分频 /64 → 625Hz */
    if (rl > 0xFFF) rl = 0xFFF;
    if (rl < 1) rl = 1;
    IWDG_KR = 0xCCCC;                                     /* 启动 */
    IWDG_KR = 0x5555;                                     /* 解锁 PR/RLR */
    IWDG_PR = 4;                                          /* /64 */
    IWDG_RLR = rl;
    while (IWDG_SR & 3u) {}
    IWDG_KR = 0xAAAA;
}

static char tx_ring[256];
/* 单生产者和单消费者可由不同任务运行，发布索引前先完成数据读写。 */
static _Atomic uint8_t tx_head, tx_tail;

void uart_init(uint32_t pclk2)
{
    RCC_APB2ENR |= 1u << 14;
    pin_mode(GPIOA_BASE, 9, PIN_AF_50M);
    pin_mode(GPIOA_BASE, 10, PIN_IN_FLOAT);
    USART1_BRR = (pclk2 + 57600u) / 115200u;
    USART1_CR1 = (1u << 13) | (1u << 3) | (1u << 2);
}

void uart_service(void)
{
    uint8_t tail = atomic_load_explicit(&tx_tail, memory_order_relaxed);
    if (tail != atomic_load_explicit(&tx_head, memory_order_acquire) && (USART1_SR & (1u << 7))) {
        USART1_DR = (uint8_t)tx_ring[tail];
        atomic_store_explicit(&tx_tail, (uint8_t)(tail + 1), memory_order_release);
    }
}

void uart_putc(char c)
{
    uint8_t head = atomic_load_explicit(&tx_head, memory_order_relaxed);
    uint8_t next = (uint8_t)(head + 1);
    if (next != atomic_load_explicit(&tx_tail, memory_order_acquire)) {
        tx_ring[head] = c;
        atomic_store_explicit(&tx_head, next, memory_order_release);
    }
}
void uart_puts(const char *s) { while (*s) uart_putc(*s++); }
void uart_putu(uint32_t v) { char b[11]; int i = 10; b[i] = 0; do { b[--i] = (char)('0' + v % 10); v /= 10; } while (v); uart_puts(&b[i]); }
void uart_puth(uint32_t v, int digits) { for (int i = digits - 1; i >= 0; i--) { uint32_t d = (v >> (4 * i)) & 0xF; uart_putc((char)(d < 10 ? '0' + d : 'A' + d - 10)); } }
