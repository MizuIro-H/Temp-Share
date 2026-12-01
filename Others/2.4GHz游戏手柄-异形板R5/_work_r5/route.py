import json, sys, heapq, math
import numpy as np
from matplotlib.path import Path

NET = sys.argv[1]
A = tuple(map(float, sys.argv[2:4])); B = tuple(map(float, sys.argv[4:6]))
import os
G = float(os.environ.get("G",5)); TW = float(os.environ.get("TW",10)); CL = float(os.environ.get("CL",9)); VD = float(os.environ.get("VD",24)); VH = 12.0
g = json.load(open(os.environ.get("GEO","geo.json"))); ol = json.load(open("ol.json"))
RIP = set(os.environ.get("RIP","").split(","))
g["L"]=[l for l in g["L"] if l[1] not in RIP]; g["V"]=[v for v in g["V"] if v[1] not in RIP]
poly = ol[0]['polygon']
pts = [(poly[0], poly[1])]; i = 3
while i < len(poly):
    if isinstance(poly[i], str): i += 1; continue
    pts.append((poly[i], poly[i+1])); i += 2
xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
x0, y0 = min(xs), min(ys)
NX = int((max(xs)-x0)/G)+2; NY = int((max(ys)-y0)/G)+2
gx = x0 + np.arange(NX)*G; gy = y0 + np.arange(NY)*G
XX, YY = np.meshgrid(gx, gy, indexing='ij')
P = np.stack([XX.ravel(), YY.ravel()], 1)
inside = Path(pts).contains_points(P).reshape(NX, NY)
# distance to outline edge
def segdist(px, py, ax, ay, bx, by):
    dx, dy = bx-ax, by-ay; L = dx*dx+dy*dy or 1e-9
    t = np.clip(((px-ax)*dx+(py-ay)*dy)/L, 0, 1)
    return np.hypot(px-(ax+t*dx), py-(ay+t*dy))
dedge = np.full((NX, NY), 1e9)
for k in range(len(pts)):
    a = pts[k]; b = pts[(k+1) % len(pts)]
    dedge = np.minimum(dedge, segdist(XX, YY, *a, *b))
free = [inside & (dedge > 12+TW/2+2), inside & (dedge > 12+TW/2+2)]  # layer1 idx0, layer2 idx1
def block(layers, mask):
    for l in layers: free[l] &= ~mask
def box(cx, cy, r):
    i0 = max(0, int((cx-r-x0)/G)-1); i1 = min(NX, int((cx+r-x0)/G)+2)
    j0 = max(0, int((cy-r-y0)/G)-1); j1 = min(NY, int((cy+r-y0)/G)+2)
    return i0, i1, j0, j1
m = TW/2 + CL
for _, n, ly, a, b, c, d, w in g['L']:
    if n == NET or ly not in (1, 2): continue
    r = w/2 + m
    i0 = max(0, int((min(a, c)-r-x0)/G)-1); i1 = min(NX, int((max(a, c)+r-x0)/G)+2)
    j0 = max(0, int((min(b, d)-r-y0)/G)-1); j1 = min(NY, int((max(b, d)+r-y0)/G)+2)
    sub = segdist(XX[i0:i1, j0:j1], YY[i0:i1, j0:j1], a, b, c, d) < r
    free[ly-1][i0:i1, j0:j1] &= ~sub
for _, n, x, y, dm in g['V']:
    if n == NET: continue
    r = dm/2 + m; i0, i1, j0, j1 = box(x, y, r)
    sub = np.hypot(XX[i0:i1, j0:j1]-x, YY[i0:i1, j0:j1]-y) < r
    for l in (0, 1): free[l][i0:i1, j0:j1] &= ~sub
for nm, n, ly, x, y, rot, pad, hole in g['P']:
    try: w, h = float(pad[1]), float(pad[2])
    except Exception: w = h = 30
    if hole and n == NET: pass
    if n == NET: continue
    th = math.radians(rot or 0); c_, s_ = math.cos(th), math.sin(th)
    r = math.hypot(w, h)/2 + m; i0, i1, j0, j1 = box(x, y, r)
    dx = XX[i0:i1, j0:j1]-x; dy = YY[i0:i1, j0:j1]-y
    u = dx*c_+dy*s_; v = -dx*s_+dy*c_
    ex = np.maximum(np.abs(u)-w/2, 0); ey = np.maximum(np.abs(v)-h/2, 0)
    sub = np.hypot(ex, ey) < m
    layers = (0, 1) if ly == 12 else ((0,) if ly == 1 else (1,))
    if hole:  # hole clearance on both layers
        layers = (0, 1)
    for l in layers: free[l][i0:i1, j0:j1] &= ~sub
# via allowed where both layers clear by via radius
vr = int(math.ceil((VD/2 - TW/2)/G))
from scipy.ndimage import binary_erosion
st = np.hypot(*np.meshgrid(np.arange(-vr, vr+1), np.arange(-vr, vr+1))) <= vr
viaok = binary_erosion(free[0], st) & binary_erosion(free[1], st)
def cell(p): return int(round((p[0]-x0)/G)), int(round((p[1]-y0)/G))
sa, sb = cell(A), cell(B)
SL = int(sys.argv[6]) - 1; EL = int(sys.argv[7]) - 1
for nm, n, ly, x, y, rot, pad, hole in g['P']:
    if n != NET: continue
    w, h_ = float(pad[1]), float(pad[2])
    th = math.radians(rot or 0); c_, s_ = math.cos(th), math.sin(th)
    i0, i1, j0, j1 = box(x, y, math.hypot(w, h_)/2)
    dx = XX[i0:i1, j0:j1]-x; dy = YY[i0:i1, j0:j1]-y
    u = dx*c_+dy*s_; v = -dx*s_+dy*c_
    sub = (np.abs(u) <= w/2) & (np.abs(v) <= h_/2)
    for l in ((0, 1) if ly == 12 else ((0,) if ly == 1 else (1,))): free[l][i0:i1, j0:j1] |= sub
for l, c in ((SL, sa), (EL, sb)): free[l][c] = True
dirs = [(1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)]
def h(i, j): return math.hypot(i-sb[0], j-sb[1])
start = (sa[0], sa[1], SL, -1)
dist = {start: 0}; pq = [(h(*sa), 0, start)]; prev = {}
goal = None
while pq:
    f, cost, s = heapq.heappop(pq)
    if dist.get(s, 1e18) < cost: continue
    i, j, l, dr = s
    if (i, j) == sb and l == EL: goal = s; break
    for k, (di, dj) in enumerate(dirs):
        ni, nj = i+di, j+dj
        if not (0 <= ni < NX and 0 <= nj < NY) or not free[l][ni, nj]: continue
        nc = cost + math.hypot(di, dj) + (0.5 if dr not in (-1, k) else 0) + (0.3 if l == 1 else 0)
        ns = (ni, nj, l, k)
        if nc < dist.get(ns, 1e18): dist[ns] = nc; prev[ns] = s; heapq.heappush(pq, (nc+h(ni, nj), nc, ns))
    if viaok[i, j]:
        ns = (i, j, 1-l, -1); nc = cost + 40
        if nc < dist.get(ns, 1e18): dist[ns] = nc; prev[ns] = s; heapq.heappush(pq, (nc+h(i, j), nc, ns))
if not goal: print(json.dumps({'ok': False})); sys.exit()
path = [goal]
while path[-1] in prev: path.append(prev[path[-1]])
path.reverse()
# compress into segments / vias
segs = []; vias = []
pts2 = [(x0+s[0]*G, y0+s[1]*G, s[2]) for s in path]
pts2[0] = (A[0], A[1], pts2[0][2]); pts2[-1] = (B[0], B[1], pts2[-1][2])
run = [pts2[0]]
for p in pts2[1:]:
    if p[2] != run[-1][2]:
        vias.append((run[-1][0], run[-1][1])); segs.append(run); run = [p]; continue
    run.append(p)
segs.append(run)
out = []
for r in segs:
    keep = [r[0]]
    for k in range(1, len(r)-1):
        a, b, c = keep[-1], r[k], r[k+1]
        if abs((b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0])) > 1e-6: keep.append(b)
    if len(r) > 1: keep.append(r[-1])
    for a, b in zip(keep, keep[1:]):
        if (a[0], a[1]) != (b[0], b[1]): out.append([a[2]+1, a[0], a[1], b[0], b[1]])
print(json.dumps({'ok': True, 'lines': out, 'vias': vias}))
