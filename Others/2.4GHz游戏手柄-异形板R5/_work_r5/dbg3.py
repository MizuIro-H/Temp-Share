import sys,numpy as np,os
sys.argv=['route.py']+os.environ['ARGS'].split()
exec(open('route.py').read().split("dirs = [")[0])
from scipy.ndimage import label
st8=np.ones((3,3))
L0,_=label(free[0],st8);L1,_=label(free[1],st8)
def reach(c,l):
  seen0=set();seen1=set();q=[(l,(L0 if l==0 else L1)[c])]
  while q:
    l,k=q.pop()
    if k==0: continue
    S=seen0 if l==0 else seen1
    if k in S: continue
    S.add(k);M=(L0 if l==0 else L1)==k
    other=L1 if l==0 else L0
    for kk in np.unique(other[M&viaok]): q.append((1-l,kk))
  return seen0,seen1
a=reach(sa,SL);b=reach(sb,EL)
print('start',len(a[0]),len(a[1]),'end',len(b[0]),len(b[1]),'meet',bool(a[0]&b[0] or a[1]&b[1]))
m=np.isin(L0,list(a[0]))
print('start top cells',m.sum(), 'bot', np.isin(L1,list(a[1])).sum())
import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
fig,ax=plt.subplots(1,2,figsize=(20,8))
for k,(Lk,S,Sb) in enumerate([(L0,a[0],b[0]),(L1,a[1],b[1])]):
  img=np.zeros(Lk.shape);img[Lk>0]=1;img[np.isin(Lk,list(Sb))]=2;img[np.isin(Lk,list(S))]=3
  ax[k].imshow(img.T,origin='lower',extent=[x0,x0+NX*G,y0,y0+NY*G]);ax[k].plot([A[0],B[0]],[A[1],B[1]],'r+')
  ax[k].set_xlim(100,1500);ax[k].set_ylim(500,1700)
plt.savefig('reach.png',dpi=70)
