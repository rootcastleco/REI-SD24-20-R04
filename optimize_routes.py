"""Deterministic, clearance-constrained post-routing optimization. R04 circuit unchanged."""
import json,math,collections,itertools,copy,sys
from pathlib import Path
from shapely.geometry import Point,box,LineString
from shapely.ops import unary_union
from shapely.strtree import STRtree
ROOT=Path(__file__).resolve().parent
b=json.loads((ROOT/(sys.argv[1] if len(sys.argv)>1 else 'routing_baseline.json')).read_text()); s=copy.deepcopy(b)
BW,BH=b['board_mm']; pads=b['pads']; holes=b['mounting_holes']; T=s['tracks']; V=s['vias']; nets=sorted({t['net'] for t in T})
ISO={'ISO_5V','DIR_IN','DIR_K','ENA_IN','ENA_K','STEP_IN','STEP_K'}; CLEAR=.35; EPS=1e-7
roundpt=lambda p:tuple(round(x,6) for x in p)
def pg(p):
 x,y,w,h=p['x'],p['y'],p['w'],p['h'];return Point(x,y).buffer(w/2,quad_segs=32) if p['kind']=='th' else box(x-w/2,y-h/2,x+w/2,y+h/2)
def tg(t):return LineString([t['a'],t['b']]).buffer(t['width']/2,quad_segs=32)
def vg(v):return Point(*v['at']).buffer(v['size']/2,quad_segs=32)
def seg(n,l,w,a,b):return dict(net=n,layer=l,width=w,a=list(a),b=list(b))
def length(t):return sum(math.dist(x['a'],x['b']) for x in t)
padgeom=[(p['net'] if p['net']!='NC' else f'NC:{p["ref"]}:{p["pin"]}',p['layers'],pg(p)) for p in pads]
keepout=[('KEEP_OUT',[0,1],Point(*h).buffer(2.5,quad_segs=32)) for h in holes]

def obstacle(n):
 arr=padgeom+keepout+[(t['net'],[t['layer']],tg(t)) for t in T if t['net']!=n]+[(v['net'],[0,1],vg(v)) for v in V if v['net']!=n]
 out=[]
 for l in [0,1]:
  obs=[g for nn,ls,g in arr if nn!=n and l in ls];out.append((obs,STRtree(obs)))
 return out

def feasible(n,l,w,points,obs):
 if len(points)<2:return False
 for a,z in zip(points,points[1:]):
  if math.dist(a,z)<EPS:continue
  g=LineString([a,z]).buffer(w/2,quad_segs=32);x,y,xx,yy=g.bounds
  if min(x,y,BW-xx,BH-yy)<.5-EPS:return False
  # Preserve original electrical-domain trace corridor. The actual pad-contact tails may extend past it;
  # existing geometry never needs to be changed to satisfy this restriction.
  if n in ISO and xx>23.45:return False
  if n not in ISO and x<24.55:return False
  gs,tree=obs[l]
  if any(g.distance(gs[int(i)])<CLEAR-EPS for i in tree.query(g,predicate='dwithin',distance=CLEAR)):
   return False
 return True

def candidates(a,b):
 dx,dy=b[0]-a[0],b[1]-a[1];x,y=abs(dx),abs(dy);sx=1 if dx>=0 else -1;sy=1 if dy>=0 else -1
 if min(x,y)<EPS or abs(x-y)<EPS:return [[a,b]]
 m=min(x,y)
 c=(a[0]+sx*m,a[1]+sy*m);d=(b[0]-sx*m,b[1]-sy*m)
 return [[a,roundpt(c),b],[a,roundpt(d),b]]

def graph_chains(tr):
 # Node all same-width centerline intersections; exact union removes coincident trace copper.
 if not tr:return []
 lines=unary_union([LineString([t['a'],t['b']]) for t in tr]); lines=list(lines.geoms) if hasattr(lines,'geoms') else [lines]
 edges=set();adj=collections.defaultdict(set)
 for line in lines:
  if line.geom_type!='LineString':continue
  coords=list(map(roundpt,line.coords))
  for a,z in zip(coords,coords[1:]):
   if a==z:continue
   e=tuple(sorted((a,z)));edges.add(e);adj[a].add(z);adj[z].add(a)
 n,l,w=tr[0]['net'],tr[0]['layer'],tr[0]['width'];ext=[g for nn,ls,g in padgeom if nn==n and l in ls]+[vg(v) for v in V if v['net']==n]+[tg(t) for t in T if t['net']==n and t['layer']==l and t['width']!=w]
 # Protect all vertices near contacts, including same-net mixed-width traces and vias.
 tree=STRtree(ext) if ext else None
 def protected(p):return len(adj[p])!=2 or (tree is not None and len(tree.query(Point(*p),predicate='dwithin',distance=w/2+EPS))>0)
 anchors={p for p in adj if protected(p)};visited=set();out=[]
 def follow(a,z):
  chain=[a,z];visited.add(tuple(sorted((a,z))))
  while chain[-1] not in anchors:
   q=chain[-1];nxt=next((p for p in adj[q] if p!=chain[-2] and tuple(sorted((q,p))) not in visited),None)
   if nxt is None:break
   visited.add(tuple(sorted((q,nxt))));chain.append(nxt)
  return chain
 for a in sorted(anchors):
  for z in sorted(adj[a]):
   if tuple(sorted((a,z))) not in visited:out.append(follow(a,z))
 for a,z in sorted(edges-visited):
  if tuple(sorted((a,z))) not in visited:out.append(follow(a,z))
 return out

def shorten(n,l,w,ch,obs):
 if ch[0]==ch[-1]:return ch  # preserve loops
 # Greedy farthest valid replacement; preserve endpoints and all protected nodes at chain boundaries.
 out=[ch[0]];i=0
 while i<len(ch)-1:
  chosen=None
  for j in range(len(ch)-1,i+1,-1):
   old=sum(math.dist(a,b) for a,b in zip(ch[i:j],ch[i+1:j+1]))
   for p in candidates(ch[i],ch[j]):
    new=sum(math.dist(a,b) for a,b in zip(p,p[1:]));
    if new>old+EPS or (old-new<EPS and len(p)>=j-i+1):continue
    if feasible(n,l,w,p,obs):chosen=(j,p);break
   if chosen:break
  if chosen:i,p=chosen;out+=p[1:]
  else:i+=1;out.append(ch[i])
 # merge collinear adjacent pieces (same geometry)
 clean=[]
 for p in out:
  if clean and p==clean[-1]:continue
  while len(clean)>1:
   a,z=clean[-2:];cross=(z[0]-a[0])*(p[1]-z[1])-(z[1]-a[1])*(p[0]-z[0]);dot=(z[0]-a[0])*(p[0]-z[0])+(z[1]-a[1])*(p[1]-z[1])
   if abs(cross)<1e-7 and dot>=0:clean.pop()
   else:break
  clean.append(p)
 return clean

def connected(n,tr,vs):
 objs=[(p['layers'],pg(p)) for p in pads if p['net']==n]+[([t['layer']],tg(t)) for t in tr]+[([0,1],vg(v)) for v in vs]
 if not objs:return False
 parents=list(range(len(objs)))
 def root(a):
  while parents[a]!=a:parents[a]=parents[parents[a]];a=parents[a]
  return a
 for l in [0,1]:
  ids=[i for i,(ls,g) in enumerate(objs) if l in ls];gs=[objs[i][1] for i in ids];tree=STRtree(gs)
  for i,g in enumerate(gs):
   for j in tree.query(g,predicate='dwithin',distance=1e-7):
    if j>i:parents[root(ids[i])]=root(ids[int(j)])
 return len({root(i) for i in range(len(objs))})==1

def main():
 stats=[]
 # Net-by-net changes are transactional: any connectivity regression is rejected, not patched by assumption.
 for n in nets:
  old=[t for t in T if t['net']==n];vs=[v for v in V if v['net']==n];obs=obstacle(n);new=[]
  for (l,w),grp in itertools.groupby(sorted(old,key=lambda t:(t['layer'],t['width'])),key=lambda t:(t['layer'],t['width'])):
   for ch in graph_chains(list(grp)):
    p=shorten(n,l,w,ch,obs);new.extend(seg(n,l,w,a,z) for a,z in zip(p,p[1:]) if a!=z)
  if length(new)<=length(old)+1e-5 and connected(n,new,vs):T[:]=[t for t in T if t['net']!=n]+new
  else:new=old
  # Eliminate redundant vias (including ones whose removal does not disconnect any copper).
  for v in list(vs):
   trial=[x for x in vs if x is not v]
   if connected(n,new,trial):vs=trial;V.remove(v)
  # Move eligible unbranched via-to-via route on one layer to the other layer; test exact geometry & connectivity.
  changed=True
  while changed:
   changed=False;vp={roundpt(v['at']):v for v in vs}
   for (l,w),grp in itertools.groupby(sorted(new,key=lambda t:(t['layer'],t['width'])),key=lambda t:(t['layer'],t['width'])):
    g=list(grp)
    for ch in graph_chains(g):
     a,z=ch[0],ch[-1]
     if a==z or a not in vp or z not in vp:continue
     oldedges={tuple(sorted((i,j))) for i,j in zip(ch,ch[1:])}
     remove=[t for t in g if tuple(sorted((roundpt(t['a']),roundpt(t['b'])))) in oldedges]
     if not remove or abs(length(remove)-sum(math.dist(i,j) for i,j in zip(ch,ch[1:])))>1e-5:continue
     rest=[t for t in new if t not in remove];nv=[v for v in vs if v not in (vp[a],vp[z])]
     for p in candidates(a,z)+[ch]:
      alt=[seg(n,1-l,w,i,j) for i,j in zip(p,p[1:]) if i!=j]
      if length(alt)>length(remove)+1e-7 or not feasible(n,1-l,w,p,obs):continue
      if connected(n,rest+alt,nv):
       new=rest+alt;vs=nv;T[:]=[t for t in T if t['net']!=n]+new;V[:]=[v for v in V if v['net']!=n]+vs;changed=True;break
     if changed:break
    if changed:break
  stats.append(dict(net=n,segments_before=len(old),segments_after=len(new),length_before_mm=round(length(old),6),length_after_mm=round(length(new),6),vias_after=len(vs)))
  print(n,len(old),'->',len(new),round(length(old)-length(new),3),'mm saved',flush=True)
 # Widen power traces opportunistically without shrinking clearance, preserving actual layer geometry.
 # Apply only to 1mm power-net segments, not pad necks or short segments. No thermal rating inferred.
 POWER={'VIN_24','VIN_FUSED','VM','A+','A-','B+','B-','NFA','NFB'}; widened=[]
 for n in sorted(POWER):
  obs=obstacle(n)
  for t in T:
   if t['net']!=n or t['width']!=1.0 or math.dist(t['a'],t['b'])<1.2:continue
   for w in [1.5,1.25]:
    if feasible(n,t['layer'],w,[t['a'],t['b']],obs):t['width']=w;widened.append((n,w,math.dist(t['a'],t['b'])));break
 s['optimization']={'method':'exact geometry constrained path noding, 45-degree shortcut, redundant via removal, power width improvement','clearance_mm':CLEAR,'segments_before':len(b['tracks']),'segments_after':len(T),'vias_before':len(b['vias']),'vias_after':len(V),'length_before_mm':round(length(b['tracks']),6),'length_after_mm':round(length(T),6),'widened_segments':len(widened),'widened_length_mm':round(sum(z[2] for z in widened),6),'widened_by_net':dict(collections.Counter(n for n,w,d in widened)),'per_net':stats}
 assert s['pads']==b['pads'] and s['parts']==b['parts'] and s['route_edges']==b['route_edges'] and len(T)<=len(b['tracks']) and length(T)<=length(b['tracks'])+1e-5
 (ROOT/'routing.json').write_text(json.dumps(s,indent=2));(ROOT/'optimization.json').write_text(json.dumps(s['optimization'],indent=2));print(json.dumps({k:v for k,v in s['optimization'].items() if k!='per_net'},indent=2))

if __name__ == "__main__": main()
