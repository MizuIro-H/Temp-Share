# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Right-stick X trace checks from saved geometry. Never access hardware."""
from pathlib import Path
from typing import Any
import json
from PIL import Image, ImageDraw, ImageFont
OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
helper = OUT / '生成U1测量标注.py'
prefix, marker, _ = helper.read_text(encoding='utf-8').partition('\npads = {ref:')
assert marker
ns: dict[str, Any] = {'__file__': str(helper), '__name__': '_right_x_geometry'}
exec(compile(prefix, str(helper), 'exec'), ns)
pads = {ref: ns['pads_for'](ref) for ref in ('U1', 'R3', 'SW2')}
assert pads['U1']['13']['net'] == pads['R3']['2']['net'] == 'ADC2_X'
assert pads['R3']['1']['net'] == pads['SW2']['2']['net'] == '$1N10'
assert pads['R3']['1']['y_mm'] > pads['R3']['2']['y_mm']
right_x = max(p['x_mm'] for p in pads['U1'].values())
right = sorted((k for k, p in pads['U1'].items() if abs(p['x_mm']-right_x)<0.001), key=lambda k:pads['U1'][k]['y_mm'])
assert right[0] == '13'
assert all(abs(pads['SW2'][k]['x_mm']-pads['SW2']['2']['x_mm'])<0.001 for k in ('1','3'))
assert min(pads['SW2']['1']['y_mm'], pads['SW2']['3']['y_mm']) < pads['SW2']['2']['y_mm'] < max(pads['SW2']['1']['y_mm'], pads['SW2']['3']['y_mm'])
old = json.loads((OUT / 'U1测量点坐标-R4.json').read_text(encoding='utf-8'))
assert max(old['independent_header_pixel_errors']) < 2.0
t = old['image_transform']
source = Image.open(ROOT / '制造文件/顶面制造预览.png').convert('RGB')
assert source.size == (2002,1574)
INK, GREEN, YELLOW = '#182b3b', '#43c98a', '#ffce55'
def font(size, bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc',size)
def xy(ref, number):
    p = pads[ref][number]
    return t['offset_x']+t['scale_x']*p['x_mm'], t['offset_y']-t['scale_y']*p['y_mm']
def mark(draw, point, color, radius=15):
    x,y=point
    draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=color,outline='white',width=3)
im = Image.new('RGB',(1800,1570),'#edf2f6')
d = ImageDraw.Draw(im)
d.text((30,18),'右摇杆 X 轴断电检查｜元件面朝上，USB朝上',font=font(38,True),fill=INK)
d.text((32,78),'先拔两路USB、电池及其他回供。图示是测量配对，不是短接或飞线。',font=font(26),fill=INK)
points=[xy('U1','13'),xy('R3','1'),xy('R3','2')]
box=(int(min(p[0] for p in points)-155),int(min(p[1] for p in points)-70),int(max(p[0] for p in points)+95),int(max(p[1] for p in points)+90))
scale=1500/(box[2]-box[0]);origin=(80,155)
size=(1500,round((box[3]-box[1])*scale))
im.paste(source.crop(box).resize(size,Image.Resampling.LANCZOS),origin)
def local(ref,number):
    px,py=xy(ref,number)
    return origin[0]+(px-box[0])*scale,origin[1]+(py-box[1])*scale
for ref,number,color in [('U1','13',GREEN),('R3','2',GREEN),('R3','1',YELLOW)]:
    mark(d,local(ref,number),color)
for ref,number,label,color,bounds in (
    ('U1','13','U1 金属13脚 PA3',GREEN,(30,750,450,810)),
    ('R3','1','R3 上端 = 1脚',YELLOW,(1300,220,1750,280)),
    ('R3','2','R3 下端 = 2脚',GREEN,(1300,640,1750,700)),
):
    p=local(ref,number)
    anchor=((bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2)
    d.line((anchor,p),fill=color,width=4)
    d.rounded_rectangle(bounds,radius=12,fill=INK,outline=color,width=3)
    d.text((bounds[0]+12,bounds[1]+11),label,font=font(28,True),fill=color)
d.text((35,850),'13脚是 U1 右侧一排最下边那脚；轻触实际金属腿，不要只碰PCB焊盘。',font=font(27,True),fill=INK)
# Full joystick footprint identifies its right-hand potentiometer middle pin.
all_points=[xy('SW2',k) for k in pads['SW2']]
region=(int(min(p[0] for p in all_points)-25),int(min(p[1] for p in all_points)-25),int(max(p[0] for p in all_points)+25),int(max(p[1] for p in all_points)+25))
ratio=min(650/(region[2]-region[0]),480/(region[3]-region[1]));so=(45,970)
sz=(round((region[2]-region[0])*ratio),round((region[3]-region[1])*ratio))
im.paste(source.crop(region).resize(sz,Image.Resampling.LANCZOS),so)
d.text((40,915),'SW2 右摇杆：右侧三脚的中间脚 = 2',font=font(30,True),fill=INK)
for number in ('1','2','3'):
    px,py=xy('SW2',number);p=(so[0]+(px-region[0])*ratio,so[1]+(py-region[1])*ratio)
    mark(d,p,YELLOW if number=='2' else '#c3ced8',18)
    d.text(p,number,font=font(22,True),fill=INK,anchor='mm')
rows=[('① R3 下端 ↔ U1 金属13脚','应接近表笔短接本底',GREEN),('② R3 上端 ↔ SW2 中间脚','应接近表笔短接本底',YELLOW),('③ R3 上端 ↔ 下端','约1kΩ；在板可能受并联影响','#ffffff')]
for i,(title,note,color) in enumerate(rows):
    y=975+i*150
    d.rounded_rectangle((780,y,1750,y+118),radius=12,fill=color,outline='#bcc9d4',width=2)
    d.text((800,y+10),title,font=font(28,True),fill=INK)
    d.text((800,y+58),note,font=font(27),fill=INK)
d.text((35,1505),'先不按/转摇杆。报告实际Ω值与是否稳定；若翻背面，左右会镜像。',font=font(28),fill=INK)
name='右摇杆X检查-R4.png'
im.save(OUT/name)
metadata={'orientation':'top view, USB up','pads':pads,'right_row_bottom_to_top':right,'series_resistance_ohm':1000,'output':name,'sources':['pcb/PCB1.epcb2','制造文件/PCB网表.json','制造文件/坐标_全部电子器件.csv','制造文件/顶面制造预览.png']}
(OUT/'右摇杆X检查点-R4.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
print(str(OUT/name))
