# R4 固件

两个独立工程，各自一个 Makefile、各自一个 hex：

| 目录 | 烧到哪 | 作用 |
|---|---|---|
| `gamepad/` | R4 手柄 PCB | 读按键/摇杆；接电脑时当有线 USB 手柄，否则经 nRF24 无线发给接收器；OLED 显示状态 |
| `receiver/` | 立创·地阔星 STM32F103C8T6 开发板 + nRF24 模块 | 收手柄的包，插电脑上就是 USB 手柄 |
| `common/` | — | 两边共用：寄存器定义、启动、时钟/串口、USB HID、nRF24 驱动、无线协议 `link.h` |

默认构建为裸机寄存器实现，不依赖 HAL/CMSIS。**两个裸机工程已编译并上板运行。** 首板已确认USB、按键/摇杆、OLED、无线输入、纯电池供电及USB/电池切换的基础功能；摇杆方向修正由用户烧录后复测通过，失联自动松键、摇杆回中及自动重连也已由用户手测通过。充电电流/终止/温度限制及持续稳定性尚待验收，详见`../测量标注/诊断记录-2026-11-12.md`。

## 构建

```bash
export PATH="$HOME/Applications/Arm-GNU-Toolchain/bin:$HOME/Applications/mingw64/bin:$PATH"
cd gamepad  && mingw32-make     # → build/r4_gamepad.hex   约 7KB
cd receiver && mingw32-make     # → build/r4_receiver.hex  约 4KB
```

### FreeRTOS 试用构建

在 `固件/` 目录使用相同的 ARM GCC 和 Make 环境。

```bash
mingw32-make -C gamepad FREERTOS=1
mingw32-make -C receiver FREERTOS=1
```

- 镜像分别为 `gamepad/build-freertos/r4_gamepad_freertos.hex` 和 `receiver/build-freertos/r4_receiver_freertos.hex`。默认构建和 VS Code 一键烧录使用 `build/` 中的裸机镜像。
- 两端均运行一个应用任务和一个高优先级的 UART 发送任务。应用任务沿用原有的外设轮询和状态逻辑，串口任务每个 1 ms 节拍最多发送一个字节。任务与栈均静态分配。串口启动日志中的 `FreeRTOS scheduler running` 可用于区分试用镜像。
- 试用固件待上板验证。无线报文格式和 USB 描述符沿用裸机版本，可先逐块换用试用镜像以便定位问题。
- `third_party/FreeRTOS-Kernel/` 内含 [FreeRTOS-Kernel V11.1.0](https://github.com/FreeRTOS/FreeRTOS-Kernel/releases/tag/V11.1.0) 的任务调度源码、头文件及 GCC ARM Cortex-M3 移植层，许可见 [LICENSE.md](third_party/FreeRTOS-Kernel/LICENSE.md)。

## VS Code 一键编译 / 烧录（Windows）

打开本目录的 `R4固件.code-workspace`，如弹出工作区信任提示，确认这是自己的工程。
使用命令面板（Ctrl+Shift+P）→「任务: 运行任务」（Tasks: Run Task）：

1. `R4: 检查下载器（不烧录）`：只列出 USB 下载器，不连接或擦写目标 MCU。
2. `R4: 编译手柄`：只编译；也可按 Ctrl+Shift+B。
3. 确认手柄接线、供电后，选 `R4: 烧录手柄（会写入芯片）`。该任务先重新编译，编译失败不会进入烧录。
4. 接收器使用对应的「编译接收器 / 烧录接收器」任务，不要混烧。

本机任务复用现有 ARM GCC、MinGW Make、Git Bash、PowerShell 7，以及 Arm CMSIS Debugger 附带的 pyOCD，无需 CubeProgrammer GUI，也不要求该调试扩展处于启用状态。脚本会自动寻找扩展里的 `pyocd.exe` 和 Arm 缓存里的 `Keil.STM32F1xx_DFP.*.pack`，显式选择 **STM32F103C8**，不借用其他容量的 F103 目标。若换电脑或清理缓存，需要先准备这些工具和设备包。

烧录采用 1MHz SWD、扇区擦除，并禁用自动解锁（不会因读保护自动整片擦除）。没有自动执行的烧录任务。任务入口已验证编译和 USB 下载器枚举；**目标连接、实际写入及上板运行仍需实测**。`tools/r4.ps1 -Action flash -Board gamepad -DryRun` 只打印命令，不连接目标。

## 烧录与接线

本次使用的 ST-Link V2.1 外壳把 SWDIO 简写为 `DIO`、SWCLK 简写为 `CLK`。手柄由自己的 USB-C 供电时：

| 手柄 H7 焊盘编号 | 下载器 |
|---|---|
| 1：3.3V | 本款未单独引出 VTref，暂不接 |
| 2：GND | GND |
| 3：SWDIO | DIO |
| 4：SWCLK | CLK |

不要将下载器的 3.3V / 5V 供电输出与已经供电的板子并联；若换用明确带 VTref 输入的探针，则将其 VTref 接板上 3.3V。接线时断电，普通 SWD 烧录和运行时 **H9 不插跳帽**。

- 手柄：烧 `gamepad/build/r4_gamepad.hex`。备用：串口 ROM（H8），插 H9 跳帽 → 复位 → CubeProgrammer UART 模式（偶校验）→ 拔跳帽 → 复位；该备用路径需要另备支持 ROM UART 的工具。
- 地阔星：接板上 SWD 排针，烧 `receiver/build/r4_receiver.hex`。

ST-Link V2.1 自带的虚拟串口用于日志：下载器 RXD 接 H8 的板上 TX（PA9），TXD 接板上 RX（PA10），共用系统 GND，115200 8N1。

## 手柄（gamepad）

- USB 全速 HID：8 键 + 方向键（Hat）+ 双摇杆，8ms 轮询（125Hz）。
- **USB 协议**：默认 **XInput**（伪装 Xbox 360 有线手柄 045E:028E，Windows 自带驱动，游戏直接认）。**插 USB 时按住 Back** → 通用 HID 手柄（1209:0001，pid.codes 测试号，仅私用；Linux/macOS/安卓更通用）。每次插线重新选择。XInput 下震动/灯命令收下丢弃（板上没有马达）；本板没有 LB/RB/扳机/Guide，这几项恒为 0。
- **模式自动切换**：USB 枚举成功 → 有线；没接电脑或只接充电头 → 每 4ms 发一包无线。
- 上电先关 D+ 上拉（PB8）和充电（PB9）；PA2 检测到 VBUS 才开上拉枚举。
- **充电（固定5V策略，已由用户烧录；空座轻载初检通过）**：VBUS检测成立并持续1.5s后开CHG_EN，VBUS失效即关；不再以USB枚举、RESET记录或挂起状态门控，也不需要按键选择电源模式。电脑休眠但保留5V时仍允许充电，因此不保证USB未配置/挂起取电规范；若要做USB功耗合规，须另做整机电流管理，不能仅凭CE关断宣称合格。TP4056的恒流/恒压、TEMP温检及终止和DW01A/8205A保护路径不改。OLED的CHARGING只表示软件许可，不代表有电芯或实际充电电流。用户已核在路330Ω并反馈上电约4–4.2V循环、FULL亮，符合空座轻载终止/复充；不再追该波形，但不等于真电芯已满或完整充电验收通过。尚未读回新镜像，真实电芯电流/终止/温保仍待验收。
- 摇杆开机自校中心（**开机时别碰摇杆**），死区80，满偏自动扩展。`gamepad/src/stick_report.h`在共同报告打包层补偿两杆的安装方向（旧输出推上→左、推右→上），同时作用于有线和无线，中心保持2048；ADC/DMA与逐通道校准次序不变。`main.c`顶部`INVERT_*`仅微调PCB原始通道方向。方向修正已有主机C回归测试，用户已自行烧录并确认方向问题解决。
- **OLED（H6，0.91 寸 128×32 或 0.96 寸 128×64）**：显示模式（USB / 2.4G LINK OK / NO LINK / NO RADIO）、丢包率、充电状态。没插也能正常工作。
  - 用 0.96 寸：把 `gamepad/src/board.h` 的 `OLED_HEIGHT` 改成 `64` 重新编译；下半屏多显示当前按下的键和两个摇杆位置（-99..99）。
  - H6 是 SDA/SCL/3.3V/GND，常见模块是 GND/VCC/SCL/SDA，**模块反向插**即一一对应。插前用万用表确认 3.3V/GND。
  - 显示上下颠倒：把 `oled.c` 里 `0xA1, 0xC8` 改成 `0xA0, 0xC0`。
- OLED 第 0 行开机显示复位原因 `R4 RST:POWER`，3 秒后换回标题；若是 `R4!RST:WATCHDOG`（或 SOFT / LOW-POWER）会一直保留到断电，提示固件卡死过。
- 串口每 0.5s：按键位图、摇杆原始值、VBUS、USB 状态（`-` 未连 / `R` 已复位 / `C` 已配置 / `S` 挂起）、充电、无线状态与丢包。

按键位图位 0–11：A B X Y Back Start L3 R3 上 下 左 右。引脚见 `gamepad/src/board.h`。

## 接收器（receiver）

nRF24 模块用杜邦线接地阔星：

| nRF24 | 地阔星 |
|---|---|
| GND | GND |
| VCC | **3V3**（不要接 5V） |
| CE | PB0 |
| CSN | PA4 |
| SCK | PA5 |
| MOSI | PA7 |
| MISO | PA6 |
| IRQ | PB1（可不接） |

模块 VCC–GND 间建议并一个 10–100µF 电容，杜邦线供电时能明显减少丢包。

USB 协议默认使用 XInput。若要切换为通用 HID，可用外接按键将 PA0 拉到 3.3 V，并在插电脑时按住。PA0 由固件启用内部下拉。

板载 LED（PC13）：常亮 = 已连上手柄；慢闪 = 等手柄；快闪 = 没检测到 nRF24（查接线）；不亮 = 晶振没起振。

断线 100ms 后自动上报“全部松开、摇杆居中”，不会卡键。

## 两边共有的保护

- **看门狗**：主循环约 0.5s 没跑（死循环、HardFault）就自动复位；ST-Link 断点暂停时看门狗冻结，不影响调试。
- 开机串口打印复位原因 `reset: POWER / PIN / WATCHDOG / SOFT`。看到 `WATCHDOG` 说明固件卡死过，要查。
- **nRF24 自愈**：模块电压跌落复位会丢配置。固件每 0.5s 读回寄存器，不对就重新初始化，串口打印 `nRF24 lost config, re-init`。发送超时（模块没回应）也不会再卡住。
- 接收器上电先把 D+ 拉低 20ms 模拟拔插，避免开发板常接上拉导致的首次枚举失败。

## 无线协议（common/link.h）

nRF24 Enhanced ShockBurst，2Mbps，频道 76（2476MHz），自动应答，最多重发 3 次。载荷 12 字节：版本、序号、10 字节 HID 报告。**两边必须用同一份 link.h 编译。**多台手柄互不干扰：改 `LINK_ADDR` 最后一字节，手柄和接收器一起改。

## 首板调试顺序

1. 只烧手柄，看串口 `HSE ok 72MHz`。`FAIL` = 8MHz 晶振没起振（查 X2、C66/C67）。
2. 逐个按键看 `btn=`，推摇杆看原始值。
3. 插 USB：`VBUS on`、`usb=C`，`joy.cpl` 里出现 “Controller (XBOX 360 For Windows)”（按住 Back 插线则是 “R4 2.4GHz Gamepad”）。
4. 装电池测充电：`chg=1` 时 TP4056 灯亮。
5. 插 OLED 看显示。
6. 插 nRF24，串口应出现 `nRF24 detected`。
7. 烧接收器，接 nRF24，插电脑出现 Xbox 360 手柄。若上电时由外接按键将 PA0 拉高，则出现 “R4 2.4GHz Receiver”。手柄拔掉 USB 用电池时，接收器 LED 常亮，可在 `joy.cpl` 中操作。

## 未验证 / 未完成

- 地阔星的 USB D+ 上拉按“板上常接 1.5k”处理（立创文档没写明）；插电脑不识别时先看原理图确认。
- XInput 只在 Windows 上实测意义大；Xbox 主机不认（需要加密握手）。手柄 XInput 与接收器同时插同一台电脑会出现两个 Xbox 手柄。
- 低功耗：无线模式下 MCU 没有休眠，续航待实测后再优化。
- 电池电量：PCB 上没有电池电压采样，OLED 不显示电量。
