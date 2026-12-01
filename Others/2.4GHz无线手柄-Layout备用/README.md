# 手柄 layout 学习起点

本工程由本地 `../遥控手柄——集成pd充电` 的原理图迁入，并由 Codex 辅助修改。原始工程保留作参考。打开本目录的 `.eprj3`，原理图为 `Schematic1 / P1`；`PCB1` 保持空白，尚未摆放元件或布线。

## 本次电路变化

- 保留 STM32F103C8T6、THB001P 双摇杆、现有十个独立按键、摇杆按压、电池座、TP4056、TC3608H、AMS1117、无线/OLED/SWD 接口。
- 删除 CH224 PD 协议电路。USB 输入固定 5V，CC1、CC2 分别保留独立的 5.1kΩ 下拉。
- Q1（AO3401A）与 D3（沿用 SS54）组成 USB 优先供电切换：USB 存在时隔离电池放电路径；拔线后电池经 Q1 供系统使用，充电支路单独连接电池。SW38 只切断电池供电，插 USB 仍会启动系统。
- `VSYS → TC3608H → 约5V → AMS1117 → 3.3V`。R24/R25 改为 73.2kΩ/10kΩ，标称输出 4.992V；补充电源电容及主控去耦。
- R32=12kΩ，将 UMW TP4056 的标称充电电流降至 100mA；CE 由主控使能，并用 R39 默认拉低。
- R31 改为真正的 10kΩ/B4100 NTC（MF52-10KF4100-B1），R29/R30=4.64kΩ/39.2kΩ，温度窗口按约 0–45℃名义值设计。NTC 要检测电芯温度，不能只测主控附近温度。
- USB D−/D+ 接入主控；D4 使用 USBLC6-2SC6，R37 为受控的 1.5kΩ D+ 上拉。

## 新增或调整的固件引脚

| 主控引脚 | 信号 | 用途 |
| --- | --- | --- |
| PA11 / 32脚 | USB_DM | USB D− |
| PA12 / 33脚 | USB_DP | USB D+ |
| PC13 / 2脚 | CE_2.4G | 从 PA11 迁出的无线模块 CE |
| PA2 / 12脚 | VBUS_SENSE | R40/R41 将 USB 5V 分压为约 3V，C76 滤波 |
| PB8 / 45脚 | USB_PU_EN | VBUS 有效后使能 D+ 上拉，拔线后关闭 |
| PB9 / 46脚 | CHG_EN | USB 配置完成且电流预算允许后使能 100mA 充电 |

本次未编写固件。上电应先保持 PB8、PB9 为低；需要固件完成 VBUS 检测、USB 上拉、枚举和充电使能。原项目固件不能不改引脚分配就直接使用。保留原 8MHz 晶振，USB 外设需配置正确的 48MHz 时钟。

## 从这里开始练习

1. 在原理图中执行“原理图转 PCB”，选择同一板子下的 `PCB1`，导入元件和网络。先不自动布线。
2. 先画板框、确定外壳和孔位。非对称布局采用左摇杆左上、方向键左下、ABXY 右上、右摇杆右下；两个额外按键放中央作 Back/Start。
3. 左侧 `LEFT1/2/4/5` 可作左/上/下/右；`LEFT3` 作 Back。右侧 `RIGHT1/2/4/5` 可作 X/Y/B/A；`RIGHT3` 作 Start。`KEY1/KEY2` 为 L3/R3。不增加 LB/RB/LT/RT。
4. 固定 USB、摇杆、按键、电池座和安装孔后，再摆电源、主控、晶振及接口。H2 的模块方向和天线净空按实际模块要求预留。
5. 缩小 U17、L1、D2、C71/C72 的开关回路；FB 分压靠近芯片并远离 SW 节点。C77/C78/C79 分别贴近主控 VDD，C80/C81 靠近 VDDA。
6. USB 数据线经 D4 流通式焊盘后到主控，保持短、并行及连续地参考；ESD 地回路靠近接口。摇杆 ADC 走线远离电感和 SW 节点。
7. 完成普通信号、地铜和 DRC，再检查实物尺寸、封装方向和孔距。先参考原始 PCB 的分区，不照搬其对称布局。

## 本次验证范围

使用 Windows 上的嘉立创 EDA 4.1.93 隐藏会话打开工程，成功导出原生网表和预览。核对了 USB、供电切换、充电、所有现有游戏输入，以及 76 个实体器件的引脚/焊盘编号；PCB 元件数为 0。

原理图 DRC：0 个 error/fatalError，剩余 1 项 `ATTRMATCHCODE` 商城编码属性差异警告，涉及 U14、USB2、D2、D3 的沿用器件/自定义封装。未自动用商城数据覆盖这些封装；采购前应核对尺寸和型号。此结果不等同于实物电源、USB 或游戏兼容性验证。

电芯侧仍需具有完整的 1S 保护（受保护电芯或独立保护板）；本图没有新增电芯放电保护 IC，TP4056 不能替代完整电芯保护。首次上电应先用限流电源检查 5V/3.3V 与切换、充电行为，再接电池和 PC。

![原理图预览](原理图预览.png)

## 设计依据

- [Microchip AN1149：充电与负载分担](https://ww1.microchip.com/downloads/en/AppNotes/01149c.pdf)
- [AOS AO3401A](https://www.aosmd.com/products/mosfets/p-channel-mosfets-8v-60v/ao3401a)
- [UMW TP4056 数据手册](https://www.umw-ic.com/static/pdf/fc94ef2c75a185f3e66737ebb4fd777c.pdf)
- [富满 TC3608H 数据手册](https://aitendo3.sakura.ne.jp/aitendo_data/product_img/ic/power/TC3608H/TC3608H.PDF)
- [ST STM32F103C8](https://www.st.com/en/microcontrollers-microprocessors/stm32f103c8)
