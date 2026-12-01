/* STM32F103 USB 全速设备，HID 游戏手柄 / XInput（Xbox 360 有线手柄）二选一，轮询方式，无外部库。
 * 端点：EP0 控制 64B；EP1 IN 中断（HID 16B / XInput 32B）；XInput 另有 EP2 OUT 32B（震动/灯，收下丢弃）。
 * 轮询间隔均为 8ms（125Hz）。 */
#include "usb_hid.h"
#include "regs.h"
#include "board.h"     /* 各工程提供 USB_PRODUCT_STR */

/* ---- EPnR 位 ---- */
#define EP_CTR_RX   0x8000u
#define EP_DTOG_RX  0x4000u
#define EP_STAT_RX  0x3000u
#define EP_SETUP    0x0800u
#define EP_TYPE     0x0600u
#define EP_KIND     0x0100u
#define EP_CTR_TX   0x0080u
#define EP_DTOG_TX  0x0040u
#define EP_STAT_TX  0x0030u
#define EP_EA       0x000Fu
#define EP_MASK     (EP_CTR_RX | EP_SETUP | EP_TYPE | EP_KIND | EP_CTR_TX | EP_EA)

#define EP_T_CONTROL   0x0200u
#define EP_T_INTERRUPT 0x0600u

#define STAT_DISABLED 0u
#define STAT_STALL    1u
#define STAT_NAK      2u
#define STAT_VALID    3u

/* ---- CNTR/ISTR ---- */
#define CNTR_FRES   0x0001u
#define CNTR_PDWN   0x0002u
#define CNTR_FSUSP  0x0008u
#define ISTR_CTR    0x8000u
#define ISTR_RESET  0x0400u
#define ISTR_SUSP   0x0800u
#define ISTR_WKUP   0x1000u
#define ISTR_EP_ID  0x000Fu

/* ---- PMA 布局（字节地址） ---- */
#define PMA_EP0_TX  0x40u
#define PMA_EP0_RX  0x80u
#define PMA_EP1_TX  0xC0u
#define PMA_EP2_RX  0x100u
#define EP0_SIZE    64u
#define EP1_SIZE    16u
#define XI_EP_SIZE  32u
#define XI_REPORT   20u

static volatile uint32_t *pma_word(uint32_t addr) { return (volatile uint32_t *)(USB_PMA_BASE + addr * 2u); }

static void bt_set(uint8_t ep, uint8_t idx, uint16_t v) { *pma_word(ep * 8u + idx * 2u) = v; }
static uint16_t bt_get(uint8_t ep, uint8_t idx) { return (uint16_t)*pma_word(ep * 8u + idx * 2u); }
#define BT_ADDR_TX 0
#define BT_CNT_TX  1
#define BT_ADDR_RX 2
#define BT_CNT_RX  3

static void pma_write(uint32_t addr, const uint8_t *src, uint32_t n)
{
    for (uint32_t i = 0; i < n; i += 2) {
        uint16_t w = src[i];
        if (i + 1 < n) w |= (uint16_t)src[i + 1] << 8;
        *pma_word(addr + i) = w;
    }
}
static void pma_read(uint32_t addr, uint8_t *dst, uint32_t n)
{
    for (uint32_t i = 0; i < n; i += 2) {
        uint16_t w = (uint16_t)*pma_word(addr + i);
        dst[i] = (uint8_t)w;
        if (i + 1 < n) dst[i + 1] = (uint8_t)(w >> 8);
    }
}

static void ep_set_tx(uint8_t ep, uint32_t stat)
{
    uint32_t r = USB_EPR(ep);
    USB_EPR(ep) = (((r & (EP_MASK | EP_STAT_TX)) ^ (stat << 4)) | EP_CTR_RX | EP_CTR_TX);
}
static void ep_set_rx(uint8_t ep, uint32_t stat)
{
    uint32_t r = USB_EPR(ep);
    USB_EPR(ep) = (((r & (EP_MASK | EP_STAT_RX)) ^ (stat << 12)) | EP_CTR_RX | EP_CTR_TX);
}
static uint32_t ep_get_tx(uint8_t ep) { return (USB_EPR(ep) & EP_STAT_TX) >> 4; }
static void ep_clr_ctr_rx(uint8_t ep) { USB_EPR(ep) = (USB_EPR(ep) & EP_MASK & ~EP_CTR_RX) | EP_CTR_TX; }
static void ep_clr_ctr_tx(uint8_t ep) { USB_EPR(ep) = (USB_EPR(ep) & EP_MASK & ~EP_CTR_TX) | EP_CTR_RX; }

/* 初始化端点：类型/地址，DTOG 清零，设置 RX/TX 状态 */
static void ep_init(uint8_t ep, uint32_t type, uint32_t rx, uint32_t tx)
{
    uint32_t r = USB_EPR(ep);
    uint32_t w = ep | type | EP_CTR_RX | EP_CTR_TX;
    w |= (r & (EP_DTOG_RX | EP_DTOG_TX));              /* 写 1 翻转 → 清零 */
    w |= (r ^ (rx << 12)) & EP_STAT_RX;
    w |= (r ^ (tx << 4)) & EP_STAT_TX;
    USB_EPR(ep) = w;
}

/* ---- 描述符 ---- */
#ifndef USB_MAX_POWER_MA
#define USB_MAX_POWER_MA 100     /* board.h 可覆盖 */
#endif

#define USB_VID 0x1209u   /* pid.codes */
#define USB_PID 0x0001u   /* pid.codes 测试 PID，仅限私用 */

static const uint8_t dev_desc[18] = {
    18, 1, 0x00, 0x02, 0, 0, 0, EP0_SIZE,
    USB_VID & 0xFF, USB_VID >> 8, USB_PID & 0xFF, USB_PID >> 8,
    0x00, 0x01,  /* bcdDevice 1.00 */
    1, 2, 3, 1
};

static const uint8_t hid_report_desc[] = {
    0x05, 0x01,        /* Usage Page (Generic Desktop) */
    0x09, 0x05,        /* Usage (Game Pad) */
    0xA1, 0x01,        /* Collection (Application) */
    0x05, 0x09,        /*   Usage Page (Button) */
    0x19, 0x01,        /*   Usage Minimum (1) */
    0x29, 0x08,        /*   Usage Maximum (8) */
    0x15, 0x00,        /*   Logical Minimum (0) */
    0x25, 0x01,        /*   Logical Maximum (1) */
    0x75, 0x01,        /*   Report Size (1) */
    0x95, 0x08,        /*   Report Count (8) */
    0x81, 0x02,        /*   Input (Data,Var,Abs) */
    0x05, 0x01,        /*   Usage Page (Generic Desktop) */
    0x09, 0x39,        /*   Usage (Hat switch) */
    0x15, 0x00,        /*   Logical Minimum (0) */
    0x25, 0x07,        /*   Logical Maximum (7) */
    0x35, 0x00,        /*   Physical Minimum (0) */
    0x46, 0x3B, 0x01,  /*   Physical Maximum (315) */
    0x65, 0x14,        /*   Unit (Eng Rot: Degree) */
    0x75, 0x04,        /*   Report Size (4) */
    0x95, 0x01,        /*   Report Count (1) */
    0x81, 0x42,        /*   Input (Data,Var,Abs,Null) */
    0x65, 0x00,        /*   Unit (None) */
    0x45, 0x00,        /*   Physical Maximum (0) */
    0x75, 0x04,        /*   Report Size (4) */
    0x95, 0x01,        /*   Report Count (1) */
    0x81, 0x03,        /*   Input (Const) */
    0x09, 0x30,        /*   Usage (X) */
    0x09, 0x31,        /*   Usage (Y) */
    0x09, 0x33,        /*   Usage (Rx) */
    0x09, 0x34,        /*   Usage (Ry) */
    0x15, 0x00,        /*   Logical Minimum (0) */
    0x26, 0xFF, 0x0F,  /*   Logical Maximum (4095) */
    0x75, 0x10,        /*   Report Size (16) */
    0x95, 0x04,        /*   Report Count (4) */
    0x81, 0x02,        /*   Input (Data,Var,Abs) */
    0xC0               /* End Collection */
};

#define CFG_TOTAL (9 + 9 + 9 + 7)
static const uint8_t cfg_desc[CFG_TOTAL] = {
    9, 2, CFG_TOTAL, 0, 1, 1, 0, 0x80, USB_MAX_POWER_MA / 2,  /* 总线供电 */
    9, 4, 0, 0, 1, 0x03, 0x00, 0x00, 0,               /* 接口 0：HID，无子类 */
    9, 0x21, 0x11, 0x01, 0, 1, 0x22, sizeof(hid_report_desc) & 0xFF, sizeof(hid_report_desc) >> 8,
    7, 5, 0x81, 0x03, EP1_SIZE, 0, 8                  /* EP1 IN 中断，8ms */
};

/* ---- XInput：Xbox 360 有线手柄描述符（Windows 按 VID/PID 自动加载 xusb22 驱动） ---- */
static const uint8_t xi_dev_desc[18] = {
    18, 1, 0x00, 0x02, 0xFF, 0xFF, 0xFF, EP0_SIZE,
    0x5E, 0x04, 0x8E, 0x02,        /* 045E:028E */
    0x14, 0x01,                    /* bcdDevice 1.14 */
    1, 2, 3, 1
};

#define XI_CFG_TOTAL (9 + 9 + 17 + 7 + 7)
static const uint8_t xi_cfg_desc[XI_CFG_TOTAL] = {
    9, 2, XI_CFG_TOTAL, 0, 1, 1, 0, 0x80, USB_MAX_POWER_MA / 2,
    9, 4, 0, 0, 2, 0xFF, 0x5D, 0x01, 0,                /* 接口 0：厂商类 5D/01 = XInput 控制器 */
    17, 0x21, 0x00, 0x01, 0x01, 0x25, 0x81, 0x14, 0x00, 0x00, 0x00, 0x00, 0x13, 0x02, 0x08, 0x00, 0x00,
    7, 5, 0x81, 0x03, XI_EP_SIZE, 0, 8,                /* EP1 IN 中断，8ms */
    7, 5, 0x02, 0x03, XI_EP_SIZE, 0, 8                 /* EP2 OUT 中断，8ms */
};

static uint8_t xinput = 1;
void usb_set_xinput(int on) { xinput = on ? 1 : 0; }
int  usb_is_xinput(void) { return xinput; }

/* 10 字节 HID 报告 → 20 字节 XInput 报告 */
static int16_t xi_axis(const uint8_t *p, int invert)
{
    int32_t v = ((int32_t)(p[0] | p[1] << 8) - 2048) * 16;
    if (invert) v = -v;                               /* HID Y 向下为正，XInput Y 向上为正 */
    if (v > 32767) v = 32767;
    if (v < -32768) v = -32768;
    return (int16_t)v;
}

static void xi_from_hid(const uint8_t *h, uint8_t *x)
{
    static const uint8_t hat_bits[9] = { 0x1, 0x9, 0x8, 0xA, 0x2, 0x6, 0x4, 0x5, 0x0 };  /* 上下左右 = bit0..3 */
    uint8_t b = h[0];                                 /* A B X Y Back Start L3 R3 */
    for (unsigned i = 0; i < XI_REPORT; i++) x[i] = 0;
    x[0] = 0x00;
    x[1] = XI_REPORT;
    x[2] = (h[1] < 9 ? hat_bits[h[1]] : 0)
         | ((b >> 5) & 1) << 4                        /* Start */
         | ((b >> 4) & 1) << 5                        /* Back */
         | ((b >> 6) & 1) << 6                        /* LS */
         | ((b >> 7) & 1) << 7;                       /* RS */
    x[3] = (uint8_t)((b & 0x0F) << 4);                /* A B X Y = bit4..7；LB/RB/Guide 本板没有 */
    for (int i = 0; i < 4; i++) {
        int16_t v = xi_axis(&h[2 + 2 * i], i & 1);
        x[6 + 2 * i] = (uint8_t)v;
        x[7 + 2 * i] = (uint8_t)((uint16_t)v >> 8);
    }
}

static const uint8_t str0[] = { 4, 3, 0x09, 0x04 };

static uint8_t str_buf[64];
static uint32_t make_str(const char *s)
{
    uint32_t n = 0;
    while (s[n] && n < 30) n++;
    str_buf[0] = (uint8_t)(2 + 2 * n);
    str_buf[1] = 3;
    for (uint32_t i = 0; i < n; i++) { str_buf[2 + 2 * i] = (uint8_t)s[i]; str_buf[3 + 2 * i] = 0; }
    return str_buf[0];
}

static void make_serial(void)
{
    /* 96 位 UID（0x1FFFF7E8）取前 32 位，转 8 位十六进制 */
    uint32_t uid = REG32(0x1FFFF7E8u) ^ REG32(0x1FFFF7ECu) ^ REG32(0x1FFFF7F0u);
    static char s[9];
    for (int i = 0; i < 8; i++) {
        uint32_t d = (uid >> (28 - 4 * i)) & 0xF;
        s[i] = (char)(d < 10 ? '0' + d : 'A' + d - 10);
    }
    s[8] = 0;
    make_str(s);
}

/* ---- 状态 ---- */
static uint8_t  dev_addr_pending;
static uint8_t  configured;
static uint8_t  suspended;
static uint8_t  seen_reset;
static uint8_t  idle_rate;
static uint8_t  protocol = 1;

static const uint8_t *ep0_ptr;
static uint32_t ep0_left;
static uint8_t  ep0_zlp;
static uint32_t ep0_out_left;   /* OUT 数据阶段剩余字节（SET_REPORT） */
static uint8_t  ep0_buf[EP0_SIZE];
static uint8_t  last_report[HID_REPORT_SIZE];

typedef struct __attribute__((packed)) {
    uint8_t bmRequestType, bRequest;
    uint16_t wValue, wIndex, wLength;
} setup_t;

static void ep0_stall(void)
{
    ep_set_tx(0, STAT_STALL);
    ep_set_rx(0, STAT_STALL);
}

static void ep0_send_chunk(void)
{
    uint32_t n = ep0_left > EP0_SIZE ? EP0_SIZE : ep0_left;
    pma_write(PMA_EP0_TX, ep0_ptr, n);
    bt_set(0, BT_CNT_TX, (uint16_t)n);
    ep0_ptr += n;
    ep0_left -= n;
    if (n < EP0_SIZE) ep0_zlp = 0;                /* 短包已结束传输 */
    ep_set_tx(0, STAT_VALID);
}

static void ep0_send(const uint8_t *data, uint32_t len, uint16_t wlength)
{
    if (len > wlength) len = wlength;
    ep0_ptr = data;
    ep0_left = len;
    ep0_zlp = (len < wlength) && (len % EP0_SIZE == 0);  /* 需要零长度包收尾 */
    ep0_send_chunk();
    ep_set_rx(0, STAT_VALID);                     /* 允许主机提前进入状态阶段 */
}

static void ep0_status_in(void)
{
    ep0_left = 0;
    ep0_zlp = 0;
    bt_set(0, BT_CNT_TX, 0);
    ep_set_tx(0, STAT_VALID);
}

static void configure_ep1(void)
{
    bt_set(1, BT_ADDR_TX, PMA_EP1_TX);
    bt_set(1, BT_CNT_TX, 0);
    ep_init(1, EP_T_INTERRUPT, STAT_DISABLED, STAT_NAK);
    if (xinput) {
        bt_set(2, BT_ADDR_RX, PMA_EP2_RX);
        bt_set(2, BT_CNT_RX, 16u << 10);              /* BL_SIZE=0，NUM_BLOCK=16 → 32B */
        ep_init(2, EP_T_INTERRUPT, STAT_VALID, STAT_DISABLED);
    }
}

static void handle_setup(const setup_t *s)
{
    uint8_t type = s->bmRequestType & 0x60;
    uint8_t rcpt = s->bmRequestType & 0x1F;

    if (type == 0x00) {   /* 标准请求 */
        switch (s->bRequest) {
        case 0x06: {      /* GET_DESCRIPTOR */
            uint8_t dt = s->wValue >> 8, di = s->wValue & 0xFF;
            if (rcpt == 0 && dt == 1) {
                if (xinput) ep0_send(xi_dev_desc, sizeof xi_dev_desc, s->wLength);
                else ep0_send(dev_desc, sizeof dev_desc, s->wLength);
                return;
            }
            if (rcpt == 0 && dt == 2) {
                if (xinput) ep0_send(xi_cfg_desc, sizeof xi_cfg_desc, s->wLength);
                else ep0_send(cfg_desc, sizeof cfg_desc, s->wLength);
                return;
            }
            if (rcpt == 0 && dt == 3) {
                uint32_t n;
                switch (di) {
                case 0: ep0_send(str0, sizeof str0, s->wLength); return;
                case 1: n = make_str("MZIR"); break;
                case 2: n = make_str(USB_PRODUCT_STR); break;
                case 3: make_serial(); n = str_buf[0]; break;
                default: ep0_stall(); return;
                }
                ep0_send(str_buf, n, s->wLength);
                return;
            }
            if (xinput) { ep0_stall(); return; }
            if (rcpt == 1 && dt == 0x22) { ep0_send(hid_report_desc, sizeof hid_report_desc, s->wLength); return; }
            if (rcpt == 1 && dt == 0x21) { ep0_send(&cfg_desc[18], 9, s->wLength); return; }
            ep0_stall();
            return;
        }
        case 0x05:        /* SET_ADDRESS：状态阶段完成后生效 */
            dev_addr_pending = s->wValue & 0x7F;
            ep0_status_in();
            return;
        case 0x09:        /* SET_CONFIGURATION */
            if (s->wValue > 1) { ep0_stall(); return; }
            configured = (uint8_t)s->wValue;
            if (configured) configure_ep1();
            else {
                ep_init(1, EP_T_INTERRUPT, STAT_DISABLED, STAT_DISABLED);
                ep_init(2, EP_T_INTERRUPT, STAT_DISABLED, STAT_DISABLED);
            }
            ep0_status_in();
            return;
        case 0x08: {      /* GET_CONFIGURATION */
            static uint8_t c; c = configured;
            ep0_send(&c, 1, s->wLength);
            return;
        }
        case 0x00: {      /* GET_STATUS：端点 1 返回 HALT 状态 */
            static uint8_t st[2];
            st[0] = (rcpt == 2 && (s->wIndex & 0x7F) == 1 && ep_get_tx(1) == STAT_STALL) ? 1 : 0;
            st[1] = 0;
            ep0_send(st, 2, s->wLength);
            return;
        }
        case 0x01:        /* CLEAR_FEATURE */
            if (rcpt == 2 && (s->wIndex & 0x7F) && configured) configure_ep1();  /* 清除 ENDPOINT_HALT，DTOG 归零 */
            ep0_status_in();
            return;
        case 0x03:        /* SET_FEATURE */
            if (rcpt == 2 && (s->wIndex & 0x7F) == 1) ep_set_tx(1, STAT_STALL);
            ep0_status_in();
            return;
        case 0x0A: {      /* GET_INTERFACE */
            static const uint8_t z = 0;
            ep0_send(&z, 1, s->wLength);
            return;
        }
        case 0x0B:        /* SET_INTERFACE */
            ep0_status_in();
            return;
        default:
            ep0_stall();
            return;
        }
    }

    if (!xinput && type == 0x20 && rcpt == 1) {   /* HID 类请求 */
        switch (s->bRequest) {
        case 0x01: ep0_send(last_report, HID_REPORT_SIZE, s->wLength); return;   /* GET_REPORT */
        case 0x02: ep0_send(&idle_rate, 1, s->wLength); return;                   /* GET_IDLE */
        case 0x03: ep0_send(&protocol, 1, s->wLength); return;                    /* GET_PROTOCOL */
        case 0x09:                                                                 /* SET_REPORT：无输出报告，接收后丢弃 */
            if (s->wLength) { ep0_out_left = s->wLength; ep_set_rx(0, STAT_VALID); return; }
            ep0_status_in();
            return;
        case 0x0A: idle_rate = s->wValue >> 8; ep0_status_in(); return;           /* SET_IDLE */
        case 0x0B: protocol = s->wValue & 0xFF; ep0_status_in(); return;          /* SET_PROTOCOL */
        default: break;
        }
    }
    ep0_stall();
}

static void bus_reset(void)
{
    USB_BTABLE = 0;
    bt_set(0, BT_ADDR_TX, PMA_EP0_TX);
    bt_set(0, BT_CNT_TX, 0);
    bt_set(0, BT_ADDR_RX, PMA_EP0_RX);
    bt_set(0, BT_CNT_RX, 0x8400);                 /* BL_SIZE=1，NUM_BLOCK=1 → 64B */
    ep_init(0, EP_T_CONTROL, STAT_VALID, STAT_NAK);
    ep_init(1, EP_T_INTERRUPT, STAT_DISABLED, STAT_DISABLED);
    ep_init(2, EP_T_INTERRUPT, STAT_DISABLED, STAT_DISABLED);
    USB_DADDR = 0x80;                             /* EF=1，地址 0 */
    USB_CNTR &= ~CNTR_FSUSP;                      /* 挂起中被复位：退出挂起 */
    configured = 0;
    suspended = 0;
    dev_addr_pending = 0;
    ep0_left = 0;
    ep0_zlp = 0;
    ep0_out_left = 0;
    seen_reset = 1;
}

static void handle_ep0(void)
{
    uint32_t r = USB_EPR(0);
    if (r & EP_CTR_TX) {
        ep_clr_ctr_tx(0);
        if (dev_addr_pending) {
            USB_DADDR = 0x80 | dev_addr_pending;
            dev_addr_pending = 0;
        }
        if (ep0_left || ep0_zlp) {
            if (!ep0_left) { ep0_zlp = 0; bt_set(0, BT_CNT_TX, 0); ep_set_tx(0, STAT_VALID); }
            else ep0_send_chunk();
        }
    }
    if (r & EP_CTR_RX) {
        uint32_t n = bt_get(0, BT_CNT_RX) & 0x3FF;
        if (n > EP0_SIZE) n = EP0_SIZE;
        pma_read(PMA_EP0_RX, ep0_buf, n);
        int is_setup = (r & EP_SETUP) != 0;
        ep_clr_ctr_rx(0);
        if (is_setup && n == 8) {
            setup_t s;
            uint8_t *d = (uint8_t *)&s;
            for (int i = 0; i < 8; i++) d[i] = ep0_buf[i];
            ep0_left = 0; ep0_zlp = 0; ep0_out_left = 0;
            handle_setup(&s);
        } else {
            /* OUT 数据阶段（SET_REPORT）或 IN 传输后的状态阶段 */
            if (ep0_out_left) {
                ep0_out_left = ep0_out_left > n ? ep0_out_left - n : 0;
                if (!ep0_out_left) ep0_status_in();
            } else {
                ep0_left = 0;                     /* 主机已进入状态阶段，放弃未发完的数据 */
                ep0_zlp = 0;
            }
            ep_set_rx(0, STAT_VALID);
        }
    }
}

void usb_init(void)
{
    RCC_APB1ENR |= 1u << 23;                      /* USBEN */
    USB_CNTR = CNTR_FRES;                         /* 上电，保持复位 */
    for (volatile int i = 0; i < 200; i++) {}     /* tSTARTUP ≥ 1µs */
    USB_CNTR = 0;
    USB_ISTR = 0;
    configured = 0;
    suspended = 0;
    seen_reset = 0;
}

void usb_shutdown(void)
{
    USB_CNTR = CNTR_FRES | CNTR_PDWN;
    configured = 0;
    suspended = 0;
    seen_reset = 0;
}

void usb_poll(void)
{
    uint32_t istr = USB_ISTR;
    if (istr & ISTR_RESET) {
        USB_ISTR = (uint16_t)~ISTR_RESET;
        bus_reset();
    }
    while ((istr = USB_ISTR) & ISTR_CTR) {
        uint8_t ep = istr & ISTR_EP_ID;
        if (ep == 0) handle_ep0();
        else if (ep == 1) ep_clr_ctr_tx(1);
        else if (ep == 2) { ep_clr_ctr_rx(2); ep_set_rx(2, STAT_VALID); }   /* 震动/灯命令：丢弃 */
        else { USB_EPR(ep) = 0; }                 /* 不应出现 */
    }
    if (istr & ISTR_SUSP) {
        USB_ISTR = (uint16_t)~ISTR_SUSP;
        USB_CNTR |= CNTR_FSUSP;
        suspended = 1;
    }
    if (istr & ISTR_WKUP) {
        USB_ISTR = (uint16_t)~ISTR_WKUP;
        USB_CNTR &= ~CNTR_FSUSP;
        suspended = 0;
    }
}

int usb_configured(void) { return configured; }
int usb_suspended(void) { return suspended; }
int usb_seen_reset(void) { return seen_reset; }

int usb_send_report(const uint8_t *rep)
{
    for (int i = 0; i < HID_REPORT_SIZE; i++) last_report[i] = rep[i];
    if (!configured || suspended) return 0;
    uint32_t st = ep_get_tx(1);
    if (st == STAT_VALID || st == STAT_STALL) return 0;   /* 上一包未取走 / 主机 HALT 中 */
    if (xinput) {
        uint8_t x[XI_REPORT];
        xi_from_hid(rep, x);
        pma_write(PMA_EP1_TX, x, XI_REPORT);
        bt_set(1, BT_CNT_TX, XI_REPORT);
    } else {
        pma_write(PMA_EP1_TX, rep, HID_REPORT_SIZE);
        bt_set(1, BT_CNT_TX, HID_REPORT_SIZE);
    }
    ep_set_tx(1, STAT_VALID);
    return 1;
}
