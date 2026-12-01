import runpy,sys,numpy as np
sys.argv=['route.py','RIGHT5','324.8','1446.853','1338.583','663.381','1','1']
src=open('route.py').read().split("dirs = [")[0]
exec(src)
from scipy.ndimage import label
for l in (0,1):
  lab,_=label(free[l]); print('L',l+1,'start comp',lab[sa], (lab==lab[sa]).sum() if lab[sa] else 0,'end comp',lab[sb],(lab==lab[sb]).sum() if lab[sb] else 0)
print('viaok in start comp', (viaok & (label(free[0])[0]==label(free[0])[0][sa])).sum())
print('viaok near end', (viaok & (label(free[0])[0]==label(free[0])[0][sb])).sum())
i,j=sa; print(free[0][i-6:i+7,j-3:j+4].T.astype(int))
