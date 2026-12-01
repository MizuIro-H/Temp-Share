/* GPIO 小工具（F1 系列 CRL/CRH 模式半字节） */
#ifndef GPIO_H
#define GPIO_H
#include "regs.h"

typedef struct { uint32_t port; uint8_t pin; } pin_t;

static inline void pin_mode(uint32_t port, uint8_t pin, uint32_t mode)
{
    volatile uint32_t *cr = pin < 8 ? &GPIO_CRL(port) : &GPIO_CRH(port);
    uint32_t sh = (pin & 7u) * 4u;
    *cr = (*cr & ~(0xFu << sh)) | (mode << sh);
}
static inline void pin_set(uint32_t port, uint8_t pin)   { GPIO_BSRR(port) = 1u << pin; }
static inline void pin_clr(uint32_t port, uint8_t pin)   { GPIO_BRR(port)  = 1u << pin; }
static inline void pin_write(uint32_t port, uint8_t pin, int v) { if (v) pin_set(port, pin); else pin_clr(port, pin); }
static inline int  pin_read(uint32_t port, uint8_t pin)  { return (GPIO_IDR(port) >> pin) & 1u; }


#endif
