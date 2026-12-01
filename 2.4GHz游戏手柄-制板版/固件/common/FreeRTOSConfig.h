#ifndef R4_FREERTOS_CONFIG_H
#define R4_FREERTOS_CONFIG_H

#include <stdint.h>

extern uint32_t r4_cpu_clock_hz;
_Noreturn void r4_rtos_halt(void);

#define configCPU_CLOCK_HZ                    (r4_cpu_clock_hz)
#define configTICK_RATE_HZ                    1000u
#define configTICK_TYPE_WIDTH_IN_BITS         TICK_TYPE_WIDTH_32_BITS
#define configUSE_PREEMPTION                  1
#define configMAX_PRIORITIES                  3
#define configMINIMAL_STACK_SIZE              128u
#define configMAX_TASK_NAME_LEN               12

#define configSUPPORT_STATIC_ALLOCATION       1
#define configSUPPORT_DYNAMIC_ALLOCATION      0
#define configUSE_TICK_HOOK                    1
#define configUSE_IDLE_HOOK                    0
#define configCHECK_FOR_STACK_OVERFLOW         2
#define configUSE_TASK_NOTIFICATIONS           1
#define configUSE_TIMERS                       0
#define INCLUDE_vTaskDelay                     1
#define INCLUDE_vTaskSuspend                   1

/* STM32F103 实现了 4 位中断优先级，优先级 0 不可用于内核 API。 */
#define configMAX_SYSCALL_INTERRUPT_PRIORITY (5u << 4)
#define configASSERT(ok) do { if (!(ok)) r4_rtos_halt(); } while (0)

#define vPortSVCHandler      SVC_Handler
#define xPortPendSVHandler   PendSV_Handler
#define xPortSysTickHandler  SysTick_Handler

#endif
