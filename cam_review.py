"""Restricted RS-274X and Excellon geometry export; NOT a native KiCad fabrication export.
Review-only. No soldermask manufacturing compensation or native silkscreen rendering.
"""
import collections,json,re,math,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent; OUT=R/'CAM_REVIEW_ONLY_NOT_FOR_FABRICATION'; OUT.mkdir(exist_ok=True)
s=json.loads((R/'routing.json').read_text()); BW,BH=s['board_mm']; P=s['pads']; T=s['tracks']; V=s['vias']; H=s['mounting_holes']
# Common board-local Cartesian origin: lower left; all layers and drills use this exact transform.
def coord(p):return (round(p[0]*1e6),round((BH-p[1])*1e6))
def ap_c(w):return ('C',round(w,6))
def ap_r(w,h):return ('R',round(w,6),round(h,6))
def flash(p,ap):return ('flash',ap,coord(p))
def draw(a,b,ap):return ('draw',ap,coord(a),coord(b))
def padap(p):return ap_c(p['w']) if p['kind']=='th' else ap_r(p['w'],p['h'])
def formatxy(p):return f'X{p[0]}Y{p[1]}'
def emit_gerber(path,prim):
 aps={a:10+i for i,a in enumerate(sorted({p[1] for p in prim}))};lines=['G04 REI SD24-20 R04 OPTIMIZED - CAM GEOMETRY REVIEW ONLY*','G04 NOT FOR FABRICATION - NOT NATIVE KICAD OUTPUT*','%FSLAX46Y46*%','%MOMM*%','%LPD*%','G01*']
 for a,d in aps.items():lines.append(f'%ADD{d}{a[0]},'+ 'X'.join(f'{v:.6f}' for v in a[1:])+'*%')
 last=None
 for p in prim:
  typ,ap,a,*b=p;d=aps[ap]
  if d!=last:lines.append(f'D{d}*');last=d
  if typ=='flash':lines.append(formatxy(a)+'D03*')
  else:lines.extend([formatxy(a)+'D02*',formatxy(b[0])+'D01*'])
 lines.append('M02*');path.write_text('\n'.join(lines)+'\n')
def read_gerber(path):
 # Independent limited dialect reader; exact normalized primitives, not just counts.
 aps={};d=None;pos=None;out=[]
 for line in path.read_text().splitlines():
  m=re.fullmatch(r'%ADD(\d+)([CR]),([0-9.X]+)\*%',line)
  if m:aps[int(m[1])]=(m[2],*map(float,m[3].split('X')));continue
  m=re.fullmatch(r'D(\d+)\*',line)
  if m:d=int(m[1]);continue
  m=re.fullmatch(r'X(-?\d+)Y(-?\d+)D0([123])\*',line)
  if m:
   nxt=(int(m[1]),int(m[2]));op=int(m[3]);assert d in aps
   if op==1:assert pos is not None;out.append(('draw',aps[d],pos,nxt))
   elif op==3:out.append(('flash',aps[d],nxt))
   pos=nxt
  else:assert line.startswith(('G04','%FS','%MO','%LP','G01','M02')),line
 assert path.read_text().endswith('M02*\n');return out
files={};plans={}
for l,name in [(0,'F_Cu'),(1,'B_Cu')]:
 plan=[draw(t['a'],t['b'],ap_c(t['width'])) for t in T if t['layer']==l]+[flash((p['x'],p['y']),padap(p)) for p in P if l in p['layers']]+[flash(v['at'],ap_c(v['size'])) for v in V];plans[name]=plan
# Mask opening review: pad-size openings only, tented vias assumed. No mask expansion added.
for l,name in [(0,'F_Mask'),(1,'B_Mask')]:plans[name]=[flash((p['x'],p['y']),padap(p)) for p in P if l in p['layers']]+[flash(h,ap_c(3.2)) for h in H]
plans['F_Paste']=[flash((p['x'],p['y']),padap(p)) for p in P if p['kind']=='smd']
corners=[(0,0),(BW,0),(BW,BH),(0,BH),(0,0)];plans['Edge_Cuts']=[draw(a,b,ap_c(.05)) for a,b in zip(corners,corners[1:])]
for name,plan in plans.items():
 path=OUT/f'REI_SD24_20_R04_{name}.gbr';emit_gerber(path,plan);actual=read_gerber(path);assert collections.Counter(actual)==collections.Counter(plan);files[path.name]={'primitives':len(plan),'flash_count':sum(p[0]=='flash' for p in plan),'draw_count':sum(p[0]=='draw' for p in plan),'readback':'PASS'}
# Drills are separate plated and non-plated sets. Explicit metric decimal coordinates.
for name,items in [('PTH',[(p['drill'],(p['x'],p['y'])) for p in P if p['kind']=='th']+[(v['drill'],v['at']) for v in V]),('NPTH',[(3.2,h) for h in H])]:
 items=[(round(d,6),coord(p)) for d,p in items];tools={d:i+1 for i,d in enumerate(sorted({d for d,p in items}))};lines=['M48','; REI SD24-20 R04 REVIEW ONLY - NOT FOR FABRICATION','FMAT,2','METRIC']+[f'T{i:02d}C{d:.6f}' for d,i in tools.items()]+['%','G90','M71'];
 for d,i in tools.items():
  lines.append(f'T{i:02d}');lines +=[f'X{x/1e6:.6f}Y{y/1e6:.6f}' for dia,(x,y) in items if dia==d]
 lines+=['M30'];path=OUT/f'REI_SD24_20_R04_{name}.drl';path.write_text('\n'.join(lines)+'\n')
 dia={};cur=None;act=[]
 for line in path.read_text().splitlines():
  m=re.fullmatch(r'T(\d+)C([\d.]+)',line)
  if m:dia[int(m[1])]=float(m[2]);continue
  m=re.fullmatch(r'T(\d+)',line)
  if m:cur=int(m[1]);continue
  m=re.fullmatch(r'X(-?[\d.]+)Y(-?[\d.]+)',line)
  if m:assert cur in dia;act.append((dia[cur],(round(float(m[1])*1e6),round(float(m[2])*1e6))))
 assert collections.Counter(act)==collections.Counter(items);files[path.name]={'holes':len(items),'tools':len(tools),'readback':'PASS'}
for name,a in files.items():a['sha256']=hashlib.sha256((OUT/name).read_bytes()).hexdigest()
report={'status':'CAM_REVIEW_ONLY_NOT_FOR_FABRICATION','exporter':'restricted local RS-274X / Excellon geometry writer','native_kicad_gerber':'NOT VERIFIED','readback_scope':'exact normalized primitive and drill comparison against routed geometry; no external CAM parser or fab DFM','origin':'board lower-left, mm, all outputs share transform','board_mm':[BW,BH],'mask_assumptions':'zero pad expansion, vias tented, mounting openings 3.2 mm; review only','omitted':'native silkscreen and fabrication/assembly outputs; no back paste (no back SMD)','files':files}
(OUT/'cam_readback.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
(OUT/'README.md').write_text('''# CAM geometry review only\n\n**DO NOT FABRICATE.** These are actual RS-274X geometry and Excellon drill files for the optimized R04 draft, not a native KiCad fabrication release. They are intended for engineering/CAM review.\n\nThe set includes top/bottom copper, top/bottom pad-size mask openings, front paste, outline, and separate plated/non-plated drill files. Native silkscreen rendering is omitted; mask expansion, via tenting, footprint dimensions, stack-up, thermal behavior and electrical safety are unqualified. All coordinates share a board-local lower-left origin. Each exported primitive and drill was read back and compared with the routing model. The restricted reader is not an independent commercial CAM engine. See `cam_readback.json`.\n\nUse KiCad ERC/DRC, verified manufacturer land patterns, a fabricator DFM review and qualified electrical tests before creating an approved fabrication release. R04 current-adjustment open-fault behavior remains unresolved.\n''')
