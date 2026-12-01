import sys,numpy as np,os
sys.argv=['route.py','RIGHT5','324.8','1446.853','1338.583','663.381','1','1']
exec(open('route.py').read().split("dirs = [")[0])
import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
i,j=sa;R=int(80/G)
fig,ax=plt.subplots(1,3,figsize=(18,6))
for k,mm in enumerate([free[0],free[1],viaok]):
  ax[k].imshow(mm[i-R:i+R,j-R:j+R].T,origin='lower',extent=[A[0]-80,A[0]+80,A[1]-80,A[1]+80]);ax[k].plot(A[0],A[1],'r+')
plt.savefig('fm.png')
