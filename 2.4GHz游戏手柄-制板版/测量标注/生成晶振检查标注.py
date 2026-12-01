# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Mark HSE continuity pairs from saved footprint geometry, not visual guesses."""
from pathlib import Path
import json
from typing import Any

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
# Reuse only the audited parser/coordinate-loading prefix. Do not execute the
# old generator's rendering or writes, which would overwrite unrelated images.
helper = OUT / '生成U1测量标注.py'
parser_source, separator, _ = helper.read_text(encoding='utf-8').partition('\npads = {ref:')
assert separator, 'Existing parser layout changed; inspect before proceeding'
namespace: dict[str, Any] = {'__file__': str(helper), '__name__': '_hse_geometry_only'}
exec(compile(parser_source, str(helper), 'exec'), namespace)
pads = {ref: namespace['pads_for'](ref) for ref in ('U1', 'X2', 'C66', 'C67')}
assert pads['U1']['5']['net'] == pads['C66']['2']['net'] == pads['X2']['2']['net'] == 'OSC_IN'
assert pads['U1']['6']['net'] == pads['C67']['2']['net'] == pads['X2']['1']['net'] == 'OSC_OUT'
assert pads['C66']['1']['net'] == pads['C67']['1']['net'] == 'GND'
assert pads['C66']['2']['y_mm'] > pads['C66']['1']['y_mm']
assert pads['C67']['2']['y_mm'] > pads['C67']['1']['y_mm']
transform = json.loads((OUT / 'U1测量点坐标-R4.json').read_text(encoding='utf-8'))['image_transform']
source = Image.open(ROOT / '制造文件/顶面制造预览.png').convert('RGB')
assert source.size == (2002, 1574)
box = (710, 390, 1250, 780)
scale = 2.6
origin = (55, 115)
image = Image.new('RGB', (1520, 1610), '#edf2f6')
image.paste(source.crop(box).resize((1404, 1014), Image.Resampling.LANCZOS), origin)
draw = ImageDraw.Draw(image)
GREEN = '#55edbe'
ORANGE = '#ffb454'
FONT = 'C:/Windows/Fonts/msyh.ttc'
BOLD = 'C:/Windows/Fonts/msyhbd.ttc'


def text(x, y, value, size=28, fill='#172c3d', bold=False):
    draw.text((x, y), value, font=ImageFont.truetype(BOLD if bold else FONT, size), fill=fill)


def point(ref, pin):
    p = pads[ref][str(pin)]
    px = transform['offset_x'] + transform['scale_x'] * p['x_mm']
    py = transform['offset_y'] - transform['scale_y'] * p['y_mm']
    assert box[0] < px < box[2] and box[1] < py < box[3], (ref, pin, px, py)
    return origin[0] + (px - box[0]) * scale, origin[1] + (py - box[1]) * scale


def dot(ref, pin, color, radius=10):
    x, y = point(ref, pin)
    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color, outline='white', width=3)
    return x, y


def label(ref, pin, color, bounds, value):
    target = dot(ref, pin, color)
    x0, y0, x1, y1 = bounds
    draw.line((target, ((x0+x1)/2, y0 if target[1] < y0 else y1)), fill=color, width=4)
    draw.rounded_rectangle(bounds, radius=10, fill='#172c3d', outline=color, width=3)
    text(x0+12, y0+8, value, 26, color, True)


text(35, 18, '外部晶振链路检查｜X2 / C66 / C67 / U1 第5、6脚', 38, bold=True)
text(35, 72, '元件面朝上，USB朝上。绿色 OSC_IN；橙色 OSC_OUT。颜色不是飞线指示。', 25)
for n in range(1, 13):
    x, y = point('U1', n)
    color = GREEN if n == 5 else ORANGE if n == 6 else '#f0f4f6'
    draw.rounded_rectangle((x-12, y+60, x+12, y+90), radius=3, fill=color)
    draw.text((x, y+75), str(n), font=ImageFont.truetype(BOLD, 18), fill='#172c3d', anchor='mm')
label('U1', 5, GREEN, (310, 735, 610, 785), 'U1 5脚：OSC_IN')
label('U1', 6, ORANGE, (850, 735, 1170, 785), 'U1 6脚：OSC_OUT')
label('C66', 2, GREEN, (80, 990, 430, 1040), 'C66 上端：OSC_IN')
label('C67', 2, ORANGE, (1070, 990, 1440, 1040), 'C67 上端：OSC_OUT')
x2 = sorted(pads['X2'].items(), key=lambda item: item[1]['x_mm'])
assert abs(x2[0][1]['y_mm'] - x2[1][1]['y_mm']) < 0.01
left_pin, left = x2[0]
right_pin, right = x2[1]
label('X2', left_pin, GREEN if left['net'] == 'OSC_IN' else ORANGE,
      (385, 1070, 715, 1120), 'X2 左脚：' + left['net'])
label('X2', right_pin, GREEN if right['net'] == 'OSC_IN' else ORANGE,
      (790, 1070, 1120, 1120), 'X2 右脚：' + right['net'])
text(35, 1150, '断开全部供电后，用电阻/通断档测；应接近表笔自身短接阻值：', 30, bold=True)
rows = [
    ('① U1 实际金属5脚  对测  C66 上端', GREEN),
    ('② U1 实际金属6脚  对测  C67 上端', ORANGE),
    ('③ X2 左侧实际金属脚  对测  ' + ('C66' if left['net'] == 'OSC_IN' else 'C67') + ' 上端', GREEN if left['net'] == 'OSC_IN' else ORANGE),
    ('④ X2 右侧实际金属脚  对测  ' + ('C66' if right['net'] == 'OSC_IN' else 'C67') + ' 上端', GREEN if right['net'] == 'OSC_IN' else ORANGE),
]
for i, (value, color) in enumerate(rows):
    y = 1210+i*59
    draw.rounded_rectangle((35, y, 1480, y+50), radius=8, fill='#172c3d')
    text(48, y+6, value, 29, color, True)
text(35, 1460, 'C66、C67 均应为33pF：立创发货编号 #25 / C107115。', 30, bold=True)
text(35, 1510, '先拔电池、手柄USB、ST-Link和所有外接线。不能带电测电阻；不要跨接相邻脚。', 25)
text(35, 1554, '数据源：PCB1.epcb2 + PCB网表 + 实际焊盘坐标。标注不代表实物焊点已经导通。', 23)
output = OUT / '晶振检查点-R4.png'
image.save(output)
print(json.dumps({'selected_pads': {r: {p:v for p,v in pins.items() if r != 'U1' or p in ('5','6')} for r,pins in pads.items()}, 'output': str(output)}, ensure_ascii=False, indent=2))
