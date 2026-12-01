# R4 U18 稳态热仿真

在 WSL Ubuntu 上用 CalculiX 2.21 求解固体传热及辐射，用 OpenFOAM v1912 求解空气自然对流。环境温度为 30 °C，板水平放置，元件面朝上，空气域开放，无风扇。

## 结果

| 电芯电压 | 充电电流 | U18 功耗 | U18 峰值结温 |
| --- | --- | --- | --- |
| 3.55 V | 119 mA（实测电流输入模型） | 0.17 W | 44 °C |
| 4.00 V | 900 mA | 0.76 W | 92 °C |
| 3.55 V | 900 mA | 1.17 W | 127 °C |
| 3.55 V | 900 mA，U18.4 假定仍为 5.07 V | 1.37 W | 143 °C |
| 3.10 V | 900 mA | 1.57 W | 158 °C |
| 3.10 V | 580 mA，较弱散热情景 | 1.04 W | 122 °C |

900 mA 是 TOPPOWER TP4056 的 1.2 kΩ 典型设定值。表内温度为强制恒流得到的稳态结温，用于与约 145 °C 的热降流门槛比较。3.10 V 下以模拟结果插值并代回输入压降，得到典型模型约 795 mA、较弱散热情景约 737 mA 的热限流估计。3.55 V、900 mA 基准情景的封装顶面峰值约 120 °C，有效 θJA 约 83 K/W。[TP4056 Rev. 2.4 数据手册](https://datasheet.lcsc.com/datasheet/pdf/d328ee101cbb1f3719611cd61db479c2.pdf?productCode=C16581)

[板面温度图](U18-3p55V-900mA.png) · [数值结果](results.json)

## 模型输入及边界

- 从 `制造文件/Gamepad_USB5V_R4_Gerber.zip` 读取两层铜和 342 个圆形金属化孔。PCB 为 100 × 74 mm、0.8 mm 厚，双面各 35 µm 铜。用方向相关的等效导热率保留薄铜占比和可贯通的铜路径，用保留铜截面积的等效导热率表示孔壁。板框按 R5 圆角，槽孔予以简化。
- U18 以裸焊盘、焊层、引线框、粘片层、硅片及塑封体表示。裸焊盘 3.30 × 2.40 mm，含两个直径 0.30 mm 的过孔。内部硅片面积、材料、焊层和孔壁铜厚采用估计值，名义孔壁铜厚 20 µm。模型近似电池座对板底气流和辐射的遮挡。热源仅为 U18。
- 常规电源情景按原 SPICE 输入取 5 V、总串联电阻 0.152 Ω、整机支路 100 mA，U18 功耗按 `I × (5 − 0.152 × (I + 0.10) − VBAT)` 求得。5.07 V 情景直接固定 U18 输入电压，作为供电压降很小时的对照。
- 先用 CalculiX 求壁面温度，再在 OpenFOAM 的约 9.48 万空气单元中求浮力流动。将板顶、板底、板边和封装的积分对流量换成各区等效换热系数，回填 CalculiX 做一轮更新。辐射以 ε = 0.88 的灰体近似处理，电池座阴影区取 ε = 0.30。空气采用 Boussinesq 近似，热点附近的空气物性、实际焊盘接触和电池座热路仍有误差。[CalculiX 手册](https://www.dhondt.de/ccx_2.21.pdf) · [OpenFOAM 求解器](https://api.openfoam.com/2412/buoyantBoussinesqSimpleFoam_8C.html)
- 固体网格从 43,336 单元加密至 153,632 单元，在相同初始边界下结温变化 2.6 °C。两个空气网格均通过 OpenFOAM 的网格检查，末两次输出的积分对流热量变化小于 0.1%。各固体工况的热量平衡误差小于 0.001%。这些数值检查覆盖离散求解，实际装配温度仍需在板上测量。

## 复现 3.55 V、900 mA 工况

准备 CalculiX 的 `ccx`、OpenFOAM 的 `checkMesh` 和 `buoyantBoussinesqSimpleFoam`，以及含 `gerbonara==1.6.3`、`cairosvg`、`Pillow`、`numpy`、`scipy`、`matplotlib` 的 Python 环境。在工作目录运行以下命令。令 `model` 指向本目录，`gerber` 指向 R4 制造包。

```bash
python -B "$model/make_model.py" "$gerber" baseline.inp --holder
ccx -i baseline
python -B "$model/make_air_case.py" baseline air-natural --holder --end 600
checkMesh -case air-natural
buoyantBoussinesqSimpleFoam -case air-natural
python -B "$model/air_results.py" air-natural 400 500 600
python -B "$model/make_model.py" "$gerber" cfd_base.inp \
  --holder --holder-film-factor 0 --top 4.32 --bottom 3.63 \
  --edge 4.60 --package 11.76 --local-step 0.175 --outer-step 0.90
ccx -i cfd_base
python -B "$model/results.py" cfd_base --render U18-3p55V-900mA.png
```

3.10 V、900 mA 工况用 `--power 1.5732` 得到初始壁温，空气计算后回填 `--top 4.68 --bottom 3.81 --edge 4.66 --package 12.16`。较弱散热情景在默认网格上取 `--holder --top 4 --bottom 2 --contact 0.10 --plating 0.015`，联合改变换热、有效焊接面积和孔壁铜厚。
