/* 接收器主程序：nRF24 收手柄数据包 → USB HID 游戏手柄报告。
 * LED：常亮 = 链路正常；慢闪 = 等待手柄；快闪 = 没检测到 nRF24 模块；灭 = 晶振故障。
 * 串口 PA9 每 0.5s 打印收包数、序号丢失数。 */
#include "regs.h"
#include "board.h"
#include "usb_hid.h"
#include "nrf24.h"
#include "sys.h"
#include "link.h"
#ifdef R4_USE_FREERTOS
#include "rtos.h"
#endif

#define DEBUG_PERIOD_MS 500
#define WATCHDOG_MS     500

static void neutral_report(uint8_t *rep)
{
    rep[0] = 0;
    rep[1] = 8;                                           /* 方向键空值 */
    for (int i = 0; i < 4; i++) { rep[2 + 2 * i] = 0x00; rep[3 + 2 * i] = 0x08; }  /* 2048 居中 */
}

static void run_receiver(void *clock)
{
    uint32_t hclk = (uint32_t)(uintptr_t)clock;
    int hse_ok = hclk == 72000000u;

    RCC_APB2ENR |= (1u << 0) | (1u << 2) | (1u << 3) | (1u << 4);   /* AFIO, GPIOA/B/C */
    pin_write(LED_PORT, LED_PIN, !LED_ON_LEVEL);
    pin_mode(LED_PORT, LED_PIN, PIN_OUT_2M);

    uart_init(hclk);
#ifndef R4_USE_FREERTOS
    sys_tick_init(hclk);
#endif
    uart_puts("\r\nR4 receiver fw " __DATE__ " " __TIME__ "\r\nHSE ");
    uart_puts(hse_ok ? "ok 72MHz\r\n" : "FAIL, USB disabled\r\n");
#ifdef R4_USE_FREERTOS
    uart_puts("FreeRTOS scheduler running\r\n");
#endif
    uart_puts("reset: "); uart_puts(sys_reset_cause()); uart_puts("\r\n");

    /* 上电时外接 KEY 将 PA0 拉高 = 通用 HID，否则 XInput */
    pin_clr(KEY_PORT, KEY_PIN);
    pin_mode(KEY_PORT, KEY_PIN, PIN_IN_PULL);
    sys_delay_ms(5);
    usb_set_xinput(!pin_read(KEY_PORT, KEY_PIN));
    uart_puts(usb_is_xinput() ? "USB mode XInput\r\n" : "USB mode HID\r\n");
    if (!hse_ok) for (;;) uart_service();                /* 没有 48MHz 就没有 USB，停在这里 */

    int nrf = nrf24_probe();
    uart_puts(nrf ? "nRF24 detected\r\n" : "nRF24 not found, check wiring\r\n");
    static const uint8_t addr[5] = LINK_ADDR;
    if (nrf) nrf24_init_rx(LINK_CHANNEL, addr, LINK_PAYLOAD);

    /* 开发板 D+ 上拉常接：上电时主机可能已经开始枚举而固件还没就绪。
     * 先把 D+（PA12）拉低 20ms 模拟拔出，再交给 USB 外设，让主机重新枚举。 */
    pin_clr(GPIOA_BASE, 12);
    pin_mode(GPIOA_BASE, 12, PIN_OUT_2M);
    sys_delay_ms(20);
    pin_mode(GPIOA_BASE, 12, PIN_IN_FLOAT);
    usb_init();
    sys_watchdog_init(WATCHDOG_MS);
#ifdef R4_USE_FREERTOS
    r4_rtos_start_uart();
#endif

    uint8_t rep[HID_REPORT_SIZE], pkt[LINK_PAYLOAD];
    neutral_report(rep);
    uint32_t last_rx = 0, last_tick = ms_ticks, last_dbg = 0;
    uint32_t n_rx = 0, n_lost = 0;
    uint8_t last_seq = 0;
    int have_seq = 0, link = 0, dirty = 1;

    for (;;) {
#ifndef R4_USE_FREERTOS
        uart_service();
#endif
        usb_poll();

        while (nrf && nrf24_rx_read(pkt)) {
            if (pkt[0] != LINK_VERSION) continue;
            if (have_seq) n_lost += (uint8_t)(pkt[1] - last_seq - 1);
            last_seq = pkt[1];
            have_seq = 1;
            n_rx++;
            for (int i = 0; i < HID_REPORT_SIZE; i++) rep[i] = pkt[2 + i];
            last_rx = ms_ticks;
            link = 1;
            dirty = 1;
        }

        uint32_t now = ms_ticks;
        if (link && now - last_rx > LINK_TIMEOUT_MS) {
            link = 0;
            have_seq = 0;
            neutral_report(rep);                          /* 断线：松开全部按键，防止卡键 */
            dirty = 1;
            uart_puts("link lost\r\n");
        }

        /* 报告变化时尽快送；端点忙则下次循环再试 */
        if (dirty && usb_configured() && usb_send_report(rep)) dirty = 0;

        if (now == last_tick) continue;
        last_tick = now;
        sys_watchdog_kick();

        int led = !nrf ? (now / 100) & 1 : link ? 1 : (now / 500) & 1;
        pin_write(LED_PORT, LED_PIN, led ? LED_ON_LEVEL : !LED_ON_LEVEL);

        if (now - last_dbg >= DEBUG_PERIOD_MS) {
            last_dbg = now;
            if (nrf && !link && !nrf24_check()) uart_puts("nRF24 lost config, re-init\r\n");
            uart_puts("usb=");  uart_putc(usb_configured() ? 'C' : (usb_seen_reset() ? 'R' : '-'));
            if (usb_suspended()) uart_putc('S');
            uart_puts(" link="); uart_puts(link ? "up" : "down");
            uart_puts(" rx=");   uart_putu(n_rx);
            uart_puts(" lost="); uart_putu(n_lost);
            uart_puts(" btn=");  uart_puth(rep[0], 2);
            uart_puts(" hat=");  uart_putu(rep[1]);
            uart_puts("\r\n");
            n_rx = n_lost = 0;
        }
    }
}

int main(void)
{
    uint32_t hclk = sys_clock_init() ? 72000000u : 8000000u;
#ifdef R4_USE_FREERTOS
    r4_rtos_start(run_receiver, hclk);
#else
    run_receiver((void *)(uintptr_t)hclk);
#endif
}
