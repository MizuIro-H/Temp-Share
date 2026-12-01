/* 手柄 ↔ 接收器 无线链路约定（两端必须一致）
 *
 * nRF24L01+ Enhanced ShockBurst：2Mbps，自动应答，静态载荷 LINK_PAYLOAD 字节。
 * 手柄为 PTX，每 LINK_PERIOD_MS 发一包；接收器为 PRX，收到即转成 USB HID 报告。
 * 接收器 LINK_TIMEOUT_MS 内没收到包就上报"全部松开、摇杆居中"，避免断线后按键卡住。
 */
#ifndef LINK_H
#define LINK_H
#include "usb_hid.h"

#define LINK_CHANNEL     76                         /* 2476MHz，避开 Wi-Fi 1/6/11 主频段 */
#define LINK_ADDR        { 'R', '4', 'G', 'P', 0x01 }  /* 5 字节地址，改最后一字节可做多台配对 */
#define LINK_PERIOD_MS   4
#define LINK_TIMEOUT_MS  100

/* 载荷：[0]=版本 [1]=序号 [2..11]=HID 报告（格式同 usb_hid.c 的报告描述符） */
#define LINK_VERSION     1
#define LINK_PAYLOAD     (2 + HID_REPORT_SIZE)

#endif
