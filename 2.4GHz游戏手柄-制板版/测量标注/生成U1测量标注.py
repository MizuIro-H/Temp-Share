# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Render verified PCB test-point locations; never modify the EDA design.

Run: uv run 测量标注/生成U1测量标注.py
Inputs: saved PCB footprint geometry, exported netlist/coordinates, top preview.
"""
from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path
from typing import Any, cast

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
FAB = ROOT / "制造文件"
BLUE = "#48b8ff"
RED = "#ff727b"
YELLOW = "#ffce55"
INK = "#182b3b"
MUTED = "#536573"
BG = "#edf2f6"
COLORS = {8: BLUE, 9: RED, 12: YELLOW}
FONT = Path("C:/Windows/Fonts/msyh.ttc")
BOLD = Path("C:/Windows/Fonts/msyhbd.ttc")


def font(size: int, bold: bool = False):
    return ImageFont.truetype(str(BOLD if bold else FONT), size)


def load_records():
    records = []
    section = uuid = ""
    for line in (ROOT / "pcb/PCB1.epcb2").read_text(encoding="utf-8-sig").splitlines():
        if "||" not in line:
            continue
        header, payload = line.split("||", 1)
        h = json.loads(header)
        payload = payload.rstrip("|")
        if not payload:
            continue  # Some NET/PAD_NET records encode everything in the header.
        v = json.loads(payload)
        if h.get("type") == "DOCHEAD":
            section, uuid = v.get("docType", ""), v.get("uuid", "")
        records.append((section, uuid, h, v))
    return records


records = load_records()
with (FAB / "坐标_全部电子器件.csv").open(encoding="utf-8-sig", newline="") as handle:
    coordinates = {r["Designator"]: r for r in csv.DictReader(handle)}
raw = json.loads((FAB / "PCB网表.json").read_text(encoding="utf-8"))["components"]
components = raw.values() if isinstance(raw, dict) else raw
netlist = {c["props"]["Designator"]: c for c in components}
reference_ids = {
    v["value"]: v["parentId"]
    for section, _, h, v in records
    if section == "PCB" and h.get("type") == "ATTR" and v.get("key") == "Designator"
}


def pads_for(ref: str):
    component_id = reference_ids[ref]
    component = next(v for section, _, h, v in records
                     if section == "PCB" and h.get("type") == "COMPONENT" and h["id"] == component_id)
    title = coordinates[ref]["Footprint"]
    footprint_ids = {uuid for section, uuid, h, v in records
                     if section == "FOOTPRINT" and h.get("type") == "META" and v.get("title") == title}
    assert len(footprint_ids) == 1, (ref, title, footprint_ids)
    footprint_id = next(iter(footprint_ids))
    result = {}
    angle = math.radians(component["angle"])
    assert component["layerId"] == 1, "This annotation is for top-side components only"
    for section, uuid, h, v in records:
        if section != "FOOTPRINT" or uuid != footprint_id or h.get("type") != "PAD":
            continue
        x, y = v["centerX"], v["centerY"]
        absolute_x = component["x"] + x * math.cos(angle) - y * math.sin(angle)
        absolute_y = component["y"] + x * math.sin(angle) + y * math.cos(angle)
        number = str(v["num"])
        result[number] = {
            "x_mm": absolute_x * 0.0254,
            "y_mm": absolute_y * 0.0254,
            "net": netlist[ref]["pinInfoMap"][number]["net"],
        }
    row = coordinates[ref]
    assert abs(result["1"]["x_mm"] - float(row["Pad X"].removesuffix("mm"))) < 0.01
    assert abs(result["1"]["y_mm"] - float(row["Pad Y"].removesuffix("mm"))) < 0.01
    return result


pads = {ref: pads_for(ref) for ref in ("U1", "H7", "R41")}
assert len(pads["U1"]) == 48
assert [pads["U1"][str(n)]["net"] for n in (8, 9, 12)] == ["GND", "+3.3V", "VBUS_SENSE"]
assert pads["H7"]["1"]["net"] == "+3.3V" and pads["H7"]["2"]["net"] == "GND"
assert pads["R41"]["2"]["net"] == "VBUS_SENSE"
bottom = [pads["U1"][str(n)] for n in range(1, 13)]
assert all(abs(p["y_mm"] - bottom[0]["y_mm"]) < 0.001 for p in bottom)
assert all(a["x_mm"] < b["x_mm"] for a, b in zip(bottom, bottom[1:]))
source = Image.open(FAB / "顶面制造预览.png").convert("RGB")
assert source.size == (2002, 1574), "Recalibrate regions if the manufacturing preview changes"


def gray_objects(box):
    x0, y0, x1, y1 = box
    pixel = cast(Any, source.load())  # source is explicitly converted to RGB.
    candidates = {
        (x, y) for y in range(y0, y1) for x in range(x0, x1)
        if 80 <= pixel[x, y][0] <= 200 and max(pixel[x, y]) - min(pixel[x, y]) < 4
    }
    objects = []
    while candidates:
        todo = [candidates.pop()]
        group = []
        while todo:
            x, y = todo.pop()
            group.append((x, y))
            for other in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if other in candidates:
                    candidates.remove(other)
                    todo.append(other)
        if len(group) >= 30:
            objects.append((statistics.mean(p[0] for p in group), statistics.mean(p[1] for p in group)))
    return sorted(objects)


# Calibrate from the twelve actual gray pads in each opposing U1 row.
top_pixels = gray_objects((920, 410, 1080, 457))
bottom_pixels = gray_objects((920, 590, 1080, 640))
assert len(top_pixels) == len(bottom_pixels) == 12
scale_x, offset_x = statistics.linear_regression([p["x_mm"] for p in bottom], [p[0] for p in top_pixels])
y_top = max(p["y_mm"] for p in pads["U1"].values())
y_bottom = bottom[0]["y_mm"]
pixel_top = statistics.median(p[1] for p in top_pixels)
pixel_bottom = statistics.median(p[1] for p in bottom_pixels)
scale_y = (pixel_bottom - pixel_top) / (y_top - y_bottom)
offset_y = pixel_bottom + scale_y * y_bottom


def pixel_for(ref: str, number: str):
    p = pads[ref][number]
    return (offset_x + scale_x * p["x_mm"], offset_y - scale_y * p["y_mm"])


# A distant THT header independently checks scale, orientation, and translation.
h7_pixels = gray_objects((900, 1320, 1100, 1405))
assert len(h7_pixels) == 4
header_errors = [math.dist(pixel_for("H7", str(n)), h7_pixels[n - 1]) for n in range(1, 5)]
assert max(header_errors) < 2.0, header_errors


def text(draw, xy, label, size=28, fill=INK, bold=False):
    draw.text(xy, label, font=font(size, bold), fill=fill)


def marker(draw, point, color, radius=11, label=None):
    x, y = point
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color, outline="white", width=3)
    if label is not None:
        draw.text((x, y), str(label), font=font(max(18, radius), True), fill="#101d28", anchor="mm")


def panel(draw, bounds):
    draw.rounded_rectangle(bounds, radius=22, fill="white", outline="#d4dfe7", width=2)


def zoom_image(width=1050):
    box = (850, 390, 1230, 720)
    scale = width / (box[2] - box[0])
    image = source.crop(box).resize((width, round((box[3] - box[1]) * scale)), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    for number in range(1, 13):
        px, py = pixel_for("U1", str(number))
        x, y = (px - box[0]) * scale, (py - box[1]) * scale
        color = COLORS.get(number, "#e9eef1")
        if number in COLORS:
            draw.rounded_rectangle((x - 11, y - 43, x + 11, y + 43), radius=8, outline=color, width=5)
        # Numbers sit just beyond the pad tips; not on an adjacent component.
        bottom_y = (637 - box[1]) * scale
        draw.rounded_rectangle((x - 14, bottom_y - 16, x + 14, bottom_y + 17), radius=4,
                               fill=color if number in COLORS else "#f7fafc")
        draw.text((x, bottom_y), str(number), font=font(23, True), fill="#152637", anchor="mm")
    x1, y1 = pixel_for("U1", "1")
    draw.line(((x1 - box[0]) * scale - 75, (y1 - box[1]) * scale - 98,
               (x1 - box[0]) * scale - 12, (y1 - box[1]) * scale - 40), fill="white", width=3)
    text(draw, (20, image.height - 65), "白色圆点旁为 PCB 1脚端；下边一排从左向右数。", 24, "white")
    return image


canvas = Image.new("RGB", (2200, 1680), BG)
draw = ImageDraw.Draw(canvas)
text(draw, (40, 22), "R4 主板测量定位｜U1 第 8、9、12 脚", 48, bold=True)
text(draw, (42, 91), "元件面朝上 · USB 朝上 · 按真实封装焊盘编号标注，不按芯片字体方向判断", 29, MUTED)
panel(draw, (25, 146, 1100, 1020))
panel(draw, (1120, 146, 2175, 1110))
text(draw, (45, 157), "整板位置", 29, bold=True)
text(draw, (1140, 157), "U1 局部放大（朝向与左图相同）", 29, bold=True)
overview_width = 1000
overview_scale = overview_width / source.width
overview = source.resize((overview_width, round(source.height * overview_scale)), Image.Resampling.LANCZOS)
origin = (62, 205)
canvas.paste(overview, origin)


def overview_point(ref, number):
    x, y = pixel_for(ref, number)
    return (origin[0] + x * overview_scale, origin[1] + y * overview_scale)


# Highlight the U1 region without pretending the close pads are visible at overview scale.
u1_center = (origin[0] + 998 * overview_scale, origin[1] + 525 * overview_scale)
draw.rounded_rectangle((u1_center[0] - 52, u1_center[1] - 57,
                        u1_center[0] + 52, u1_center[1] + 57), radius=8, outline="white", width=4)
draw.line((u1_center[0] - 52, u1_center[1], 320, 450), fill="white", width=3)
draw.rounded_rectangle((100, 416, 320, 466), radius=9, fill="white")
text(draw, (112, 422), "U1 → 右图放大", 25, bold=True)

for number, color in (("1", RED), ("2", BLUE)):
    marker(draw, overview_point("H7", number), color, radius=11)
r41_point = overview_point("R41", "2")
marker(draw, r41_point, YELLOW, radius=11)
draw.line((r41_point[0] + 10, r41_point[1], 775, 345), fill=YELLOW, width=4)
draw.rounded_rectangle((760, 307, 1045, 365), radius=9, fill="#fff5d3")
text(draw, (773, 317), "R41 右端（检测点）", 25, bold=True)

p1, p2 = overview_point("H7", "1"), overview_point("H7", "2")
for point, center_x, label, color in ((p1, 403, "H7 1脚：3V3", RED), (p2, 728, "H7 2脚：GND", BLUE)):
    draw.line((point[0], point[1] + 11, center_x, 961), fill=color, width=4)
    draw.rounded_rectangle((center_x - 145, 960, center_x + 145, 1008), radius=8, fill=color)
    text(draw, (center_x - 130, 966), label, 25, bold=True)

zoom = zoom_image(1010)
canvas.paste(zoom, (1140, 205))

panel(draw, (25, 1040, 1100, 1500))
text(draw, (48, 1058), "断电后测：同一颜色对应一对表笔落点", 29, bold=True)
rows = [
    (8, BLUE, "H7 2脚 GND  对测  U1 8脚 VSSA", "检查芯片的模拟地引脚连接"),
    (9, RED, "H7 1脚 3V3  对测  U1 9脚 VDDA", "检查芯片的模拟供电引脚连接"),
    (12, YELLOW, "R41 右端  对测  U1 12脚 PA2", "检查 VBUS 检测电压是否接到 MCU"),
]
for index, (number, color, title, subtitle) in enumerate(rows):
    y = 1132 + index * 115
    marker(draw, (83, y + 21), color, radius=28, label=number)
    text(draw, (130, y - 3), title, 32, bold=True)
    text(draw, (132, y + 45), subtitle + "；应接近表笔短接的阻值。", 25, MUTED)

panel(draw, (1120, 1130, 2175, 1500))
text(draw, (1145, 1145), "只看 U1 朝向 H7 的这一排：左 → 右 1～12", 28, bold=True)
draw.rounded_rectangle((1160, 1206, 2140, 1240), radius=5, fill="#304758")
for number in range(1, 13):
    x = 1190 + (number - 1) * 83
    color = COLORS.get(number, "#bcc9d2")
    draw.rounded_rectangle((x - 18, 1232, x + 18, 1310), radius=5, fill=color, outline=INK, width=2)
    draw.text((x, 1345), str(number), font=font(32, True), fill=INK, anchor="mm")
text(draw, (1145, 1400), "8脚与9脚相邻；12脚是下边这一排最右端。", 28, bold=True)
text(draw, (1145, 1442), "勿把下方电容焊盘当作芯片脚，也勿短接相邻脚。", 25, MUTED)

text(draw, (42, 1530), "先拔掉电池、手柄 USB、ST-Link 和串口；测芯片引脚金属与对应节点，不只是测旁边焊盘。", 29, bold=True)
text(draw, (42, 1580), "颜色只表示测量配对，不是要求飞线或补锡短接。图示为 PCB 应焊位置，不代表实物焊接已连通。", 27, MUTED)
text(draw, (42, 1624), "数据来源：PCB1.epcb2 封装焊盘、PCB网表.json、坐标_全部电子器件.csv；未修改 PCB 或固件。", 23, MUTED)

output = OUT / "U1测量点定位-R4.png"
canvas.save(output)
# A separate close-up retains readable pin numbers when the chat scales the overview.
closeup = Image.new("RGB", (1500, 1510), BG)
cd = ImageDraw.Draw(closeup)
text(cd, (30, 20), "U1 放大｜USB 朝上 · 引脚按 PCB 焊盘编号", 38, bold=True)
closeup.paste(zoom_image(1430), (35, 90))
text(cd, (35, 1360), "蓝 8脚 VSSA → H7 2脚；红 9脚 VDDA → H7 1脚", 31, bold=True)
text(cd, (35, 1410), "黄 12脚 PA2 → R41 右端。拔掉所有供电后再测通断。", 31, bold=True)
text(cd, (35, 1460), "PCB 1脚位于 U1 左下角；这一排从左到右为 1～12脚。", 26, MUTED)
closeup_output = OUT / "U1测量点放大-R4.png"
closeup.save(closeup_output)
metadata = {
    "sources": ["pcb/PCB1.epcb2", "制造文件/PCB网表.json", "制造文件/坐标_全部电子器件.csv", "制造文件/顶面制造预览.png"],
    "orientation": "top view, USB up",
    "u1_selected_pads": {str(n): pads["U1"][str(n)] for n in (1, 8, 9, 12)},
    "comparison_points": {"H7": pads["H7"], "R41": pads["R41"]},
    "image_transform": {"scale_x": scale_x, "offset_x": offset_x, "scale_y": scale_y, "offset_y": offset_y},
    "independent_header_pixel_errors": header_errors,
    "verified_u1_pin_count": len(pads["U1"]),
    "outputs": [output.name, closeup_output.name],
}
(OUT / "U1测量点坐标-R4.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(metadata, ensure_ascii=False, indent=2))
print(output)
print(closeup_output)
