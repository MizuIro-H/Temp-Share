# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Mark the MCU side of the SWD path from verified footprint geometry."""
from pathlib import Path
from typing import Any
import json
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
helper = OUT / '生成U1测量标注.py'
prefix, marker, _ = helper.read_text(encoding='utf-8').partition('\npads = {ref:')
assert marker
ns: dict[str, Any] = {'__file__': str(helper), '__name__': '_swd_geometry'}
exec(compile(prefix, str(helper), 'exec'), ns)
pads = ns['pads_for']('U1')
assert pads['34']['net'] == 'SWDIO' and pads['37']['net'] == 'SWCLK'
top_y = max(p['y_mm'] for p in pads.values())
left_x = min(p['x_mm'] for p in pads.values())
top = sorted((k for k,p in pads.items() if abs(p['y_mm']-top_y)<0.001), key=lambda k:pads[k]['x_mm'])
left = sorted((k for k,p in pads.items() if abs(p['x_mm']-left_x)<0.001), key=lambda k:-pads[k]['y_mm'])
assert top[2] == '34' and left[0] == '37'
t = json.loads((OUT / 'U1测量点坐标-R4.json').read_text(encoding='utf-8'))['image_transform']
source = Image.open(ROOT / '制造文件/顶面制造预览.png').convert('RGB')
assert source.size == (2002, 1574)
box = (875, 390, 1125, 650)
scale = 4
origin = (140, 130)
im = Image.new('RGB', (1280, 1480), '#edf2f6')
im.paste(source.crop(box).resize((1000,1040), Image.Resampling.LANCZOS), origin)
d = ImageDraw.Draw(im)
font = 'C:/Windows/Fonts/msyh.ttc'
bold = 'C:/Windows/Fonts/msyhbd.ttc'
d.text((28,20), 'SWD芯片端检查｜元件面朝上，USB朝上', font=ImageFont.truetype(bold,38), fill='#182b3b')
d.text((28,78), '只测导通，不是要求短接或飞线。必须拔掉所有供电和外接线。', font=ImageFont.truetype(font,27), fill='#40566a')
for number, color, label, label_box in (
    ('34','#ffce55','34脚 SWDIO：上边从左第3脚',(250,135,1000,195)),
    ('37','#48b8ff','37脚 SWCLK：左边最上面一脚',(30,1030,1050,1090)),
):
    p = pads[number]
    x = origin[0]+(t['offset_x']+t['scale_x']*p['x_mm']-box[0])*scale
    y = origin[1]+(t['offset_y']-t['scale_y']*p['y_mm']-box[1])*scale
    d.ellipse((x-15,y-15,x+15,y+15), fill=color, outline='white', width=4)
    x0,y0,x1,y1 = label_box
    anchor = ((x0+x1)/2, y1 if number=='34' else y0)
    d.line((anchor,(x,y)), fill=color, width=5)
    d.rounded_rectangle(label_box, radius=12, fill='#182b3b', outline=color, width=3)
    d.text((x0+15,y0+10),label,font=ImageFont.truetype(bold,30),fill=color)
for index,number in enumerate(top):
    p=pads[number]
    x=origin[0]+(t['offset_x']+t['scale_x']*p['x_mm']-box[0])*scale
    y=origin[1]+(t['offset_y']-t['scale_y']*p['y_mm']-box[1])*scale-55
    d.text((x,y),number,font=ImageFont.truetype(bold,21),fill='#ffffff',anchor='mm')
d.text((35,1200),'① H7 的3脚焊点  对测  U1实际金属34脚',font=ImageFont.truetype(bold,32),fill='#735600')
d.text((35,1260),'② H7 的4脚焊点  对测  U1实际金属37脚',font=ImageFont.truetype(bold,32),fill='#086a9d')
d.text((35,1330),'应接近表笔短接阻值。不要只量芯片旁的PCB焊盘。',font=ImageFont.truetype(font,29),fill='#182b3b')
d.text((35,1390),'位置依据：PCB1.epcb2、PCB网表、CSV及已校准制造预览。',font=ImageFont.truetype(font,25),fill='#40566a')
path=OUT/'SWD芯片端检查-R4.png'
im.save(path)
print(json.dumps({'top_row_left_to_right':top,'left_row_top_to_bottom':left,'selected':{k:pads[k] for k in ('34','37')},'output':str(path)},ensure_ascii=False,indent=2))
