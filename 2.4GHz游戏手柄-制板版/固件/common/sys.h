/* 公共系统服务：72MHz 时钟、1ms SysTick、USART1(PA9) 非阻塞调试输出 */
#ifndef SYS_H
#define SYS_H
#include <stdint.h>

extern volatile uint32_t ms_ticks;

/* HSE 8MHz → PLL 72MHz，USB 48MHz。晶振不起振返回 0，留在 HSI 8MHz。 */
int  sys_clock_init(void);
void sys_tick_init(uint32_t hclk);
void sys_delay_ms(uint32_t ms);

/* 复位原因（读后清除），用于串口打印："POWER" "PIN" "WATCHDOG" "SOFT" … */
const char *sys_reset_cause(void);
/* 独立看门狗：LSI≈40kHz，timeout_ms 约值（LSI 偏差 ±50%）。调试器暂停时冻结。 */
void sys_watchdog_init(uint32_t timeout_ms);
static inline void sys_watchdog_kick(void) { *(volatile uint32_t *)0x40003000u = 0xAAAAu; }

/* PA9 TX / PA10 RX，115200 8N1。需先打开 GPIOA 时钟。 */
void uart_init(uint32_t pclk2);
void uart_service(void);          /* 串口发送的单一消费者，每次最多送出 1 字节 */
void uart_putc(char c);
void uart_puts(const char *s);
void uart_putu(uint32_t v);
void uart_puth(uint32_t v, int digits);

#endif
