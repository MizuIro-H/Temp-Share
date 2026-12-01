/* OLED（SSD1306，128×32 或 128×64，I2C 地址 0x3C）接 H6，软件 I2C；高度见 board.h OLED_HEIGHT */
#include "board.h"
#define OLED_ROWS (OLED_HEIGHT / 8)
#ifndef OLED_H
#define OLED_H

int  oled_init(void);                        /* 1 = 模块应答 */
void oled_line(int row, const char *s);      /* row 0..OLED_ROWS-1，每行 21 字符；仅支持空格..Z 的 ASCII，小写自动转大写 */
void oled_service(void);                     /* 主循环中调用：脏数据分块送出，每次 ≤ 16 字节 */

#endif
