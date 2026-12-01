#include "FreeRTOS.h"
#include "task.h"
#include "rtos.h"
#include "sys.h"

#define APP_STACK_WORDS   512u
#define UART_STACK_WORDS  128u

uint32_t r4_cpu_clock_hz;

static StaticTask_t app_tcb, uart_tcb;
static StackType_t app_stack[APP_STACK_WORDS];
static StackType_t uart_stack[UART_STACK_WORDS];
static TaskHandle_t uart_handle;

void vApplicationGetIdleTaskMemory(StaticTask_t **tcb, StackType_t **stack,
                                   configSTACK_DEPTH_TYPE *depth)
{
    static StaticTask_t idle_tcb;
    static StackType_t idle_stack[configMINIMAL_STACK_SIZE];
    *tcb = &idle_tcb;
    *stack = idle_stack;
    *depth = configMINIMAL_STACK_SIZE;
}

static void uart_task(void *arg)
{
    (void)arg;
    /* USART 初始化完成后，由应用任务移交发送队列的消费权。 */
    ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    for (;;) {
        uart_service();
        vTaskDelay(1);
    }
}

void r4_rtos_start_uart(void)
{
    xTaskNotifyGive(uart_handle);
}

void vApplicationTickHook(void)
{
    ms_ticks++;
}

_Noreturn void r4_rtos_halt(void)
{
    __asm volatile ("cpsid i" ::: "memory");
    for (;;) {}
}

void vApplicationStackOverflowHook(TaskHandle_t task, char *name)
{
    (void)task;
    (void)name;
    r4_rtos_halt();
}

_Noreturn void r4_rtos_start(void (*application)(void *), uint32_t hclk)
{
    r4_cpu_clock_hz = hclk;
    uart_handle = xTaskCreateStatic(uart_task, "UART", UART_STACK_WORDS, NULL,
                                   tskIDLE_PRIORITY + 2, uart_stack, &uart_tcb);
    TaskHandle_t app = xTaskCreateStatic(application, "R4", APP_STACK_WORDS,
                                        (void *)(uintptr_t)hclk, tskIDLE_PRIORITY + 1,
                                        app_stack, &app_tcb);
    configASSERT(app != NULL && uart_handle != NULL);
    vTaskStartScheduler();
    r4_rtos_halt();
}
