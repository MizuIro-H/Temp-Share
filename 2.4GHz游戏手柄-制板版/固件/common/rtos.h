#ifndef R4_RTOS_H
#define R4_RTOS_H

#include <stdint.h>

/* 任务参数是以 uintptr_t 编码的 HCLK。 */
_Noreturn void r4_rtos_start(void (*application)(void *), uint32_t hclk);
void r4_rtos_start_uart(void);

#endif
