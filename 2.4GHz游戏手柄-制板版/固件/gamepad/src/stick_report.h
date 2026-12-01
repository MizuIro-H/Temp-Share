/* R4 摇杆安装方向补偿，供有线和无线共用。
 * 输入是按PCB原始ADC通道分别标定后的0..4095，不改采样/校准次序。
 * 旧输出在屏幕上逆时针90度（推上→左、推右→上）：
 * HID的Y向下为正，因此校正为 X'=2048-(Y-2048)，Y'=X。
 * XInput的Y翻转仍由公共USB驱动处理，不能在此再翻一次。 */
#ifndef STICK_REPORT_H
#define STICK_REPORT_H
#include <stdint.h>

static inline uint16_t stick_reverse_about_center(uint16_t value)
{
    /* 围绕2048反向，保持中立不偏移；正端溢出一档时饱和。 */
    return value ? (uint16_t)(4096u - value) : 4095u;
}

static inline void stick_report_axes(uint8_t *rep, const uint16_t *normalized)
{
    for (int stick = 0; stick < 2; stick++) {
        uint16_t x = stick_reverse_about_center(normalized[2 * stick + 1]);
        uint16_t y = normalized[2 * stick];
        int offset = 2 + 4 * stick;
        rep[offset] = (uint8_t)x;
        rep[offset + 1] = (uint8_t)(x >> 8);
        rep[offset + 2] = (uint8_t)y;
        rep[offset + 3] = (uint8_t)(y >> 8);
    }
}

#endif
