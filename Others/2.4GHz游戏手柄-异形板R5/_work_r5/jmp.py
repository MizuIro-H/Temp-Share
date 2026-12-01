import sys,os
sys.argv=['rr.py']
src=open('rr.py').read().split("ripcnt = {}")[0]
exec(src)
hardnets=set(); ripcnt={}
net='RIGHT5'
hard,soft,viaok,own=build(net)
hard[1]|=soft[1]>0; soft[0]=(soft[0]>0).astype(np.int16)
groups,m,(L0,L1,f)=components(net,own)
pa=[p for p in pads if p[0]=='U1_18'][0]
i,j=cell(pa[3],pa[4])
A_=[np.zeros((NX,NY),bool),np.zeros((NX,NY),bool)];A_[0][i,j]=True
B_=[np.zeros((NX,NY),bool),np.zeros((NX,NY),bool)]
for gr in groups:
  if any(p[0]=='SW34_1' for p in gr):
    for p in gr:
      ii,jj=cell(p[3],p[4])
      for l in players(p[2],p[7]): B_[l][ii,jj]=True
src_=[(ii,jj,l) for l in (0,1) for ii,jj in zip(*np.nonzero(B_[l]))]
SOFT_=float(os.environ.get('SOFT',300))
import builtins
globals()['SOFT']=SOFT_
path=astar(hard,soft,viaok,src_,A_,[(i,j)])
if path is None: print('none');sys.exit()
runs=[];cur=None
for s in path:
  c=s[2]==0 and soft[0][s[0],s[1]]>0
  if c and cur is None: cur=[s]
  elif c: cur.append(s)
  elif cur: runs.append(cur);cur=None
cross=[]
for r in runs:
  ns=set()
  for (a,b,l,_) in r:
    for L in lines.values():
      if L['ly']==1 and L['net']!=net:
        (i0,i1,j0,j1),mm=line_mask(L['a'],L['b'],L['c'],L['d'],L['w'])
        if i0<=a<i1 and j0<=b<j1 and mm[a-i0,b-j0]: ns.add(L['net'])
  cross.append((round(x0+r[0][0]*G),round(y0+r[0][1]*G),round(x0+r[-1][0]*G),round(y0+r[-1][1]*G),round(len(r)*G),sorted(ns)))
print('crossings',len(cross));[print(c) for c in cross]
print('vias',sum(1 for a,b in zip(path,path[1:]) if a[2]!=b[2]))
