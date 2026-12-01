import json,sys,matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Circle
x0,x1,y0,y1=map(float,sys.argv[1:5]);hl=sys.argv[6].split(',') if len(sys.argv)>6 else []
g=json.load(open('geo.json'));fig,ax=plt.subplots(figsize=(14,14*(y1-y0)/(x1-x0)))
col={1:'red',2:'blue'}
for i,n,ly,a,b,c,d,w in g['L']:
  if max(a,c)<x0 or min(a,c)>x1 or max(b,d)<y0 or min(b,d)>y1: continue
  ax.plot([a,c],[b,d],color=('lime' if n in hl else col.get(ly,'gray')),lw=w*72/((x1-x0)/14),alpha=.6,solid_capstyle='round')
for i,n,x,y,dm in g['V']:
  if x0<x<x1 and y0<y<y1: ax.add_patch(Circle((x,y),dm/2,color='orange' if n not in hl else 'lime'))
for nm,n,ly,x,y,r,pad,hole in g['P']:
  if not(x0<x<x1 and y0<y<y1): continue
  try: w,h=pad[1],pad[2]
  except: w=h=20
  if r in(90,270,-90): w,h=h,w
  ax.add_patch(Rectangle((x-w/2,y-h/2),w,h,fill=False,ec='lime' if n in hl else ('black' if ly==12 else ('darkred' if ly==1 else 'navy')),lw=1))
  ax.text(x,y,f'{nm}\n{n}',fontsize=5,ha='center',va='center')
ax.set_xlim(x0,x1);ax.set_ylim(y0,y1);ax.set_aspect('equal');ax.grid(alpha=.3)
plt.savefig(sys.argv[5],dpi=110,bbox_inches='tight')
