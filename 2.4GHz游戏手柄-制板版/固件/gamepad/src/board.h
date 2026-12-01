/* R4 制板版引脚表，来源：制造文件/原理图网表.json（U1 引脚到网络）
 * 与 坐标_全部电子器件.csv（按键位置）。按键另一端接 GND，按下为低。
 *
 * 按键物理位置（顶视，Y 向上）：
 *   方向键  中心 (20,11)：上 SW27=LEFT2/PB3  下 SW28=LEFT4/PB5
 *                         左 SW26=LEFT1/PB4  右 SW29=LEFT5/PB6
 *   ABXY    中心 (80,57)：上 SW32=RIGHT2/PB10 → Y
 *                         下 SW34=RIGHT5/PB0  → A
 *                         左 SW30=RIGHT1/PA7  → X
 *                         右 SW33=RIGHT4/PB1  → B
 *   中部    SW35 (42,18)=LEFT3/PB7 → Back   SW31 (58,18)=RIGHT3/PA6 → Start
 *   摇杆按压 SW1 左摇杆=KEY1/PA15 → L3      SW2 右摇杆=KEY2/PB11 → R3
 */
#ifndef BOARD_H
#define BOARD_H
#include "gpio.h"

#define USB_PRODUCT_STR "R4 2.4GHz Gamepad"
#define USB_MAX_POWER_MA 500     /* 有线时同时给电池充电 */


enum {
    BTN_A, BTN_B, BTN_X, BTN_Y, BTN_BACK, BTN_START, BTN_L3, BTN_R3,
    BTN_UP, BTN_DOWN, BTN_LEFT, BTN_RIGHT,
    BTN_COUNT
};

#define BOARD_BUTTONS { \
    [BTN_A]     = { GPIOB_BASE, 0  }, \
    [BTN_B]     = { GPIOB_BASE, 1  }, \
    [BTN_X]     = { GPIOA_BASE, 7  }, \
    [BTN_Y]     = { GPIOB_BASE, 10 }, \
    [BTN_BACK]  = { GPIOB_BASE, 7  }, \
    [BTN_START] = { GPIOA_BASE, 6  }, \
    [BTN_L3]    = { GPIOA_BASE, 15 }, \
    [BTN_R3]    = { GPIOB_BASE, 11 }, \
    [BTN_UP]    = { GPIOB_BASE, 3  }, \
    [BTN_DOWN]  = { GPIOB_BASE, 5  }, \
    [BTN_LEFT]  = { GPIOB_BASE, 4  }, \
    [BTN_RIGHT] = { GPIOB_BASE, 6  }, \
}

/* ADC 通道：PA0=ADC1_X(左摇杆) PA1=ADC1_Y PA3=ADC2_X(右摇杆) PA4=ADC2_Y PA2=VBUS_SENSE */
enum { AIN_LX, AIN_LY, AIN_RX, AIN_RY, AIN_VBUS, AIN_COUNT };
#define BOARD_ADC_CHANNELS { 0, 1, 3, 4, 2 }

/* VBUS 分压 R40=100k / R41=150k：VBUS_SENSE = VBUS × 0.6。
 * 4.0V → 2.40V → 2978；3.4V → 2.04V → 2531。 */
#define VBUS_ON_ADC   2978
#define VBUS_OFF_ADC  2531

/* 输出 */
#define USB_PU_PORT   GPIOB_BASE   /* PB8 高电平：经 R37 1.5k 上拉 D+ */
#define USB_PU_PIN    8
#define CHG_EN_PORT   GPIOB_BASE   /* PB9 高电平：TP4056 CE 使能充电，R39 默认下拉 */
#define CHG_EN_PIN    9

/* OLED H6（1..4 = SDA SCL 3.3V GND），软件 I2C，模块自带上拉 */
#define OLED_SDA_PORT GPIOB_BASE
#define OLED_SDA_PIN  15
#define OLED_SCL_PORT GPIOA_BASE
#define OLED_SCL_PIN  5
/* 屏幕高度：0.91 寸 = 32，0.96 寸 = 64。两种都是 128 宽、SSD1306、地址 0x3C。 */
#define OLED_HEIGHT   32

/* 无线模块 H2（nRF24L01 2×4 排母）：软件 SPI */
#define NRF_CE_PORT   GPIOC_BASE
#define NRF_CE_PIN    13
#define NRF_CSN_PORT  GPIOC_BASE
#define NRF_CSN_PIN   14
#define NRF_SCK_PORT  GPIOA_BASE
#define NRF_SCK_PIN   8
#define NRF_MOSI_PORT GPIOB_BASE
#define NRF_MOSI_PIN  13
#define NRF_MISO_PORT GPIOB_BASE
#define NRF_MISO_PIN  14
#define NRF_IRQ_PORT  GPIOB_BASE
#define NRF_IRQ_PIN   12

#endif
