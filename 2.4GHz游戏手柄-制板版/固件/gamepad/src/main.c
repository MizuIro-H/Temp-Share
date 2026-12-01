/* 手柄主程序：按键、摇杆、VBUS/充电管理；
 * 接电脑并枚举成功 → 有线 USB HID；否则 → nRF24 无线发给接收器。
 * OLED（可选）显示模式/链路/充电，串口打印调试信息。 */
#include "regs.h"
#include "board.h"
#include "usb_hid.h"
#include "nrf24.h"
#include "sys.h"
#include "link.h"
#include "oled.h"
#include "stick_report.h"
#ifdef R4_USE_FREERTOS
#include "rtos.h"
#endif

/* ---- 可调参数（首板实测后修改） ---- */
#define DEBOUNCE_MS      5
#define STICK_DEADZONE   80      /* ADC 计数，中心附近 */
#define STICK_SPAN_INIT  1500    /* 初始满偏估计，运行中自动扩大 */
/* PCB原始ADC通道的方向微调；安装方向在stick_report.h统一补偿。
 * HID约定X向右增大、Y向下增大。 */
#define INVERT_LX 0
#define INVERT_LY 0
#define INVERT_RX 0
#define INVERT_RY 0
#define CHARGE_START_DELAY_MS 1500 /* VBUS 建立后的充电启动延时，与 USB 通信状态无关 */
#define DEBUG_PERIOD_MS  500
#define WATCHDOG_MS      500     /* 主循环卡死（HardFault 等）约 0.5s 后自动复位 */
#define BTN_BACK_BIT     4       /* 插 USB 时按住 Back → 通用 HID，否则 XInput */
#define RST_SHOW_MS      3000    /* 正常复位原因在 OLED 第 0 行显示的时间 */

static volatile uint16_t adc_raw[AIN_COUNT];

static void gpio_init(void)
{
    RCC_APB2ENR |= (1u << 0) | (1u << 2) | (1u << 3) | (1u << 4);   /* AFIO, GPIOA/B/C */
    AFIO_MAPR = (AFIO_MAPR & ~(7u << 24)) | (2u << 24);           /* 关 JTAG，保留 SWD：释放 PA15/PB3/PB4 */

    /* 先把输出锁存设为安全值，再切换模式 */
    pin_clr(USB_PU_PORT, USB_PU_PIN);
    pin_clr(CHG_EN_PORT, CHG_EN_PIN);
    pin_mode(USB_PU_PORT, USB_PU_PIN, PIN_OUT_2M);
    pin_mode(CHG_EN_PORT, CHG_EN_PIN, PIN_OUT_2M);

    static const pin_t btn[BTN_COUNT] = BOARD_BUTTONS;
    for (int i = 0; i < BTN_COUNT; i++) {
        pin_set(btn[i].port, btn[i].pin);                         /* ODR=1 → 上拉 */
        pin_mode(btn[i].port, btn[i].pin, PIN_IN_PULL);
    }

    pin_mode(GPIOA_BASE, 0, PIN_ANALOG);
    pin_mode(GPIOA_BASE, 1, PIN_ANALOG);
    pin_mode(GPIOA_BASE, 2, PIN_ANALOG);
    pin_mode(GPIOA_BASE, 3, PIN_ANALOG);
    pin_mode(GPIOA_BASE, 4, PIN_ANALOG);
}

static void adc_init(void)
{
    static const uint8_t ch[AIN_COUNT] = BOARD_ADC_CHANNELS;
    RCC_AHBENR |= 1u << 0;                                /* DMA1 */
    RCC_APB2ENR |= 1u << 9;                               /* ADC1 */

    ADC1_CR2 = 1u;                                        /* ADON */
    for (volatile int i = 0; i < 1000; i++) {}
    ADC1_CR2 |= 1u << 3;                                  /* RSTCAL */
    while (ADC1_CR2 & (1u << 3)) {}
    ADC1_CR2 |= 1u << 2;                                  /* CAL */
    while (ADC1_CR2 & (1u << 2)) {}

    uint32_t smpr = 0, sqr3 = 0;
    for (int i = 0; i < AIN_COUNT; i++) {
        smpr |= 7u << (3 * ch[i]);                        /* 239.5 周期 */
        sqr3 |= (uint32_t)ch[i] << (5 * i);
    }
    ADC1_SMPR2 = smpr;
    ADC1_SQR3 = sqr3;
    ADC1_SQR1 = (AIN_COUNT - 1u) << 20;
    ADC1_CR1 = 1u << 8;                                   /* SCAN */

    DMA1_CCR1 = 0;
    DMA1_CPAR1 = (uint32_t)&ADC1_DR;
    DMA1_CMAR1 = (uint32_t)adc_raw;
    DMA1_CNDTR1 = AIN_COUNT;
    DMA1_CCR1 = (1u << 10) | (1u << 8) | (1u << 7) | (1u << 5) | 1u;  /* 16→16 位，MINC，CIRC，EN */

    ADC1_CR2 = 1u | (1u << 1) | (1u << 8) | (7u << 17) | (1u << 20);  /* ADON CONT DMA SWSTART 触发 */
    ADC1_CR2 |= 1u << 22;                                 /* SWSTART */
}

/* ---- 摇杆 ---- */
typedef struct { int32_t center, span_lo, span_hi; uint8_t invert; } axis_t;
static axis_t axes[4];

static uint16_t axis_map(axis_t *a, int32_t raw)
{
    int32_t d = raw - a->center;
    if (d > a->span_hi) a->span_hi = d;
    if (-d > a->span_lo) a->span_lo = -d;
    int32_t out;
    if (d > STICK_DEADZONE)       out = 2048 + (d - STICK_DEADZONE) * 2047 / (a->span_hi - STICK_DEADZONE);
    else if (d < -STICK_DEADZONE) out = 2048 + (d + STICK_DEADZONE) * 2048 / (a->span_lo - STICK_DEADZONE);
    else                          out = 2048;
    if (out < 0) out = 0;
    if (out > 4095) out = 4095;
    if (a->invert) out = 4095 - out;
    return (uint16_t)out;
}

static void sticks_calibrate(void)
{
    static const uint8_t inv[4] = { INVERT_LX, INVERT_LY, INVERT_RX, INVERT_RY };
    int32_t sum[4] = { 0 };
    uint32_t t0 = ms_ticks;
    while (ms_ticks - t0 < 20) {}                         /* 等 ADC 稳定 */
    for (int n = 0; n < 32; n++) {
        t0 = ms_ticks;
        while (ms_ticks == t0) {}
        for (int i = 0; i < 4; i++) sum[i] += adc_raw[i];
    }
    for (int i = 0; i < 4; i++) {
        axes[i].center = sum[i] / 32;
        axes[i].span_lo = axes[i].span_hi = STICK_SPAN_INIT;
        axes[i].invert = inv[i];
    }
}

/* ---- 按键消抖：每 1ms 采样，连续 DEBOUNCE_MS 次一致才改变 ---- */
static uint16_t btn_state;
static uint8_t btn_cnt[BTN_COUNT];

static void buttons_sample(void)
{
    static const pin_t btn[BTN_COUNT] = BOARD_BUTTONS;
    for (int i = 0; i < BTN_COUNT; i++) {
        int pressed = !pin_read(btn[i].port, btn[i].pin);
        int cur = (btn_state >> i) & 1;
        if (pressed != cur) {
            if (++btn_cnt[i] >= DEBOUNCE_MS) { btn_state ^= 1u << i; btn_cnt[i] = 0; }
        } else btn_cnt[i] = 0;
    }
}

static uint8_t hat_from_dpad(uint16_t b)
{
    int u = (b >> BTN_UP) & 1, d = (b >> BTN_DOWN) & 1, l = (b >> BTN_LEFT) & 1, r = (b >> BTN_RIGHT) & 1;
    if (u && d) { u = d = 0; }                            /* 对向同时按下视为抵消 */
    if (l && r) { l = r = 0; }
    if (u && r) return 1;
    if (d && r) return 3;
    if (d && l) return 5;
    if (u && l) return 7;
    if (u) return 0;
    if (r) return 2;
    if (d) return 4;
    if (l) return 6;
    return 8;                                             /* 空值 */
}

static void build_report(uint8_t *rep)
{
    rep[0] = (uint8_t)(btn_state & 0xFF);                 /* A B X Y Back Start L3 R3 */
    rep[1] = hat_from_dpad(btn_state);
    uint16_t normalized[4];
    for (int i = 0; i < 4; i++) {
        normalized[i] = axis_map(&axes[i], adc_raw[i]);
    }
    stick_report_axes(rep, normalized);
}

static const char *u3(uint32_t v, char *b)          /* 0..999 → 右对齐 3 位 */
{
    b[0] = v >= 100 ? (char)('0' + v / 100) : ' ';
    b[1] = v >= 10 ? (char)('0' + v / 10 % 10) : ' ';
    b[2] = (char)('0' + v % 10);
    b[3] = 0;
    return b;
}

static void run_gamepad(void *clock)
{
    uint32_t hclk = (uint32_t)(uintptr_t)clock;
    int hse_ok = hclk == 72000000u;

    gpio_init();
    uart_init(hclk);
#ifndef R4_USE_FREERTOS
    sys_tick_init(hclk);
#endif

    uart_puts("\r\nR4 gamepad fw " __DATE__ " " __TIME__ "\r\nHSE ");
    uart_puts(hse_ok ? "ok 72MHz\r\n" : "FAIL, HSI 8MHz, USB disabled\r\n");
#ifdef R4_USE_FREERTOS
    uart_puts("FreeRTOS scheduler running\r\n");
#endif
    const char *rst = sys_reset_cause();
    /* 看门狗/软件/低功耗复位属于异常，OLED 上一直保留提示直到断电；上电/按键复位只显示几秒 */
    int rst_bad = rst[0] == 'W' || rst[0] == 'S' || rst[0] == 'L' || rst[0] == '?';
    uart_puts("reset: "); uart_puts(rst); uart_puts("\r\n");

    adc_init();
    sticks_calibrate();

    int oled = oled_init();
    uart_puts(oled ? "OLED ok\r\n" : "OLED not found\r\n");
    char title[22] = "R4 RST:";
    { int i = 7; for (const char *p = rst; *p && i < 21; p++) title[i++] = *p; title[i] = 0; }
    if (rst_bad) title[2] = '!';
    oled_line(0, title);

    int nrf = nrf24_probe();
    uart_puts(nrf ? "nRF24 detected\r\n" : "nRF24 not found\r\n");
    static const uint8_t addr[5] = LINK_ADDR;
    if (nrf) nrf24_init_tx(LINK_CHANNEL, addr, LINK_PAYLOAD);

    sys_watchdog_init(WATCHDOG_MS);
#ifdef R4_USE_FREERTOS
    r4_rtos_start_uart();
#endif

    int vbus = 0;
    uint32_t vbus_since = 0, last_tick = ms_ticks, last_dbg = 0, last_tx = 0;
    uint8_t rep[HID_REPORT_SIZE];
    uint8_t pkt[LINK_PAYLOAD];
    uint8_t seq = 0;
    uint32_t tx_ok = 0, tx_fail = 0;                  /* 本统计周期 */
    uint32_t loss_pct = 0;
    int link_up = 0;

    for (;;) {
#ifndef R4_USE_FREERTOS
        uart_service();
#endif
        oled_service();
        if (vbus && hse_ok) usb_poll();

        uint32_t now = ms_ticks;
        if (now == last_tick) continue;
        last_tick = now;
        sys_watchdog_kick();

        buttons_sample();

        /* VBUS 检测，带回差 */
        uint16_t vb = adc_raw[AIN_VBUS];
        if (!vbus && vb > VBUS_ON_ADC && now > 50) {    /* 等按键消抖稳定，才能读 Back */
            vbus = 1;
            vbus_since = now;
            usb_set_xinput(!(btn_state & (1u << BTN_BACK_BIT)));   /* 插线时按住 Back = 通用 HID */
            if (hse_ok) { usb_init(); pin_set(USB_PU_PORT, USB_PU_PIN); }
            uart_puts(usb_is_xinput() ? "VBUS on, USB XInput\r\n" : "VBUS on, USB HID\r\n");
        } else if (vbus && vb < VBUS_OFF_ADC) {
            vbus = 0;
            pin_clr(USB_PU_PORT, USB_PU_PIN);
            if (hse_ok) usb_shutdown();
            uart_puts("VBUS off\r\n");
        }

        /* 固定 5V 充电：仅按 VBUS 和启动延时许可，不以 USB 枚举/复位/挂起门控。
         * 主机挂起但保留 VBUS 时仍可充电；不保证 USB 未配置/挂起取电合规。
         * 恒流、恒压、温检及终止仍由 TP4056 自主管理。 */
        int chg = vbus && now - vbus_since >= CHARGE_START_DELAY_MS;
        pin_write(CHG_EN_PORT, CHG_EN_PIN, chg);

        int wired = vbus && hse_ok && usb_configured();
        build_report(rep);
        if (wired) {
            usb_send_report(rep);
        } else if (nrf && now - last_tx >= LINK_PERIOD_MS && !nrf24_tx_busy()) {
            if (last_tx) { if (nrf24_tx_last_ok()) tx_ok++; else tx_fail++; }
            last_tx = now;
            pkt[0] = LINK_VERSION;
            pkt[1] = seq++;
            for (int i = 0; i < HID_REPORT_SIZE; i++) pkt[2 + i] = rep[i];
            nrf24_tx_start(pkt);
        }

        if (now - last_dbg >= DEBUG_PERIOD_MS) {
            last_dbg = now;
            if (nrf && !wired && !nrf24_check()) uart_puts("nRF24 lost config, re-init\r\n");
            uint32_t tot = tx_ok + tx_fail;
            if (tot) { loss_pct = tx_fail * 100u / tot; link_up = tx_ok > 0; }
            else if (!wired) link_up = 0;
            tx_ok = tx_fail = 0;

            char b[4];
            if (!rst_bad && now > RST_SHOW_MS) oled_line(0, "R4 GAMEPAD");
            oled_line(1, wired ? (usb_is_xinput() ? "MODE USB XINPUT" : "MODE USB HID") : !nrf ? "MODE -- NO RADIO" : link_up ? "MODE 2.4G LINK OK" : "MODE 2.4G NO LINK");
            if (!wired && nrf) {
                char l[22] = "LOSS    %";
                const char *p = u3(loss_pct, b);
                l[5] = p[0]; l[6] = p[1]; l[7] = p[2];
                oled_line(2, link_up ? l : "SEARCHING RECEIVER");
            } else oled_line(2, "");
            oled_line(3, !vbus ? "BATTERY" : chg ? "USB POWER  CHARGING" : "USB POWER");
#if OLED_ROWS >= 8
            {   /* 大屏多出 4 行：按键、两个摇杆（-99..99%）、链路序号 */
                char l[22];
                static const char bn[12][3] = { "A","B","X","Y","BK","ST","L3","R3","U","D","L","R" };
                int n = 0;
                for (int i = 0; i < 12 && n < 19; i++)
                    if (btn_state & (1u << i)) { for (const char *p = bn[i]; *p; p++) l[n++] = *p; l[n++] = ' '; }
                l[n] = 0;
                oled_line(4, n ? l : "-");
                for (int s = 0; s < 2; s++) {
                    /* rep[2..9] = X Y Rx Ry，小端 0..4095 */
                    int x = (rep[2 + 4 * s] | rep[3 + 4 * s] << 8) - 2048;
                    int y = (rep[4 + 4 * s] | rep[5 + 4 * s] << 8) - 2048;
                    char t[22] = "L X     Y    ";
                    t[0] = s ? 'R' : 'L';
                    int v[2] = { x * 99 / 2047, y * 99 / 2047 };
                    for (int k = 0; k < 2; k++) {
                        int a = v[k] < 0 ? -v[k] : v[k];
                        char *q = &t[4 + 6 * k];
                        q[0] = v[k] < 0 ? '-' : ' ';
                        q[1] = a >= 10 ? (char)('0' + a / 10) : ' ';
                        q[2] = (char)('0' + a % 10);
                    }
                    oled_line(5 + s, t);
                }
                oled_line(7, "");
            }
#endif

            uart_puts("btn=");  uart_puth(btn_state, 3);
            uart_puts(" L=");   uart_putu(adc_raw[AIN_LX]); uart_putc(','); uart_putu(adc_raw[AIN_LY]);
            uart_puts(" R=");   uart_putu(adc_raw[AIN_RX]); uart_putc(','); uart_putu(adc_raw[AIN_RY]);
            uart_puts(" vbus=");uart_putu(adc_raw[AIN_VBUS]);
            uart_puts(" usb=");  uart_putc(usb_configured() ? 'C' : (usb_seen_reset() ? 'R' : '-'));
            if (usb_suspended()) uart_putc('S');
            uart_puts(" chg=");  uart_putc(chg ? '1' : '0');
            uart_puts(" rf=");   uart_puts(wired ? "off" : !nrf ? "none" : link_up ? "up" : "down");
            if (!wired && nrf) { uart_puts(" loss="); uart_putu(loss_pct); uart_putc('%'); }
            uart_puts("\r\n");
        }
    }
}

int main(void)
{
    uint32_t hclk = sys_clock_init() ? 72000000u : 8000000u;
#ifdef R4_USE_FREERTOS
    r4_rtos_start(run_gamepad, hclk);
#else
    run_gamepad((void *)(uintptr_t)hclk);
#endif
}
