import csv,json,math,uuid,hashlib,shutil,collections,itertools
from pathlib import Path
from shapely.geometry import Point,box,LineString
from shapely.strtree import STRtree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Circle
from matplotlib.collections import LineCollection
R=Path(__file__).resolve().parent; s=json.load(open(R/'routing.json'));P=s['pads'];F=s['parts'];T=s['tracks'];V=s['vias'];BW,BH=s['board_mm'];holes=s['mounting_holes'];src=R if (R/'pin_netlist.csv').exists() else R.parent/'REI_NGT0916_Rev2'/'01_source_from_user_schematic';nets=sorted({p['net'] for p in P if p['net']!='NC'});ni={n:i+1 for i,n in enumerate(nets)}
# Independent continuous geometry audit (not the router raster). Exact exported dimensions; circular approximation 64 segments/quadrant.
sh=[]
def push(n,l,g,label,kind):sh.append(dict(net=n,layers=l,g=g,label=label,kind=kind))
for p in P:
 x,y,w,h=p['x'],p['y'],p['w'],p['h'];g=Point(x,y).buffer(w/2,quad_segs=64) if p['kind']=='th' else box(x-w/2,y-h/2,x+w/2,y+h/2);label=f'{p["ref"]}:{p["pin"]}';push(p['net'] if p['net']!='NC' else 'NC_'+label,p['layers'],g,label,'pad')
for i,t in enumerate(T):push(t['net'],[t['layer']],LineString([t['a'],t['b']]).buffer(t['width']/2,quad_segs=64),f'T{i}','track')
for i,v in enumerate(V):push(v['net'],[0,1],Point(*v['at']).buffer(v['size']/2,quad_segs=64),f'V{i}','via')
for i,(x,y) in enumerate(holes):push('KEEP_OUT_'+str(i),[0,1],Point(x,y).buffer(2.5,quad_segs=64),f'MH{i}','keepout')
parent=list(range(len(sh)))
def root(a):
 while parent[a]!=a:parent[a]=parent[parent[a]];a=parent[a]
 return a
def union(a,b):parent[root(a)]=root(b)
viol=[];minsep=100;edge_viol=[]
for l in range(2):
 ids=[i for i,z in enumerate(sh) if l in z['layers']];gs=[sh[i]['g'] for i in ids];tree=STRtree(gs)
 for u,g in enumerate(gs):
  i=ids[u];z=sh[i]
  if z['kind']!='keepout':
   a,b,c,d=g.bounds;edge=min(a,b,BW-c,BH-d)
   if edge<.5-1e-6:edge_viol.append((l,z['label'],edge))
  for v in tree.query(g,predicate='dwithin',distance=.5):
   v=int(v)
   if v<=u:continue
   j=ids[v];q=sh[j];distance=g.distance(gs[v]);
   if z['net']==q['net']:
    if distance<1e-7:union(i,j)
   else:
    minsep=min(minsep,distance)
    if distance<.25-1e-6:viol.append(dict(layer=l,a=z['label'],b=q['label'],net_a=z['net'],net_b=q['net'],distance_mm=round(distance,6)))
# every intended net's pads must be in one connected component, also no floating copper
unconnected=[];floating=[]
for n in nets:
 inds=[i for i,z in enumerate(sh) if z['net']==n];pads=[i for i in inds if sh[i]['kind']=='pad'];groups={root(i) for i in pads}
 if len(groups)!=1:unconnected.append(dict(net=n,components=[[sh[i]['label'] for i in pads if root(i)==g] for g in sorted(groups)]))
 floating += [sh[i]['label'] for i in inds if root(i) not in groups]
# drill-to-drill clearance, not including intended NPTH copper keepout
D=[(p['x'],p['y'],p['drill'],f'{p["ref"]}:{p["pin"]}') for p in P if p['kind']=='th']+[(v['at'][0],v['at'][1],v['drill'],f'V{i}') for i,v in enumerate(V)]+[(x,y,3.2,f'MH{i}') for i,(x,y) in enumerate(holes)];drill_viol=[];drill_min=100
for a,b in itertools.combinations(D,2):
 gap=math.hypot(a[0]-b[0],a[1]-b[1])-(a[2]+b[2])/2;drill_min=min(drill_min,gap)
 if gap<.25-1e-7:drill_viol.append((a[3],b[3],round(gap,6)))
# no body overlaps using candidate body rectangles, not certified courtyards
body_viol=[]
for a,b in itertools.combinations(F,2):
 def body(p):return box(p['x']-p['body'][0]/2,p['y']-p['body'][1]/2,p['x']+p['body'][0]/2,p['y']+p['body'][1]/2)
 ar=body(F[a]).intersection(body(F[b])).area
 if ar>1e-7:body_viol.append((a,b,ar))
expected={(r['ref'],int(r['physical_pin'])):r['net'] for r in csv.DictReader(open(src/'pin_netlist.csv',encoding='utf-8-sig'))};actual={(p['ref'],p['pin']):p['net'] for p in P};assert actual==expected
# Report isolation distances separately, without certification; input domain identified from optocoupler input-side schematic.
iso={'ISO_5V','DIR_IN','DIR_K','ENA_IN','ENA_K','STEP_IN','STEP_K'};isomin=100;isopair=None
for l in range(2):
 i1=[z for z in sh if z['net'] in iso and l in z['layers']];i2=[z for z in sh if z['net'] not in iso and not z['net'].startswith('KEEP_OUT') and l in z['layers']];tree=STRtree([z['g'] for z in i2])
 for z in i1:
  idx=int(tree.nearest(z['g']));d=z['g'].distance(i2[idx]['g']);
  if d<isomin:isomin=d;isopair=(z['label'],i2[idx]['label'],l)
lengths={n:round(sum(math.dist(t['a'],t['b']) for t in T if t['net']==n),3) for n in nets}
report=dict(status='DRAFT_NOT_FOR_FABRICATION',source_netlist_sha256=hashlib.sha256((src/'pin_netlist.csv').read_bytes()).hexdigest(),parts=len(F),physical_pads=len(P),net_count=len(nets),nc_pads=sum(p['net']=='NC' for p in P),required_connections=sum(max(0,sum(p['net']==n for p in P)-1) for n in nets),routed_connections=len(s['route_edges']),segments=len(T),vias=len(V),trace_length_mm=round(sum(lengths.values()),3),length_by_net_mm=lengths,netlist_exact_match=True,unconnected=unconnected,floating_copper=floating,copper_clearance_target_mm=.25,copper_clearance_violations=viol,minimum_copper_spacing_mm=round(minsep,6),edge_violations=edge_viol,drill_spacing_violations=drill_viol,min_drill_gap_mm=round(drill_min,6),body_overlap_candidates=body_viol,input_to_other_domain_min_clearance_mm=round(isomin,6),input_min_clearance_pair=isopair,native_kicad_drc='NOT VERIFIED',footprint_fit='NOT VERIFIED',electrical_thermal_tests='NOT VERIFIED')
(R/'audit.json').write_text(json.dumps(report,indent=2)); print(json.dumps({k:v for k,v in report.items() if k not in ('length_by_net_mm',)},indent=2))
# KiCad PCB syntax: v20240108 embedded footprints and explicitly numbered nets.
# Draft footprints intentionally not official library substitutions. All references/net names retained.
def f(x):return f'{float(x):.6f}'.rstrip('0').rstrip('.') or '0'
def xy(x,y):return f'{f(x)} {f(y)}'
def q(x):return json.dumps(str(x),ensure_ascii=False)
def u(name):return str(uuid.uuid5(uuid.NAMESPACE_URL,'rei-sd24-20-r04:'+name))
def prop(name,value,x,y,layer,hide=False):return f'    (property {q(name)} {q(value)} (at {xy(x,y)} 0) (layer {q(layer)})'+(' (hide yes)' if hide else '')+' (effects (font (size 0.9 0.9) (thickness 0.14))))'
byref=collections.defaultdict(list)
for p in P:byref[p['ref']].append(p)
# create local custom footprint library, one footprint per reference due rotated/oriented candidate pad layout.
pretty=R/'REI_SD24_R04.pretty';pretty.mkdir(exist_ok=True)
board=['(kicad_pcb (version 20240108) (generator "rei_autorouter")','  (general (thickness 1.6))','  (paper "A4")','  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (32 "B.Adhes" user "B.Adhesive") (33 "F.Adhes" user "F.Adhesive") (34 "B.Paste" user) (35 "F.Paste" user) (36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen") (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (46 "B.CrtYd" user "B.Courtyard") (47 "F.CrtYd" user "F.Courtyard") (48 "B.Fab" user) (49 "F.Fab" user))','  (setup (pad_to_mask_clearance 0))','  (net 0 "")']
for n in nets:board.append(f'  (net {ni[n]} {q(n)})')
for ref,p in F.items():
 name=ref+'_'+p['name'];ps=sorted(byref[ref],key=lambda z:z['pin']);w,h=p['body'];lines=[]
 # silk only on top/bottom body edges when they do not overlap any pad; fab body always drawn.
 for layer in ['F.Fab','F.CrtYd']:
  margin=.25 if layer=='F.CrtYd' else 0;bounds=(-w/2-margin,-h/2-margin,w/2+margin,h/2+margin)
  # courtyard includes pads, not only body
  if layer=='F.CrtYd':
   bounds=(min(bounds[0],min(a['x']-p['x']-a['w']/2-.25 for a in ps)),min(bounds[1],min(a['y']-p['y']-a['h']/2-.25 for a in ps)),max(bounds[2],max(a['x']-p['x']+a['w']/2+.25 for a in ps)),max(bounds[3],max(a['y']-p['y']+a['h']/2+.25 for a in ps)))
  x1,y1,x2,y2=bounds;lines.append(f'    (fp_rect (start {xy(x1,y1)}) (end {xy(x2,y2)}) (stroke (width {"0.05" if layer=="F.CrtYd" else "0.1"}) (type default)) (fill none) (layer {q(layer)}))')
 pads=[];libpads=[]
 for a in ps:
  n=a['net'];pin=a['pin'];shape='circle' if a['kind']=='th' else 'rect';kind='thru_hole' if a['kind']=='th' else 'smd';ls='"*.Cu" "*.Mask"' if kind=='thru_hole' else '"F.Cu" "F.Paste" "F.Mask"';dr=f' (drill {f(a["drill"])})' if kind=='thru_hole' else '';base=f'    (pad {q(pin)} {kind} {shape} (at {xy(a["x"]-p["x"],a["y"]-p["y"])}) (size {xy(a["w"],a["h"])}){dr} (layers {ls})';libpads.append(base+')');pads.append(base+(f' (net {ni[n]} {q(n)})' if n in ni else '')+')')
 common=[prop('Reference',ref,0,-h/2-1,'F.SilkS'),prop('Value',p['value'],0,h/2+1,'F.Fab',True)]+lines
 board += [f'  (footprint {q("REI_SD24_R04:"+name)} (layer "F.Cu") (at {xy(p["x"]+20,p["y"]+20)}) (uuid {u(ref)})',f'    (attr {"through_hole" if any(a["kind"]=="th" for a in ps) else "smd"})']+common+pads+['  )']
 (pretty/(name+'.kicad_mod')).write_text('\n'.join([f'(footprint {q(name)} (version 20240108) (generator "rei_autorouter") (layer "F.Cu")',f'    (attr {"through_hole" if any(a["kind"]=="th" for a in ps) else "smd"})']+common+libpads+[')'])+'\n')
for i,(x,y) in enumerate(holes):
 board += [f'  (footprint "MountingHole_3.2mm" (layer "F.Cu") (at {xy(x+20,y+20)}) (uuid {u("MH"+str(i))}) (attr exclude_from_pos_files exclude_from_bom) ',prop('Reference',f'H{i+1}',0,-2.5,'F.Fab',True),prop('Value','MountingHole_3.2mm',0,2.5,'F.Fab',True),'    (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask"))','  )']
board.append(f'  (gr_rect (start 20 20) (end {xy(BW+20,BH+20)}) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))')
board.append('  (gr_text "ROOTCASTLE  /  REI SD24-20  /  R04 DRAFT" (at 80 24) (layer "F.SilkS") (effects (font (size 1.2 1.2) (thickness 0.18))))')
for t in T:
 a,b=t['a'],t['b'];board.append(f'  (segment (start {xy(a[0]+20,a[1]+20)}) (end {xy(b[0]+20,b[1]+20)}) (width {f(t["width"])}) (layer {q("F.Cu" if t["layer"]==0 else "B.Cu")}) (net {ni[t["net"]]}))')
for v in V:
 a=v['at'];board.append(f'  (via (at {xy(a[0]+20,a[1]+20)}) (size {f(v["size"])}) (drill {f(v["drill"])}) (layers "F.Cu" "B.Cu") (net {ni[v["net"]]}))')
board.append(')');(R/'REI_SD24_20_R04_ROUTED_DRAFT.kicad_pcb').write_text('\n'.join(board)+'\n');(R/'fp-lib-table').write_text('(fp_lib_table\n  (version 7)\n  (lib (name "REI_SD24_R04") (type "KiCad") (uri "${KIPRJMOD}/REI_SD24_R04.pretty") (options "") (descr "Provisional reconstructed footprints"))\n)\n')
# lightweight independent parser, check all exported nets, segment/via counts, pad mapping from PCB text.
import re
b=(R/'REI_SD24_20_R04_ROUTED_DRAFT.kicad_pcb').read_text();tokens=re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+',b);stack=[];top=None
for t in tokens:
 if t=='(':stack.append([])
 elif t==')':
  v=stack.pop()
  if stack:stack[-1].append(v)
  else:top=v
 else:stack[-1].append(t)
assert not stack and top[0]=='kicad_pcb'
child=lambda a,k:next((x for x in a if isinstance(x,list) and x[0]==k),None)
ex={}
for a in top:
 if not isinstance(a,list) or a[0]!='footprint':continue
 r=next((json.loads(x[2]) for x in a if isinstance(x,list) and x[0]=='property' and x[1]=='"Reference"'),None)
 if r not in F:continue
 for p in a:
  if isinstance(p,list) and p[0]=='pad':
   n=child(p,'net');ex[(r,int(json.loads(p[1])))]=json.loads(n[2]) if n else 'NC'
assert ex==expected;assert sum(isinstance(a,list) and a[0]=='segment' for a in top)==len(T);assert sum(isinstance(a,list) and a[0]=='via' for a in top)==len(V)
report['export_structure_parse']='PASS';report['export_pad_net_compare']='PASS';(R/'audit.json').write_text(json.dumps(report,indent=2))
# Draw all actual copper segments, pads, vias and draft component bodies at physical scale.
plt.rcParams['font.family']='DejaVu Sans'; colors=['#ff6558','#35c4b2']; bg='#10211c'
def plot(name,ls,showrefs=True):
 fig,ax=plt.subplots(figsize=(13,9.3),facecolor='#0e1716');ax.set_facecolor(bg);ax.set_aspect('equal');ax.set_xlim(-1,BW+1);ax.set_ylim(BH+1,-1);ax.axis('off');ax.add_patch(Rectangle((0,0),BW,BH,facecolor='#163028',edgecolor='#a6b9ad',lw=1.5,zorder=0))
 # linewidth points computed from figure canvas, approximates physical width faithfully.
 fig.subplots_adjust(left=.025,right=.975,top=.88,bottom=.06);fig.canvas.draw();scale=ax.get_window_extent().width/(BW+2)*72/fig.dpi
 for l in ls:
  tt=[t for t in T if t['layer']==l];lc=LineCollection([[t['a'],t['b']] for t in tt],colors=colors[l],linewidths=[t['width']*scale for t in tt],alpha=.87 if len(ls)==2 else 1,capstyle='round',joinstyle='round',zorder=2+l);ax.add_collection(lc)
 for p in P:
  if not set(ls)&set(p['layers']):continue
  x,y,w,h=p['x'],p['y'],p['w'],p['h'];c='#e0b96b';a=Circle((x,y),w/2,fc=c,ec='#f2d590',lw=.3,zorder=5) if p['kind']=='th' else Rectangle((x-w/2,y-h/2),w,h,fc=c,ec='#f2d590',lw=.3,zorder=5);ax.add_patch(a)
  if p['kind']=='th':ax.add_patch(Circle((x,y),p['drill']/2,fc='#0f1b17',ec='none',zorder=6))
 for v in V:
  x,y=v['at'];ax.add_patch(Circle((x,y),v['size']/2,fc='#d6b16c',ec='none',zorder=5));ax.add_patch(Circle((x,y),v['drill']/2,fc='#0f1b17',ec='none',zorder=6))
 for x,y in holes:ax.add_patch(Circle((x,y),1.6,fc='#08110f',ec='#81958a',lw=1,zorder=7))
 if showrefs:
  for ref,p in F.items():
   x,y=p['x'],p['y'];w,h=p['body'];ax.add_patch(Rectangle((x-w/2,y-h/2),w,h,fc='none',ec='#c7d3bd',lw=.65,ls='--',alpha=.75,zorder=7));ax.text(x,y-h/2-.45,ref,fontsize=6.2,ha='center',va='bottom',color='#e4eee0',zorder=8)
 fig.text(.045,.948,'ROOTCASTLE  /  REI SD24-20  /  R04',color='white',fontsize=21,weight='bold');fig.text(.045,.91,'AUTOROUTED COPPER  |  '+('FRONT + BACK' if len(ls)==2 else 'FRONT (F.Cu)' if ls==[0] else 'BACK (B.Cu), TOP VIEW'),color='#a6b9ad',fontsize=10);fig.text(.955,.948,f'{BW} x {BH} mm',ha='right',color='white',fontsize=14);fig.text(.955,.91,f'{len(nets)} nets / {len(V)} vias / DRAFT',ha='right',color='#a6b9ad',fontsize=10);fig.text(.045,.027,'RED F.Cu   /   TEAL B.Cu   /   GOLD PADS & VIAS',color='#a6b9ad',fontsize=9);fig.text(.955,.027,'NOT FOR FABRICATION',ha='right',color='#ffbd79',fontsize=9);fig.savefig(R/name,dpi=180,facecolor=fig.get_facecolor());plt.close(fig)
plot('PCB_combined.png',[0,1]);plot('PCB_front.png',[0]);plot('PCB_back.png',[1]);
with open(R/'net_routing_summary.csv','w',newline='') as f0:
 w=csv.writer(f0);w.writerow(['net','pad_count','trace_length_mm','via_count','geometry_connected']);
 for n in nets:w.writerow([n,sum(p['net']==n for p in P),lengths[n],sum(v['net']==n for v in V),not any(z['net']==n for z in unconnected)])
for filename in ['pin_netlist.csv','BOM.csv','nets.csv','REI_SD24_20_R04.kicad_sch','REI_NGT.kicad_sym','sym-lib-table']:
 
 if (src/filename).resolve()!=(R/filename).resolve():shutil.copy2(src/filename,R/filename)
