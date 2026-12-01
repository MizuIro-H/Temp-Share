/* STM32F103 寄存器定义（仅本固件用到的部分，不依赖 CMSIS/HAL）。
 * 地址依据 RM0008。 */
#ifndef REGS_H
#define REGS_H
#include <stdint.h>

#define REG32(a) (*(volatile uint32_t *)(a))

/* RCC */
#define RCC_BASE      0x40021000u
#define RCC_CR        REG32(RCC_BASE + 0x00)
#define RCC_CFGR      REG32(RCC_BASE + 0x04)
#define RCC_AHBENR    REG32(RCC_BASE + 0x14)
#define RCC_APB2ENR   REG32(RCC_BASE + 0x18)
#define RCC_APB1ENR   REG32(RCC_BASE + 0x1C)
#define RCC_CSR       REG32(RCC_BASE + 0x24)

/* 独立看门狗 / 调试冻结 */
#define IWDG_KR       REG32(0x40003000u)
#define IWDG_PR       REG32(0x40003004u)
#define IWDG_RLR      REG32(0x40003008u)
#define IWDG_SR       REG32(0x4000300Cu)
#define DBGMCU_CR     REG32(0xE0042004u)

#define FLASH_ACR     REG32(0x40022000u)

/* AFIO */
#define AFIO_MAPR     REG32(0x40010004u)

/* GPIO */
#define GPIOA_BASE    0x40010800u
#define GPIOB_BASE    0x40010C00u
#define GPIOC_BASE    0x40011000u
#define GPIO_CRL(b)   REG32((b) + 0x00)
#define GPIO_CRH(b)   REG32((b) + 0x04)
#define GPIO_IDR(b)   REG32((b) + 0x08)
#define GPIO_ODR(b)   REG32((b) + 0x0C)
#define GPIO_BSRR(b)  REG32((b) + 0x10)
#define GPIO_BRR(b)   REG32((b) + 0x14)

/* 引脚模式半字节（CNF:MODE） */
#define PIN_ANALOG    0x0u
#define PIN_IN_FLOAT  0x4u
#define PIN_IN_PULL   0x8u   /* 上拉/下拉由 ODR 决定 */
#define PIN_OUT_2M    0x2u
#define PIN_OD_2M     0x6u   /* 开漏输出，软件 I2C 用 */
#define PIN_AF_50M    0xBu

/* ADC1 */
#define ADC1_BASE     0x40012400u
#define ADC1_SR       REG32(ADC1_BASE + 0x00)
#define ADC1_CR1      REG32(ADC1_BASE + 0x04)
#define ADC1_CR2      REG32(ADC1_BASE + 0x08)
#define ADC1_SMPR2    REG32(ADC1_BASE + 0x10)
#define ADC1_SQR1     REG32(ADC1_BASE + 0x2C)
#define ADC1_SQR3     REG32(ADC1_BASE + 0x34)
#define ADC1_DR       REG32(ADC1_BASE + 0x4C)

/* DMA1 通道 1 */
#define DMA1_BASE     0x40020000u
#define DMA1_CCR1     REG32(DMA1_BASE + 0x08)
#define DMA1_CNDTR1   REG32(DMA1_BASE + 0x0C)
#define DMA1_CPAR1    REG32(DMA1_BASE + 0x10)
#define DMA1_CMAR1    REG32(DMA1_BASE + 0x14)

/* USART1 */
#define USART1_BASE   0x40013800u
#define USART1_SR     REG32(USART1_BASE + 0x00)
#define USART1_DR     REG32(USART1_BASE + 0x04)
#define USART1_BRR    REG32(USART1_BASE + 0x08)
#define USART1_CR1    REG32(USART1_BASE + 0x0C)

/* SysTick */
#define SYST_CSR      REG32(0xE000E010u)
#define SYST_RVR      REG32(0xE000E014u)
#define SYST_CVR      REG32(0xE000E018u)
#define SCB_VTOR      REG32(0xE000ED08u)

/* USB 全速设备 */
#define USB_BASE      0x40005C00u
#define USB_EPR(n)    REG32(USB_BASE + 4u * (n))
#define USB_CNTR      REG32(USB_BASE + 0x40)
#define USB_ISTR      REG32(USB_BASE + 0x44)
#define USB_FNR       REG32(USB_BASE + 0x48)
#define USB_DADDR     REG32(USB_BASE + 0x4C)
#define USB_BTABLE    REG32(USB_BASE + 0x50)
#define USB_PMA_BASE  0x40006000u

#endif
