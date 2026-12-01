# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Render remaining-button test points from saved PCB geometry; no hardware access."""
from pathlib import Path
import json
from typing import Any
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
helper = OUT / '生成U1测量标注.py'
prefix, marker, _ = helper.read_text(encoding='utf-8').partition('\npads = {ref:')
assert marker
ns: dict[str, Any] = {'__file__': str(helper), '__name__': '_remaining_key_geometry'}
exec(compile(prefix, str(helper), 'exec'), ns)
pads = {ref: ns['pads_for'](ref) for ref in ('U1', 'SW1', 'SW29')}
assert len(pads['U1']) == 48
assert pads['U1']['38']['net'] == pads['SW1']['c']['net'] == pads['SW1']['d']['net'] == 'KEY1'
assert pads['U1']['42']['net'] == pads['SW29']['1']['net'] == pads['SW29']['2']['net'] == 'LEFT5'
left_x = min(p['x_mm'] for p in pads['U1'].values())
left = sorted((k for k, p in pads['U1'].items() if abs(p['x_mm'] - left_x) < 0.001),
              key=lambda k: -pads['U1'][k]['y_mm'])
assert left[1] == '38' and left[5] == '42'
old = json.loads((OUT / 'U1测量点坐标-R4.json').read_text(encoding='utf-8'))
assert max(old['independent_header_pixel_errors']) < 2.0
t = old['image_transform']
source = Image.open(ROOT / '制造文件/顶面制造预览.png').convert('RGB')
assert source.size == (2002, 1574)
GREEN, YELLOW, INK, BG = '#43c98a', '#ffce55', '#182b3b', '#edf2f6'


def font(size, bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc', size)


def xy(ref, number):
    p = pads[ref][number]
    return t['offset_x'] + t['scale_x'] * p['x_mm'], t['offset_y'] - t['scale_y'] * p['y_mm']


def point(draw, x, y, color, label=None, radius=13):
    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color, outline='white', width=3)
    if label is not None:
        draw.text((x, y), label, font=font(21, True), fill=INK, anchor='mm')


# MCU close-up. Number every lead on the left edge to avoid off-by-one counting.
mcu = Image.new('RGB', (1280, 1160), BG)
d = ImageDraw.Draw(mcu)
d.text((25, 20), 'U1 左侧引脚｜元件面朝上，USB 朝上', font=font(36, True), fill=INK)
d.text((25, 78), '38脚=从上第2；42脚=从上第6。只测电阻，不是要求短接。', font=font(25), fill=INK)
box, origin, scale = (875, 390, 1125, 650), (390, 145), 3.4
mcu.paste(source.crop(box).resize((850, 884), Image.Resampling.LANCZOS), origin)
for number in left:
    px, py = xy('U1', number)
    x, y = origin[0] + (px-box[0])*scale, origin[1] + (py-box[1])*scale
    color = GREEN if number == '38' else YELLOW if number == '42' else '#e9eef1'
    if number in ('38', '42'):
        point(d, x, y, color, radius=15)
    d.rounded_rectangle((x-70, y-15, x-30, y+15), radius=4, fill=color)
    d.text((x-50, y), number, font=font(22, True), fill=INK, anchor='mm')
for number, color, label, bounds in (
    ('38', GREEN, '38脚 PA15：L3', (20, 260, 370, 330)),
    ('42', YELLOW, '42脚 PB6：右方向', (20, 520, 370, 590)),
):
    px, py = xy('U1', number)
    target = origin[0] + (px-box[0])*scale, origin[1] + (py-box[1])*scale
    d.line(((bounds[2], (bounds[1]+bounds[3])/2), target), fill=color, width=5)
    d.rounded_rectangle(bounds, radius=12, fill=INK, outline=color, width=3)
    d.text((bounds[0]+12, bounds[1]+16), label, font=font(29, True), fill=color)
d.text((25, 1050), '一端落在芯片的实际金属脚，不要只碰旁边 PCB 焊盘。', font=font(29, True), fill=INK)
d.text((25, 1105), '必须拔掉电池、手柄USB、ST-Link及其他回供路径后，才用 Ω 档。', font=font(26), fill=INK)
mcu_name = '剩余按键-MCU测点-R4.png'
mcu.save(OUT / mcu_name)

canvas = Image.new('RGB', (2200, 1760), BG)
d = ImageDraw.Draw(canvas)
d.text((35, 20), 'R4 剩余两键检查｜L3 与右方向键', font=font(45, True), fill=INK)
d.text((38, 85), '只测两条信号连接；元件面朝上、USB朝上。相同颜色为测量配对，不是飞线或短接指令。', font=font(28), fill=INK)
overview_scale, overview_origin = 1000/source.width, (45, 155)
canvas.paste(source.resize((1000, round(source.height*overview_scale)), Image.Resampling.LANCZOS), overview_origin)
for ref, numbers, color, label in (
    ('SW1', ('c', 'd'), GREEN, 'SW1 / L3'),
    ('SW29', ('1', '2'), YELLOW, 'SW29 / 右方向'),
    ('U1', ('38',), GREEN, 'U1'),
    ('U1', ('42',), YELLOW, None),
):
    for number in numbers:
        px, py = xy(ref, number)
        x, y = overview_origin[0]+px*overview_scale, overview_origin[1]+py*overview_scale
        point(d, x, y, color, radius=9)
    if label:
        px, py = xy(ref, numbers[-1])
        label_x = overview_origin[0]+px*overview_scale
        label_y = overview_origin[1]+py*overview_scale
        d.text((max(48, label_x-60), label_y-42), label, font=font(25, True), fill='white', stroke_width=2, stroke_fill=INK)
canvas.paste(mcu.resize((1000, 906), Image.Resampling.LANCZOS), (1150, 140))

for ref, numbers, color, panel_x, heading, rows in (
    ('SW1', ('c', 'd'), GREEN, 25, '① L3：SW1',
     ('绿色 c 或 d 任一焊点', '对测 U1 的金属38脚', '先不按摇杆，只测连线', '正常应接近表笔本底')),
    ('SW29', ('1', '2'), YELLOW, 1125, '② 右方向：SW29',
     ('橙色 1 或 2 任一焊点', '对测 U1 的金属42脚', '先不按键，只测连线', '正常应接近表笔本底')),
):
    d.rounded_rectangle((panel_x, 1060, panel_x+1050, 1685), radius=20, fill='white', outline='#c6d2dc', width=2)
    d.text((panel_x+22, 1075), heading, font=font(34, True), fill=INK)
    positions = [xy(ref, k) for k in pads[ref]]
    region = (max(0, int(min(p[0] for p in positions)-35)), max(0, int(min(p[1] for p in positions)-35)),
              min(source.width, int(max(p[0] for p in positions)+35)), min(source.height, int(max(p[1] for p in positions)+35)))
    ratio = min(470/(region[2]-region[0]), 490/(region[3]-region[1]))
    size = round((region[2]-region[0])*ratio), round((region[3]-region[1])*ratio)
    panel_origin = panel_x+25, 1150
    canvas.paste(source.crop(region).resize(size, Image.Resampling.LANCZOS), panel_origin)
    for number in numbers:
        px, py = xy(ref, number)
        x, y = panel_origin[0]+(px-region[0])*ratio, panel_origin[1]+(py-region[1])*ratio
        point(d, x, y, color, label=number, radius=18)
    for i, line in enumerate(rows):
        d.text((panel_x+520, 1180+i*76), line, font=font(29, i==1), fill=INK)
d.text((35, 1710), '若翻到背面看焊点，左右会镜像；不要直接按此顶视图的左右猜点。难以定位时先拍近照。', font=font(27), fill=INK)
overview_name = '剩余按键检查-R4.png'
canvas.save(OUT / overview_name)
metadata = {'orientation': 'top view, USB up', 'pads': pads,
            'left_row_top_to_bottom': left,
            'independent_header_pixel_errors': old['independent_header_pixel_errors'],
            'image_transform': t, 'outputs': [overview_name, mcu_name]}
(OUT / '剩余按键检查点-R4.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'outputs': metadata['outputs'], 'selected': {n: pads['U1'][n] for n in ('38', '42')},
                  'left_row_top_to_bottom': left}, ensure_ascii=False, indent=2))
