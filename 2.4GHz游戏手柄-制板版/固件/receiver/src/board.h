/* 接收器：立创·地阔星 STM32F103C8T6 开发板（C22396880）+ nRF24L01+ 模块（杜邦线连接）
 *
 * 用户 LED = PC13，高电平亮；外接 KEY = PA0，按下为高。
 * USB D-/D+ = PA11/PA12，8MHz 晶振。
 *
 * nRF24L01+ 模块接线（模块 2×4 排针，丝印朝上）：
 *   GND → GND        VCC  → 3V3（不要接 5V）
 *   CE  → PB0        CSN  → PA4
 *   SCK → PA5        MOSI → PA7
 *   MISO→ PA6        IRQ  → PB1（可不接）
 * 这几根恰好是 SPI1 默认引脚，但驱动仍用软件 SPI，与手柄共用同一份代码。
 * 建议在模块 VCC/GND 之间并一个 10~100uF 电容，杜邦线供电时可明显减少丢包。
 */
#ifndef BOARD_H
#define BOARD_H
#include "gpio.h"

#define USB_PRODUCT_STR "R4 2.4GHz Receiver"
#define USB_MAX_POWER_MA 100

#define LED_PORT      GPIOC_BASE
#define LED_PIN       13
#define LED_ON_LEVEL  1

#define KEY_PORT      GPIOA_BASE   /* 外接 KEY，按下为高 */
#define KEY_PIN       0

#define NRF_CE_PORT   GPIOB_BASE
#define NRF_CE_PIN    0
#define NRF_CSN_PORT  GPIOA_BASE
#define NRF_CSN_PIN   4
#define NRF_SCK_PORT  GPIOA_BASE
#define NRF_SCK_PIN   5
#define NRF_MOSI_PORT GPIOA_BASE
#define NRF_MOSI_PIN  7
#define NRF_MISO_PORT GPIOA_BASE
#define NRF_MISO_PIN  6
#define NRF_IRQ_PORT  GPIOB_BASE
#define NRF_IRQ_PIN   1

#endif
