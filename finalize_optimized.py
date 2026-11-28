"""Preserve baseline footprints/silkscreen, and audit the final routed EDA artifact."""
import json, math, csv, collections, hashlib, re
from pathlib import Path
from shapely.geometry import Point, box, LineString
from shapely.strtree import STRtree
import circuit_builder as cb
import optimize_routes as o
R=Path(__file__).resolve().parent
s=json.loads((R/'routing.json').read_text()); base=json.loads((R/'routing_baseline.json').read_text()); pass1=json.loads((R/'routing_pass1.json').read_text()); report=json.loads((R/'audit.json').read_text()); prior=json.loads((R/'audit_baseline.json').read_text())
assert s['pads']==base['pads'] and s['parts']==base['parts'] and s['mounting_holes']==base['mounting_holes']
assert not any(report[k] for k in ['unconnected','floating_copper','copper_clearance_violations','edge_violations','drill_spacing_violations','body_overlap_candidates'])
assert report['minimum_copper_spacing_mm']>=prior['minimum_copper_spacing_mm']-1e-6
assert report['routed_connections']==report['required_connections']==137
# Keep original PCB footprint and silkscreen records byte-for-byte, except the revision label.
f=lambda x:f'{float(x):.6f}'.rstrip('0').rstrip('.') or '0'
xy=lambda a:' '.join(f(x+20) for x in a)
basepcb=(R/'board_baseline.kicad_pcb').read_text(); lines=[l for l in basepcb.splitlines() if not l.lstrip().startswith(('(segment ','(via '))];assert lines[-1].strip()==')'
assert sum(l.lstrip().startswith('(segment ') for l in basepcb.splitlines())==len(base['tracks'])
assert sum(l.lstrip().startswith('(via ') for l in basepcb.splitlines())==len(base['vias'])
ni={n:i+1 for i,n in enumerate(sorted({p['net'] for p in s['pads'] if p['net']!='NC'}))}
for t in s['tracks']:lines.insert(-1,f'  (segment (start {xy(t["a"])}) (end {xy(t["b"])}) (width {f(t["width"])}) (layer "{"F.Cu" if t["layer"]==0 else "B.Cu"}") (net {ni[t["net"]]}))')
for v in s['vias']:lines.insert(-1,f'  (via (at {xy(v["at"])}) (size {f(v["size"])}) (drill {f(v["drill"])}) (layers "F.Cu" "B.Cu") (net {ni[v["net"]]}))')
pcb='\n'.join(lines)+'\n';pcb=pcb.replace('R04 DRAFT','R04 OPT DRAFT');p=R/'REI_SD24_20_R04_ROUTED_DRAFT.kicad_pcb';p.write_text(pcb)
pr=cb.parse(pcb);br=cb.parse(basepcb);children=cb.children;child=cb.child
# Verify all immutable footprint geometry, net records, board outline, and label records.
for k in ['footprint','net','gr_rect','setup','general','layers']:assert children(pr,k)==children(br,k),(k,'unexpected change')
def readxy(a,k):return tuple(round(float(x)-20,6) for x in child(a,k)[1:3])
def track_key(t):return (ni[t['net']],t['layer'],round(t['width'],6),tuple(round(x,6) for x in t['a']),tuple(round(x,6) for x in t['b']))
ex=[(int(child(a,'net')[1]),0 if child(a,'layer')[1]=='F.Cu' else 1,round(float(child(a,'width')[1]),6),readxy(a,'start'),readxy(a,'end')) for a in children(pr,'segment')]
assert collections.Counter(ex)==collections.Counter(map(track_key,s['tracks']))
exv=[(int(child(a,'net')[1]),readxy(a,'at'),round(float(child(a,'size')[1]),6),round(float(child(a,'drill')[1]),6)) for a in children(pr,'via')];assert collections.Counter(exv)==collections.Counter((ni[v['net']],tuple(round(x,6) for x in v['at']),round(v['size'],6),round(v['drill'],6)) for v in s['vias'])
# Compare actual pad net IDs in native-file syntax to unchanged pin-netlist.
actual={}
for a in children(pr,'footprint'):
 r=next(x[2] for x in children(a,'property') if x[1]=='Reference')
 if r not in s['parts']:continue
 for z in children(a,'pad'):
  nn=next(iter(children(z,'net')),None);actual[(r,str(z[1]))]=nn[2] if nn else 'NC'
expected={(r['ref'],r['physical_pin']):r['net'] for r in csv.DictReader((R/'pin_netlist.csv').open(encoding='utf-8-sig'))};assert actual==expected
# Active input-domain spacing, exact geometry (excluding NC pad copper for separate functional-domain metric).
sh=[(p['net'],p['layers'],o.pg(p),f'{p["ref"]}:{p["pin"]}') for p in s['pads'] if p['net']!='NC']+[(t['net'],[t['layer']],o.tg(t),f'T{i}') for i,t in enumerate(s['tracks'])]+[(v['net'],[0,1],o.vg(v),f'V{i}') for i,v in enumerate(s['vias'])]
sep=100;pair=None
for l in (0,1):
 a=[z for z in sh if z[0] in o.ISO and l in z[1]];b=[z for z in sh if z[0] not in o.ISO and l in z[1]];tree=STRtree([z[2] for z in b])
 for z in a:
  q=b[int(tree.nearest(z[2]))];d=z[2].distance(q[2]);
  if d<sep:sep=d;pair=(z[3],q[3],l)
# Independent width-filtered connectivity of designated power-return pads. A pass is not a current rating.
heavy=[p for p in s['pads'] if p['net']=='GND' and (p['ref'] in ('X2','C4','D1','D2','F1','C1','C3','TP2') or p['ref'].startswith(('RSA','RSB')) or (p['ref']=='U1' and p['pin'] in (13,17)))];
objs=[(p['layers'],o.pg(p),f'{p["ref"]}:{p["pin"]}') for p in heavy]+[([t['layer']],o.tg(t),f'T{i}') for i,t in enumerate(s['tracks']) if t['net']=='GND' and t['width']>=.85-1e-7]+[([0,1],o.vg(v),f'V{i}') for i,v in enumerate(s['vias']) if v['net']=='GND' and v['size']>=.9-1e-7]
parents=list(range(len(objs)))
def root(a):
 while parents[a]!=a:parents[a]=parents[parents[a]];a=parents[a]
 return a
for l in (0,1):
 ids=[i for i,z in enumerate(objs) if l in z[0]];gs=[objs[i][1] for i in ids];tree=STRtree(gs)
 for i,g in enumerate(gs):
  for j in tree.query(g,predicate='dwithin',distance=1e-7):
   if int(j)>i:parents[root(ids[i])]=root(ids[int(j)])
# include other GND plated pad barrels if they serve as layer bridges (physical pads may be on route)
heavy_groups=len({root(i) for i in range(len(heavy))})
report.update(active_input_to_motor_domain_spacing_mm=round(sep,6),active_domain_spacing_pair=pair,isolation_rating='NOT VERIFIED; low-voltage functional separation only',schematic_pcb_footprint_ref_map='PASS (immutable baseline footprint records; 193 pad nets compared)',export_structure_parse='PASS',export_pad_net_compare='PASS',export_segment_geometry_compare='PASS',export_via_geometry_compare='PASS',silkscreen_native_drc='NOT VERIFIED',native_uuid_link_and_erc_drc='NOT VERIFIED',power_return_width_filtered_groups=heavy_groups,power_return_width_filtered_pad_count=len(heavy),power_return_width_filtered_check='PASS' if heavy_groups==1 else 'NOT VERIFIED (width-filtered network not one connected group)',baseline_pcb_sha256=hashlib.sha256(basepcb.encode()).hexdigest(),optimized_pcb_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
length0=o.length(base['tracks']);length1=o.length(s['tracks']);wider=[t for t in s['tracks'] if t['net'] in ('VIN_24','VIN_FUSED','VM','A+','A-','B+','B-','NFA','NFB') and t['width']>1.0]
summary={'method':'three-pass constrained geometric cleanup, A* multi-target shared-tree reroute at 18/32/50 grid via penalties, exact geometry re-audit','baseline_segments':len(base['tracks']),'optimized_segments':len(s['tracks']),'baseline_vias':len(base['vias']),'optimized_vias':len(s['vias']),'baseline_length_mm':round(length0,3),'optimized_length_mm':round(length1,3),'segment_reduction_percent':round(100*(1-len(s['tracks'])/len(base['tracks'])),2),'via_reduction_percent':round(100*(1-len(s['vias'])/len(base['vias'])),2),'length_change_percent':round(100*(length1/length0-1),3),'power_trace_above_1mm_length_mm':round(o.length(wider),3),'power_trace_max_width_mm':max(t['width'] for t in s['tracks']),'minimum_copper_clearance_mm':report['minimum_copper_spacing_mm'],'minimum_drill_gap_mm':report['min_drill_gap_mm'],'baseline_minimum_drill_gap_mm':prior['min_drill_gap_mm'],'active_input_spacing_mm':report['active_input_to_motor_domain_spacing_mm'],'baseline_active_input_spacing_mm':prior['active_input_to_motor_domain_spacing_mm'],'accepted_tree_nets':len(s.get('tree_reroute',[])),'circuit_netlist_changed':False,'fabrication_release':'HOLD','tradeoff':'Weighted via reduction and trace width prioritized; total copper centerline length increases slightly.'}
report['optimization_summary']=summary;(R/'audit.json').write_text(json.dumps(report,indent=2)+'\n');(R/'optimization_summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2));print('Power return width-filtered components:',heavy_groups,'of',len(heavy),'pads');print('all serialized geometry, footprint and net records matched')
