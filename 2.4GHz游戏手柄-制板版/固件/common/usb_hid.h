#ifndef USB_HID_H
#define USB_HID_H
#include <stdint.h>

#define HID_REPORT_SIZE 10

/* 枚举模式，须在 usb_init 前设置（默认 XInput）：
 *   1 = XInput：伪装 Xbox 360 有线手柄（045E:028E），Windows 自带驱动，几乎所有游戏直接认；
 *   0 = 通用 HID 游戏手柄：任何系统免驱，但只认 XInput 的游戏要靠 Steam 输入转换。
 * usb_send_report 始终接收 10 字节 HID 格式，XInput 模式下内部转换。 */
void usb_set_xinput(int on);
int  usb_is_xinput(void);

void usb_init(void);          /* 外设上电、复位；不打开 D+ 上拉 */
void usb_poll(void);          /* 主循环中调用，处理所有 USB 事件 */
void usb_shutdown(void);      /* VBUS 断开时关闭外设 */
int  usb_configured(void);
int  usb_suspended(void);
int  usb_seen_reset(void);    /* 自 usb_init 以来是否收到过总线复位 */
/* 端点空闲时装入新报告，返回 1；上一包未被主机取走返回 0 */
int  usb_send_report(const uint8_t *rep);

#endif
