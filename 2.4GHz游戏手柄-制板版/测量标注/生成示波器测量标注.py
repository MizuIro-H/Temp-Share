# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Scope points registered to the already verified R4 preview transform."""
import csv
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FAB = ROOT / "制造文件"
with (FAB / "坐标_全部电子器件.csv").open(encoding="utf-8-sig", newline="") as stream:
    coords = {row["Designator"]: row for row in csv.DictReader(stream)}
raw = json.loads((FAB / "PCB网表.json").read_text(encoding="utf-8"))["components"]
components = raw.values() if isinstance(raw, dict) else raw
nets = {c["props"]["Designator"]: c["pinInfoMap"] for c in components}
assert nets["C81"]["1"]["net"] == "GND"
assert nets["C81"]["2"]["net"] == "+3.3V"
assert nets["R41"]["2"]["net"] == "VBUS_SENSE"
transform = json.loads((HERE / "U1测量点坐标-R4.json").read_text(encoding="utf-8"))["image_transform"]
source = Image.open(FAB / "顶面制造预览.png").convert("RGB")
box = (850, 240, 1250, 740)
scale = 1.8
canvas = Image.new("RGB", (1800, 1320), "#edf2f6")
draw = ImageDraw.Draw(canvas)

def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/" + ("msyhbd.ttc" if bold else "msyh.ttc"), size)

def text(x, y, value, size=30, color="#182b3b", bold=False):
    draw.text((x, y), value, font=font(size, bold), fill=color)

def point(ref, number):
    row = coords[ref]
    x1 = float(row["Pad X"].removesuffix("mm"))
    y1 = float(row["Pad Y"].removesuffix("mm"))
    if number == 2:
        x1 = 2 * float(row["Mid X"].removesuffix("mm")) - x1
        y1 = 2 * float(row["Mid Y"].removesuffix("mm")) - y1
    px = transform["offset_x"] + transform["scale_x"] * x1
    py = transform["offset_y"] - transform["scale_y"] * y1
    return (40 + (px - box[0]) * scale, 180 + (py - box[1]) * scale)

text(35, 25, "R4 示波器测量点｜元件面朝上，USB 朝上", 44, bold=True)
text(36, 91, "原程序运行状态 · USB 与 ST-Link 接线保持不变 · 先移开万用表表笔", 29)
canvas.paste(source.crop(box).resize((720, 900), Image.Resampling.LANCZOS), (40, 180))
for ref, number, label, color in [("C81", 2, "1", "#ff727b"), ("R41", 2, "2", "#ffce55"), ("C81", 1, "G", "#93cbec")]:
    x, y = point(ref, number)
    draw.ellipse((x-17, y-17, x+17, y+17), fill=color, outline="white", width=3)
    draw.text((x, y), label, font=font(25, True), fill="#101d28", anchor="mm")

cards = [
    (190, "#ff727b", "1  CH1：C81 右端", ["主控附近的 3.3V 电源", "C81 在 U1 下方，靠右。"]),
    (390, "#ffce55", "2  CH2：R41 右端", ["VBUS_SENSE 检测电压", "正常直流电平约 3V。"]),
    (590, "#93cbec", "G  C81 左端：系统 GND", ["这里只适合短地弹簧。", "普通大地夹请夹 H7 的 2脚，", "不要用大夹子夹住小电容。"]),
]
for y, color, title, lines in cards:
    draw.rounded_rectangle((810, y, 1750, y+180), radius=16, fill="white", outline=color, width=4)
    text(835, y+12, title, 34, bold=True)
    for index, line in enumerate(lines):
        text(837, y+66+index*34, line, 27)
text(815, 820, "先看整体：10×探头 + 通道10×", 32, bold=True)
text(815, 871, "输入1MΩ；DC耦合；1V/div；1ms/div；Auto触发", 27)
text(815, 931, "再看电源纹波：CH1 改 AC耦合", 32, bold=True)
text(815, 982, "50mV/div；1μs/div；20MHz带宽限制；短地线", 27)
text(40, 1120, "两通道地都只能接系统 GND；不能把地夹接到 C81 右端或 R41 右端。", 32, bold=True)
text(40, 1180, "先发 DC 整体波形，再发 CH1 的 AC 纹波；截图保留时基、量程、探头倍数和 Vpp。", 29)
text(40, 1240, "图中标记是探头测量位置，不是补锡或飞线要求。PCB 与固件未作修改。", 27)
path = HERE / "示波器测量点-R4.png"
canvas.save(path)
print(path)
