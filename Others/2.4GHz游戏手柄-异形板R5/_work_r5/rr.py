"""Rip-up & reroute for a 2-layer board. Units mil.
usage: rr.py NET [NET...]   env: G TW CL VD MAXRIP
writes rr_out.json: {"del_lines":[ids], "del_vias":[ids], "lines":[[net,layer,x1,y1,x2,y2,w]], "vias":[[net,x,y]]}
"""
import json, sys, heapq, math, os
import numpy as np
from matplotlib.path import Path
from scipy.ndimage import binary_erosion

G = float(os.environ.get("G", 5)); TW = float(os.environ.get("TW", 8)); CL = float(os.environ.get("CL", 6.5))
VD = float(os.environ.get("VD", 24)); MAXRIP = int(os.environ.get("MAXRIP", 300))
SOFT = float(os.environ.get("SOFT", 60))
g = json.load(open("geo.json")); ol = json.load(open("ol.json"))
PROTECT = set(os.environ.get("PROTECT", "GND,+3.3V,USB_VBUS,USB_DP,USB_DM,VBAT,+5V,OSC_IN,OSC_OUT,USB_5V,VSYS").split(","))

poly = ol[0]['polygon']; pts = [(poly[0], poly[1])]; i = 3
while i < len(poly):
    if isinstance(poly[i], str): i += 1; continue
    pts.append((poly[i], poly[i+1])); i += 2
xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
x0, y0 = min(xs), min(ys)
NX = int((max(xs)-x0)/G)+2; NY = int((max(ys)-y0)/G)+2
gx = x0+np.arange(NX)*G; gy = y0+np.arange(NY)*G
XX, YY = np.meshgrid(gx, gy, indexing='ij')
inside = Path(pts).contains_points(np.stack([XX.ravel(), YY.ravel()], 1)).reshape(NX, NY)

def segdist(px, py, ax, ay, bx, by):
    dx, dy = bx-ax, by-ay; L = dx*dx+dy*dy or 1e-9
    t = np.clip(((px-ax)*dx+(py-ay)*dy)/L, 0, 1)
    return np.hypot(px-(ax+t*dx), py-(ay+t*dy))
dedge = np.full((NX, NY), 1e9)
for k in range(len(pts)):
    dedge = np.minimum(dedge, segdist(XX, YY, *pts[k], *pts[(k+1) % len(pts)]))
board = inside & (dedge > 12+TW/2+1)

def win(x1, y1, x2, y2, r):
    i0 = max(0, int((min(x1, x2)-r-x0)/G)-1); i1 = min(NX, int((max(x1, x2)+r-x0)/G)+2)
    j0 = max(0, int((min(y1, y2)-r-y0)/G)-1); j1 = min(NY, int((max(y1, y2)+r-y0)/G)+2)
    return i0, i1, j0, j1
M = TW/2+CL
def line_mask(a, b, c, d, w, extra=M):
    i0, i1, j0, j1 = win(a, b, c, d, w/2+extra)
    return (i0, i1, j0, j1), segdist(XX[i0:i1, j0:j1], YY[i0:i1, j0:j1], a, b, c, d) < w/2+extra
def pad_mask(x, y, rot, w, h, extra):
    th = math.radians(rot or 0); c_, s_ = math.cos(th), math.sin(th)
    r = math.hypot(w, h)/2+extra; i0, i1, j0, j1 = win(x, y, x, y, r)
    dx = XX[i0:i1, j0:j1]-x; dy = YY[i0:i1, j0:j1]-y
    u = dx*c_+dy*s_; v = -dx*s_+dy*c_
    return (i0, i1, j0, j1), np.hypot(np.maximum(np.abs(u)-w/2, 0), np.maximum(np.abs(v)-h/2, 0)) < extra
def padwh(p):
    try: return float(p[6][1]), float(p[6][2])
    except Exception: return 30., 30.
def players(ly, hole): return (0, 1) if (ly == 12 or hole) else ((0,) if ly == 1 else (1,))

# state
lines = {l[0]: dict(id=l[0], net=l[1], ly=l[2], a=l[3], b=l[4], c=l[5], d=l[6], w=l[7], new=False) for l in g['L'] if l[2] in (1, 2)}
vias = {v[0]: dict(id=v[0], net=v[1], x=v[2], y=v[3], d=v[4], new=False) for v in g['V']}
pads = g['P']
deleted_l, deleted_v = set(), set()
nid = [0]
def newid(p): nid[0] += 1; return f"{p}{nid[0]}"

def prim_masks(net_filter):
    """yield (layer, window, mask, net) for tracks/vias"""
    for L in lines.values():
        if net_filter(L['net']):
            w, m = line_mask(L['a'], L['b'], L['c'], L['d'], L['w']); yield (L['ly']-1, w, m, L['net'])
    for V in vias.values():
        if net_filter(V['net']):
            w, m = line_mask(V['x'], V['y'], V['x'], V['y'], V['d']); yield (0, w, m, V['net']); yield (1, w, m, V['net'])

def build(net):
    hard = [~board.copy(), ~board.copy()]
    soft = [np.zeros((NX, NY), np.int16), np.zeros((NX, NY), np.int16)]
    for p in pads:
        if p[1] == net: continue
        w, h = padwh(p); win_, m = pad_mask(p[3], p[4], p[5], w, h, M)
        i0, i1, j0, j1 = win_
        for l in players(p[2], p[7]): hard[l][i0:i1, j0:j1] |= m
    for l, (i0, i1, j0, j1), m, n in prim_masks(lambda n: n != net):
        if n in PROTECT: hard[l][i0:i1, j0:j1] |= m
        else: soft[l][i0:i1, j0:j1] += m*(1+3*ripcnt.get(n,0)+(2 if n in hardnets else 0))
    # own pads free inside their copper
    own = [np.zeros((NX, NY), bool), np.zeros((NX, NY), bool)]
    for p in pads:
        if p[1] != net: continue
        w, h = padwh(p); win_, m = pad_mask(p[3], p[4], p[5], w, h, 0.01)
        i0, i1, j0, j1 = win_
        for l in players(p[2], p[7]): own[l][i0:i1, j0:j1] |= m
    for l in (0, 1): hard[l] &= ~own[l]
    vr = int(math.ceil((VD/2-TW/2)/G)); st = np.hypot(*np.meshgrid(np.arange(-vr, vr+1), np.arange(-vr, vr+1))) <= vr
    viaok = binary_erosion(~hard[0], st) & binary_erosion(~hard[1], st)
    return hard, soft, viaok, own

def astar(hard, soft, viaok, src, dst_mask, tgt_pts):
    """src: list of (i,j,l) cells; dst_mask: [mask0,mask1]"""
    tp = np.array(tgt_pts); ai, bi = tp[:, 0].min(), tp[:, 0].max(); aj, bj = tp[:, 1].min(), tp[:, 1].max()
    def h(i, j):
        return 1.2*math.hypot(max(ai-i, 0, i-bi), max(aj-j, 0, j-bj))
    dist = {}; prev = {}; pq = []
    for s in src:
        st = (s[0], s[1], s[2], -1); dist[st] = 0; heapq.heappush(pq, (h(s[0], s[1]), 0, st))
    dirs = [(1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)]
    n = 0
    while pq:
        f, cost, s = heapq.heappop(pq)
        if dist.get(s, 1e18) < cost: continue
        i, j, l, dr = s; n += 1
        if n > 3_000_000: return None
        if dst_mask[l][i, j]:
            path = [s]
            while path[-1] in prev: path.append(prev[path[-1]])
            return path[::-1]
        for k, (di, dj) in enumerate(dirs):
            ni, nj = i+di, j+dj
            if not (0 <= ni < NX and 0 <= nj < NY) or hard[l][ni, nj]: continue
            nc = cost+math.hypot(di, dj)+(0.4 if dr not in (-1, k) else 0)+(0.15 if l == 1 else 0)+SOFT*soft[l][ni, nj]
            ns = (ni, nj, l, k)
            if nc < dist.get(ns, 1e18): dist[ns] = nc; prev[ns] = s; heapq.heappush(pq, (nc+h(ni, nj), nc, ns))
        if viaok[i, j]:
            ns = (i, j, 1-l, -1); nc = cost+30
            if nc < dist.get(ns, 1e18): dist[ns] = nc; prev[ns] = s; heapq.heappush(pq, (nc+h(i, j), nc, ns))
    return None

def cell(x, y): return int(round((x-x0)/G)), int(round((y-y0)/G))

def net_cells(net, own):
    """copper cells of net per layer (centerline-ish): own pads + own tracks/vias"""
    m = [own[0].copy(), own[1].copy()]
    for l, (i0, i1, j0, j1), mm, n in prim_masks(lambda n: n == net):
        pass
    for L in lines.values():
        if L['net'] != net: continue
        (i0, i1, j0, j1), mm = line_mask(L['a'], L['b'], L['c'], L['d'], 0.1, G*0.6)
        m[L['ly']-1][i0:i1, j0:j1] |= mm
    for V in vias.values():
        if V['net'] != net: continue
        (i0, i1, j0, j1), mm = line_mask(V['x'], V['y'], V['x'], V['y'], 0.1, G*0.6)
        m[0][i0:i1, j0:j1] |= mm; m[1][i0:i1, j0:j1] |= mm
    return m

def components(net, own):
    """group net pads into connected islands via existing copper (layer-aware flood)"""
    from scipy.ndimage import label
    m = net_cells(net, own)
    L0, n0 = label(m[0], np.ones((3, 3))); L1, n1 = label(m[1], np.ones((3, 3)))
    # union-find over labels, joined by via cells / through-pads (cells on both layers)
    parent = {}
    def f(x):
        while parent.setdefault(x, x) != x: x = parent[x]
        return x
    both = m[0] & m[1]
    for i, j in zip(*np.nonzero(both)):
        if L0[i, j] and L1[i, j]: parent[f(('a', L0[i, j]))] = f(('b', L1[i, j]))
    groups = {}
    for p in pads:
        if p[1] != net: continue
        i, j = cell(p[3], p[4]); ls = players(p[2], p[7])
        key = None
        for l in ls:
            lab = (L0 if l == 0 else L1)[i, j]
            if lab: key = f(('a' if l == 0 else 'b', lab)); break
        groups.setdefault(key if key is not None else ('pad', p[0]), []).append(p)
    return list(groups.values()), m, (L0, L1, f)

added_l, added_v = [], []

def route_net(net):
    hard, soft, viaok, own = build(net)
    groups, m, (L0, L1, f) = components(net, own)
    if len(groups) <= 1: return True, set()
    crossed_all = set()
    # connect group 0 to the rest one at a time
    while len(groups) > 1:
        groups, m, (L0, L1, f) = components(net, own)
        if len(groups) <= 1: break
        # src = cells of largest group pads' islands
        def gmask(gr):
            mm = [np.zeros((NX, NY), bool), np.zeros((NX, NY), bool)]
            for p in gr:
                i, j = cell(p[3], p[4])
                for l in players(p[2], p[7]):
                    lab = (L0 if l == 0 else L1)[i, j]
                    if lab:
                        root = f(('a' if l == 0 else 'b', lab))
                        for ll, LL in ((0, L0), (1, L1)):
                            for k in np.unique(LL[LL > 0]):
                                if f(('a' if ll == 0 else 'b', k)) == root: mm[ll] |= LL == k
                    mm[l][i, j] = True
            return mm
        groups.sort(key=len, reverse=True)
        A_ = gmask(groups[0])
        best = None
        for gr in groups[1:]:
            B_ = gmask(gr)
            src = [(i, j, l) for l in (0, 1) for i, j in zip(*np.nonzero(B_[l] & ~hard[l]))]
            tgt = [(i, j) for l in (0, 1) for i, j in zip(*np.nonzero(A_[l]))]
            if len(tgt) > 400: tgt = tgt[::len(tgt)//400]
            path = astar(hard, soft, viaok, src, A_, tgt)
            if path is None: print('  FAIL', net, [p[0] for p in gr]); return False, crossed_all
            best = path; break
        path = best
        # crossed nets
        cells = {(s[0], s[1], s[2]) for s in path}
        crossed = set()
        for k, L in list(lines.items()):
            if L['net'] == net or L['net'] in PROTECT: continue
            (i0, i1, j0, j1), mm = line_mask(L['a'], L['b'], L['c'], L['d'], L['w'])
            if any(ll == L['ly']-1 and i0 <= i < i1 and j0 <= j < j1 and mm[i-i0, j-j0] for (i, j, ll) in cells):
                crossed.add(L['net']); drop_line(k)
        for k, V in list(vias.items()):
            if V['net'] == net or V['net'] in PROTECT: continue
            (i0, i1, j0, j1), mm = line_mask(V['x'], V['y'], V['x'], V['y'], V['d'])
            if any(i0 <= i < i1 and j0 <= j < j1 and mm[i-i0, j-j0] for (i, j, ll) in cells):
                crossed.add(V['net']); drop_via(k)
        crossed_all |= crossed
        commit(net, path)
        hard, soft, viaok, own = build(net)
    return True, crossed_all

def drop_line(k):
    if not lines[k]['new']: deleted_l.add(k)
    del lines[k]
def drop_via(k):
    if not vias[k]['new']: deleted_v.add(k)
    del vias[k]
def rip(n):
    for k in [k for k, L in lines.items() if L['net'] == n]:
        if not lines[k]['new']: deleted_l.add(k)
        del lines[k]
    for k in [k for k, V in vias.items() if V['net'] == n]:
        if not vias[k]['new']: deleted_v.add(k)
        del vias[k]

def commit(net, path):
    P = [(x0+s[0]*G, y0+s[1]*G, s[2]+1) for s in path]
    runs = [[P[0]]]
    for p in P[1:]:
        if p[2] != runs[-1][-1][2]:
            V = dict(id=newid('v'), net=net, x=p[0], y=p[1], d=VD, new=True); vias[V['id']] = V
            runs.append([p]); continue
        runs[-1].append(p)
    for r in runs:
        keep = [r[0]]
        for k in range(1, len(r)-1):
            a, b, c = keep[-1], r[k], r[k+1]
            if abs((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])) > 1e-6: keep.append(b)
        if len(r) > 1: keep.append(r[-1])
        for a, b in zip(keep, keep[1:]):
            L = dict(id=newid('l'), net=net, ly=a[2], a=a[0], b=a[1], c=b[0], d=b[1], w=TW, new=True); lines[L['id']] = L

def inpad(x, y, p, w, h):
    th = math.radians(p[5] or 0); dx, dy = x-p[3], y-p[4]
    u = dx*math.cos(th)+dy*math.sin(th); v = -dx*math.sin(th)+dy*math.cos(th)
    return abs(u) <= w/2+1 and abs(v) <= h/2+1

def cleanup(nets):
    """drop track/via islands that touch no pad (stubs left by partial rip-up)"""
    for net in nets:
        items = [('l', k) for k, L in lines.items() if L['net'] == net]+[('v', k) for k, V in vias.items() if V['net'] == net]
        if not items: continue
        def ends(it):
            t, k = it
            if t == 'l': L = lines[k]; return [(L['a'], L['b'], L['ly']), (L['c'], L['d'], L['ly'])]
            V = vias[k]; return [(V['x'], V['y'], 1), (V['x'], V['y'], 2)]
        def segs(it):
            t, k = it
            if t == 'l': L = lines[k]; return [(L['a'], L['b'], L['c'], L['d'], L['ly'], L['w']/2)]
            V = vias[k]; return [(V['x'], V['y'], V['x'], V['y'], 1, V['d']/2), (V['x'], V['y'], V['x'], V['y'], 2, V['d']/2)]
        def pd(px, py, s):
            ax, ay, bx, by = s[:4]; dx, dy = bx-ax, by-ay; L2 = dx*dx+dy*dy or 1e-9
            t = min(1, max(0, ((px-ax)*dx+(py-ay)*dy)/L2)); return math.hypot(px-ax-t*dx, py-ay-t*dy)
        par = {it: it for it in items}
        def f(x):
            while par[x] != x: x = par[x]
            return x
        for a in items:
            for b in items:
                if a >= b: continue
                if any(pd(e[0], e[1], s) <= s[5]+0.5 and e[2] == s[4] for e in ends(a) for s in segs(b)) or \
                   any(pd(e[0], e[1], s) <= s[5]+0.5 and e[2] == s[4] for e in ends(b) for s in segs(a)):
                    par[f(a)] = f(b)
        good = set()
        for p in pads:
            if p[1] != net: continue
            w, h = padwh(p); ls = [l+1 for l in players(p[2], p[7])]
            for it in items:
                if any(e[2] in ls and inpad(e[0], e[1], p, w, h) for e in ends(it)):
                    good.add(f(it))
        for it in items:
            if f(it) not in good:
                (drop_line if it[0] == 'l' else drop_via)(it[1]); print('  drop stub', net, it)

ripcnt = {}; fails = {}
hardnets = set()
queue = list(sys.argv[1:]); rips = 0; done_order = []
while queue:
    net = queue.pop(0)
    cleanup([net])
    ok, crossed = route_net(net)
    print('routed', net, ok, 'ripped', sorted(crossed), flush=True)
    if not ok:
        fails[net] = fails.get(net, 0)+1
        if fails[net] > 4: print('ABORT'); sys.exit(1)
        queue.append(net); continue
    hardnets.add(net); done_order.append(net)
    for n in crossed:
        ripcnt[n] = ripcnt.get(n, 0)+1
        if n in hardnets: hardnets.discard(n)
        if n not in queue: queue.append(n)
    rips += len(crossed)
    if rips > MAXRIP: print('too many rips'); sys.exit(1)
cleanup(set(done_order))
out = dict(del_lines=sorted(deleted_l), del_vias=sorted(deleted_v),
           lines=[[L['net'], L['ly'], L['a'], L['b'], L['c'], L['d'], L['w']] for L in lines.values() if L['new']],
           vias=[[V['net'], V['x'], V['y']] for V in vias.values() if V['new']])
json.dump(out, open('rr_out.json', 'w'))
print('OK', len(out['del_lines']), len(out['del_vias']), len(out['lines']), len(out['vias']))
