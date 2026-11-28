"""Rip-up/re-route to a shared Steiner-like grid tree. Accept only exact geometry-checked improvements."""
import collections,ctypes,copy,json,math
from pathlib import Path
import numpy as np,cv2
from shapely.geometry import Point,box,LineString
from shapely.strtree import STRtree
import optimize_routes as o
R=Path(__file__).resolve().parent;s=json.loads((R/'routing_pass1.json').read_text());T=s['tracks'];V=s['vias'];o.T=T;o.V=V
P=s['pads'];H=851;W=1201;S=W*H;G=.1;L=2;cv2.setNumThreads(2)
lib=ctypes.CDLL(str(R/'tree_astar.so'));u8=np.ctypeslib.ndpointer(dtype=np.uint8,flags='C_CONTIGUOUS');f32=np.ctypeslib.ndpointer(dtype=np.float32,flags='C_CONTIGUOUS');i32=np.ctypeslib.ndpointer(dtype=np.int32,flags='C_CONTIGUOUS');lib.route_tree.argtypes=[ctypes.c_int]*3+[u8,u8,u8,f32,i32,ctypes.c_int,i32,ctypes.c_int,ctypes.c_float];lib.route_tree.restype=ctypes.c_int
power={'NFA','NFB','VIN_24','VIN_FUSED','VM','A+','A-','B+','B-'}
def raster(m,g):cv2.fillPoly(m,[np.round(np.array(g.exterior.coords)/G).astype(np.int32)],1)
def node(p,l):return l*S+round(p['y']/G)*W+round(p['x']/G)
def xy(i):return (round((i%W)*G,6),round(((i%S)//W)*G,6))
def heavy(p):return p['ref'] in ('X2','C4','D1','D2','F1','C1','C3','TP2') or p['ref'].startswith(('RSA','RSB')) or (p['ref']=='U1' and p['pin'] in (13,17))
def build(n,ps,via_cost):
 obs=o.obstacle(n); raw=np.zeros((2,H,W),np.uint8)
 for l,(gs,tree) in enumerate(obs):
  for g in gs:raster(raw[l],g)
 ds=np.array([cv2.distanceTransform(1-m,cv2.DIST_L2,cv2.DIST_MASK_PRECISE) for m in raw])*G
 masks={};via_masks={};tree=np.zeros((2,H,W),np.uint8);tr=[];vs=[]
 def masksfor(w):
  if w in masks:return masks[w],via_masks[w]
  size=.9 if w>=.8 else .7; blocked=np.ascontiguousarray(ds<(.35+w/2+.09),dtype=np.uint8);via=np.ascontiguousarray(np.min(ds,axis=0)>=(.35+size/2+.09),dtype=np.uint8)
  for p in P:cv2.circle(via,(round(p['x']/G),round(p['y']/G)),math.ceil((max(p['w'],p['h'])/2+size/2+.25)/G),0,-1)
  if n in o.ISO:blocked[:,:,230:]=1;via[:,230:]=0
  else:blocked[:,:,:250]=1;via[:,:250]=0
  e=math.ceil((.5+max(w,size)/2)/G);blocked[:,:e,:]=blocked[:,-e:,:]=blocked[:,:,:e]=blocked[:,:,-e:]=1;via[:e,:]=via[-e:,:]=via[:,:e]=via[:,-e:]=0
  masks[w]=blocked;via_masks[w]=via;return blocked,via
 def append(l,a,b,w):
  if a!=b:tr.append(o.seg(n,l,w,a,b))
 def mark(p):
  for l in p['layers']:tree.flat[node(p,l)]=1
 if n=='GND':root=next(p for p in ps if p['ref']=='X2');
 else:root=max(ps,key=lambda p:(len(p['layers']),p['w']*p['h']))
 mark(root);todo=[p for p in ps if p is not root];out=np.empty(40000,np.int32)
 while todo:
  # Connect all designated ground power pads using wide copper before attaching logic branches.
  eligible=[p for p in todo if heavy(p)] if n=='GND' and any(heavy(p) for p in todo) else todo
  h=np.ascontiguousarray(cv2.distanceTransform(1-np.max(tree,axis=0),cv2.DIST_L2,cv2.DIST_MASK_PRECISE),dtype=np.float32)
  p=min(eligible,key=lambda p:h[round(p['y']/G),round(p['x']/G)])
  w=1.0 if n in power else (.85 if heavy(p) else .4) if n=='GND' else .35 if n in ('VREG','VLOG_5V','ISO_5V') else .3
  blocked,basevia=masksfor(w);via=basevia.copy();size=.9 if w>=.8 else .7
  for v in vs:cv2.circle(via,(round(v['at'][0]/G),round(v['at'][1]/G)),math.ceil((size/2+v['size']/2+.1)/G),0,-1)
  starts=np.array([node(p,l) for l in p['layers']],np.int32);z=lib.route_tree(W,H,L,blocked,via,tree,h,starts,len(starts),out,len(out),via_cost)
  if z<=0:return None
  path=out[:z].tolist();a=path[0];append(a//S,(p['x'],p['y']),xy(a),w);k=0
  while k<len(path)-1:
   a,b=path[k],path[k+1]
   if a//S!=b//S:
    pos=xy(a)
    if not any(v['at']==list(pos) for v in vs):vs.append(dict(net=n,at=list(pos),size=size,drill=.4 if size>=.9 else .3))
    k+=1;continue
   d=b-a;j=k+1
   while j+1<len(path) and path[j+1]//S==a//S and path[j+1]-path[j]==d:j+=1
   append(a//S,xy(a),xy(path[j]),w);k=j
  tree.flat[path]=1;mark(p);todo.remove(p)
 # One exact independent net connectivity / all-new geometry gate; no raster-only acceptance.
 for t in tr:
  g=o.tg(t);gs,st=obs[t['layer']]
  if any(g.distance(gs[int(i)])<o.CLEAR-1e-7 for i in st.query(g,predicate='dwithin',distance=o.CLEAR)):return None
 for v in vs:
  g=o.vg(v)
  for gs,st in obs:
   if any(g.distance(gs[int(i)])<o.CLEAR-1e-7 for i in st.query(g,predicate='dwithin',distance=o.CLEAR)):return None
 if not o.connected(n,tr,vs):return None
 # Plated drill clearance against every existing hole; candidate same-net vias included.
 other=[(p['x'],p['y'],p['drill']) for p in P if p['kind']=='th']+[(x,y,3.2) for x,y in s['mounting_holes']]+[(v['at'][0],v['at'][1],v['drill']) for v in V if v['net']!=n]
 for v in vs:
  x,y=v['at'];d=v['drill'];
  if any(math.hypot(x-a,y-b)-(d+e)/2<.25-1e-7 for a,b,e in other):return None
  other.append((x,y,d))
 return tr,vs

groups=collections.defaultdict(list)
for p in P:
 if p['net']!='NC':groups[p['net']].append(p)
# High-impact nets first; try all non-power networks. Keep power shapes from widening pass except GND.
order=sorted(set(groups)-power,key=lambda n:(-sum(v['net']==n for v in V),-len(groups[n]),n));results=[]
for n in order:
 old=[t for t in T if t['net']==n];ov=[v for v in V if v['net']==n];ol=o.length(old)
 opts=[]
 for cost in (18.,32.,50.):
  cand=build(n,groups[n],cost)
  if cand is None:continue
  nt,nv=cand;nl=o.length(nt);dv=len(ov)-len(nv);delta=ol-nl
  if dv>=0 and nl<=ol+max(.4,ol*.07) and delta+6*dv>.05:opts.append((delta+6*dv,cost,nt,nv,nl))
 if not opts:print(n,'NO BETTER feasible objective',flush=True);continue
 score,cost,nt,nv,nl=max(opts,key=lambda t:t[0]);delta=ol-nl;dv=len(ov)-len(nv)
 # Via count cannot increase; allow a bounded detour when the weighted cost improves.
 if True:
  T[:]=[t for t in T if t['net']!=n]+nt;V[:]=[v for v in V if v['net']!=n]+nv;results.append({'net':n,'via_penalty_grid':cost,'length_before_mm':round(ol,6),'length_after_mm':round(nl,6),'vias_before':len(ov),'vias_after':len(nv),'segments_before':len(old),'segments_after':len(nt)})
  print(n,'ACCEPTED',round(delta,2),'mm saved',dv,'vias saved',flush=True)
 else:print(n,'NO BETTER',round(delta,2),dv,flush=True)
s['tree_reroute']=results;(R/'routing.json').write_text(json.dumps(s,indent=2));print('RESULT',len(T),len(V),o.length(T),'accepted',len(results),flush=True)
