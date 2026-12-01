# 公共构建规则，由 gamepad/Makefile 和 receiver/Makefile 包含。
# 构建：mingw32-make（或 make）。ARM 工具链前缀可用 GCC_PREFIX 覆盖。
GCC_PREFIX ?= arm-none-eabi-
CC      = $(GCC_PREFIX)gcc
OBJCOPY = $(GCC_PREFIX)objcopy
SIZE    = $(GCC_PREFIX)size

COMMON  = ../common
FREERTOS ?= 0
BUILD_DIR ?= build
SRCS    = $(COMMON)/startup.c $(COMMON)/sys.c $(COMMON)/usb_hid.c $(COMMON)/nrf24.c $(APP_SRCS)
vpath %.c src $(COMMON)

CFLAGS  = -mcpu=cortex-m3 -mthumb -Os -g -std=c11 -Wall -Wextra -Werror \
          -ffunction-sections -fdata-sections -ffreestanding -fno-common -fno-tree-loop-distribute-patterns \
          -Isrc -I$(COMMON)
HEADERS = $(wildcard src/*.h $(COMMON)/*.h)

ifeq ($(FREERTOS),1)
BUILD_DIR = build-freertos
TARGET := $(TARGET)_freertos
KERNEL = ../third_party/FreeRTOS-Kernel
PORT   = $(KERNEL)/portable/GCC/ARM_CM3
SRCS  += $(COMMON)/rtos.c $(KERNEL)/tasks.c $(KERNEL)/list.c $(PORT)/port.c
HEADERS += $(wildcard $(KERNEL)/include/*.h) $(PORT)/portmacro.h
CFLAGS += -DR4_USE_FREERTOS -I$(KERNEL)/include -I$(PORT)
vpath %.c $(KERNEL) $(PORT)
endif

OBJS = $(patsubst %.c,$(BUILD_DIR)/%.o,$(notdir $(SRCS)))
LDFLAGS = -mcpu=cortex-m3 -mthumb -nostdlib -T $(COMMON)/stm32f103c8.ld \
          -Wl,--gc-sections -Wl,-Map=$(BUILD_DIR)/$(TARGET).map -Wl,--print-memory-usage

all: $(BUILD_DIR)/$(TARGET).bin $(BUILD_DIR)/$(TARGET).hex

$(BUILD_DIR)/%.o: %.c $(HEADERS) | $(BUILD_DIR)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/$(TARGET).elf: $(OBJS) $(COMMON)/stm32f103c8.ld
	$(CC) $(LDFLAGS) $(OBJS) -lgcc -o $@
	$(SIZE) $@

$(BUILD_DIR)/$(TARGET).bin: $(BUILD_DIR)/$(TARGET).elf
	$(OBJCOPY) -O binary $< $@

$(BUILD_DIR)/$(TARGET).hex: $(BUILD_DIR)/$(TARGET).elf
	$(OBJCOPY) -O ihex $< $@

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

clean:
	rm -rf $(BUILD_DIR)

.PHONY: all clean
