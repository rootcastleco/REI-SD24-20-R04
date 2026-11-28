from pathlib import Path
from collections import defaultdict, Counter
import csv, json, math, uuid, re, html, itertools, hashlib
P=Path(__file__).parent
Q=lambda x: json.dumps(str(x),ensure_ascii=False)
U=lambda: str(uuid.uuid4())
G='GND'; V='VREG'; L='VLOG_5V'; B='VM'; I='ISO_5V'
# Each pin is physical number, pin name, electrical type, net (None = no connect).
# NGT0916 source transcribed from 2019 modified schematic, not physical continuity.
DR_NAMES=['ALERT','SGND','TQ','LATCH_AUTO','VREF','VCC_B','M1','M2','M3','OUT2B','NFB','OUT1B','PGNDB','OUT2A','NFA','OUT1A','PGNDA','ENABLE','RESET','VCC_A','CLK','CW_CCW','OSC','VREG','MO']
DR_TYPES=['open_collector','power_in','input','input','input','power_in','input','input','input','output','passive','output','power_in','output','passive','output','power_in','input','input','power_in','input','input','passive','power_out','open_collector']
MONO_NAMES=['1A_N','1B','1CLR_N','1Q_N','2Q','2CX','2RXCX','GND','2A_N','2B','2CLR_N','2Q_N','1Q','1CX','1RXCX','VCC']
MONO_TYPES=['input','input','input','output','output','passive','passive','power_in','input','input','input','output','output','passive','passive','power_in']
HCT_NAMES=['1A','1Y','2A','2Y','3A','3Y','GND','4Y','4A','5Y','5A','6Y','6A','VCC']
HCT_TYPES=['input','output','input','output','input','output','power_in','output','input','output','input','output','input','power_in']
SRC='NGT modified schematic, 2019-05, source transcription'; FIX='REI proposed design change (not bench verified)'
class Circuit:
 def __init__(self,name):self.name=name;self.parts={}
 def add(self,ref,value,pins,group,kind='block',package='',note='',status=SRC,dnp=False):
  assert ref not in self.parts
  self.parts[ref]=dict(ref=ref,value=value,pins=[dict(number=str(n),name=nm,type=t,net=nt) for n,nm,t,nt in pins],group=group,kind=kind,package=package,note=note,status=status,dnp=dnp)
 def simple(self,ref,value,a,b,group,kind='R',package='',note='',status=SRC,dnp=False):
  # 1 = first terminal. Diode/LED physical pin 1 = cathode, pin 2 = anode.
  names={'R':('1','2'),'C':('1','2'),'CP':('+','-'),'D':('K','A'),'LED':('K','A'),'F':('1','2')}.get(kind,('1','2'))
  self.add(ref,value,[(1,names[0],'passive',a),(2,names[1],'passive',b)],group,kind,package,note,status,dnp)
 def nets(self):
  d=defaultdict(list)
  for r,p in self.parts.items():
   for x in p['pins']:
    if x['net'] is not None:d[x['net']].append((r,x['number']))
  return dict(sorted(d.items()))
 def net(self,r,n):return next(x['net'] for x in self.parts[r]['pins'] if x['number']==str(n))
 def setnet(self,r,n,v):next(x for x in self.parts[r]['pins'] if x['number']==str(n))['net']=v
 def remove(self,*rr):
  for r in rr:del self.parts[r]
 def export(self):
  p=P/self.name;p.mkdir(exist_ok=True)
  (p/'circuit.json').write_text(json.dumps(dict(name=self.name,components=list(self.parts.values()),nets=self.nets()),indent=2,ensure_ascii=False))
  def table(name,cols,rows):
   with (p/name).open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(cols);w.writerows(rows)
  table('BOM.csv',['ref','value','kind','package','fit','provenance','note'],[(r,x['value'],x['kind'],x['package'],'DNP' if x['dnp'] else 'FIT',x['status'],x['note']) for r,x in self.parts.items()])
  table('pin_netlist.csv',['ref','physical_pin','pin_function','electrical_type','net','provenance'],[(r,z['number'],z['name'],z['type'],z['net'] if z['net'] else 'NC',x['status']) for r,x in self.parts.items() for z in x['pins']])
  table('nets.csv',['net','pin_count','nodes'],[(n,len(nodes),' '.join(f'{a}:{b}' for a,b in nodes)) for n,nodes in self.nets().items()])
  # Legacy KiCad generic netlist, independent of PCB placement.
  s=['(export (version "D")',' (design (source '+Q(self.name+'.kicad_sch')+'))',' (components']
  for r,x in self.parts.items(): s.append(f'  (comp (ref {Q(r)}) (value {Q(x["value"])}) (footprint {Q(x["package"])}) (libsource (lib "REI_NGT") (part {Q(r)})) (tstamp {Q(U())}))')
  s.append(' ) (nets')
  for j,(n,nodes) in enumerate(self.nets().items(),1):s.append(f'  (net (code {j}) (name {Q(n)}) '+''.join(f'(node (ref {Q(r)}) (pin {Q(k)}))' for r,k in nodes)+')')
  s.append(' ))');(p/'circuit.net').write_text('\n'.join(s))
  return p

def blockpins(names,types,nets):return [(i+1,n,t,v) for i,(n,t,v) in enumerate(zip(names,types,nets))]
def src_circuit():
 c=Circuit('01_source_NGT0916');S=c.simple;A=c.add
 A('X1','CONTROL 4P',blockpins(['ENA','DIR','STEP','5V'],['passive']*4,['ENA_IN','DIR_IN','STEP_IN',I]),'INPUT',package='TerminalBlock_1x04_P5.08mm',note='Pin 1 ENA; common anode 5 V; external sink inputs.')
 A('X2','MOTOR / POWER 6P',blockpins(['GND','VM+','A+','A-','B+','B-'],['passive']*6,[G,B,'A+','A-','B+','B-']),'POWER',package='TerminalBlock_1x06_P5.08mm')
 A('J3','AUX CONTROL 4P',blockpins(['ENA','DIR','STEP','5V'],['passive']*4,['ENA_IN','DIR_IN','STEP_IN',I]),'INPUT',package='PinHeader_1x04_P2.54mm',status='Source board rear photograph; duplicate header; physical orientation must be checked')
 for ref,sig,rin,rpd in [('OC2','ENA','R6','R9'),('OC3','DIR','R5','R8'),('OC1','STEP','R4','R7')]:
  S(rin,'300R',sig+'_IN',sig+'_K','INPUT',package='R SMD (size unverified)')
  A(ref,'PC817',[(1,'A','passive',I),(2,'K','passive',sig+'_K'),(3,'E','passive',sig),(4,'C','passive',V)],'INPUT',package='DIP-4_P7.62mm',note='Collector to VREG, emitter pull-down; input sink active.')
  S(rpd,'2.2k',sig,G,'INPUT',package='R SMD (size unverified)')
 A('U1','TB6600HG',blockpins(DR_NAMES,DR_TYPES,['ALERT_N',G,'TQ',G,'VREF',B,'M1','M2','M3','B-','NFB','B+',G,'A-','NFA','A+',G,'ENA','RESET',B,'STEP','DIR','OSC',V,'MO_N']),'DRIVER',package='HZIP25-P-1.00F',note='25 logical pins crosschecked Toshiba pin functions; source PCB staggered pads.')
 S('R1','30k','OSC',G,'DRIVER');S('R2','12k',V,'RESET','DRIVER');S('C6','100nF','RESET',G,'DRIVER','C')
 S('C1','100nF',B,G,'POWER','C',note='Close to driver VCC');S('C3','100nF',B,G,'POWER','C',note='Close to driver VCC')
 S('C4','470uF / 50V',B,G,'POWER','CP');S('D1','SS56',B,G,'POWER','D',note='Shunt Schottky cathode VM; not a series reverse-polarity barrier.')
 S('C2','10uF',V,G,'POWER','C');S('C5','4.7uF',V,G,'POWER','C')
 for phase in 'AB':
  for j in range(1,4):S(f'RS{phase}{j}','0.62R','NF'+phase,G,'POWER',note='3 parallel each phase; reference names assigned by REI; physical 4-hole dual pad bank.')
 A('SW1','DIP 4',blockpins(['1','2','3','4','4','3','2','1'],['passive']*8,[V,V,V,'IDLE_DRAIN','TQ','M3','M2','M1']),'CONFIG',package='DIP-8_W7.62mm',note='Switch pairs 1-8,2-7,3-6,4-5.')
 S('R16','10k',V,'TQ','CONFIG');S('R11','15k',V,'REF_TOP','CONFIG');A('VR1','20k',blockpins(['TOP','WIPER','BOTTOM'],['passive']*3,['REF_TOP','VREF',G]),'CONFIG',package='Trimmer (size unverified)')
 S('C11','100nF','VREF',G,'CONFIG','C',note='Both nodes crossed in published drawing; populate state uncertain; DNP for source transcription.',dnp=True)
 A('TP1','+UR',[(1,'VREF','passive','VREF')],'CONFIG',note='Cross mark in source; PCB has +VR / +UR pad')
 A('TP2','GND',[(1,'GND','passive',G)],'CONFIG',note='PCB silkscreen')
 A('IC1','74123D',blockpins(MONO_NAMES,MONO_TYPES,[G,'STEP',V,'IDLE_GATE',None,G,None,G,None,None,G,None,None,G,'IDLE_RC',V]),'IDLE',package='SOIC-16_3.9x9.9mm_P1.27mm',note='Unused 2A/2B inputs shown floating in source; corrected in Rev1B.')
 S('R14','1M',V,'IDLE_RC','IDLE');S('C10','1.5uF','IDLE_RC',G,'IDLE','C')
 A('T1','2N7002',[(1,'G','input','IDLE_GATE'),(2,'S','passive',G),(3,'D','passive','IDLE_DRAIN')],'IDLE',package='SOT-23')
 for r,n,nt in [('R13','PWR',G),('R10','RUN','MO_N'),('R3','ALR','ALERT_N')]:
  S(r,'2.2k',V,n+'_LED','STATUS');S('LED_'+n,n,nt,n+'_LED','STATUS','LED',note='RUN is MO index monitor, not speed detector.')
 return c

def corrected(source):
 import copy
 c=copy.deepcopy(source);c.name='02_REI_functional_24V_DRAFT';S=c.simple;A=c.add
 def change(r,value=None,note=None):
  c.parts[r]['status']=FIX
  if value is not None:c.parts[r]['value']=value
  if note is not None:c.parts[r]['note']=note
 # Separate power domain, input fuse and reverse protection; 24V bench input only.
 c.setnet('X2',2,'VIN_24');change('X2',note='Same physical terminal order; prototype input 22-24 V DC, current limited.')
 S('F1','3A DC fuse candidate','VIN_24','VIN_FUSED','POWER','F',note='Select DC breaking rating and time-current curve for real supply/load.',status=FIX)
 S('D2','SS56 series',B,'VIN_FUSED','POWER','D',note='Cathode VM; size and thermal validate. No hot plugging.',status=FIX)
 change('D1','SMCJ24A',note='Unidirectional TVS cathode VM; bench-only transient suppression; energy/back-EMF clamp validation required.')
 change('C4','470uF / 63V');change('C1','100nF / 100V');change('C3','100nF / 100V')
 A('U2','R-78HB5.0-0.5',blockpins(['VIN','GND','5V_OUT'],['power_in','power_in','power_out'],[B,G,L]),'POWER',package='SIP-3_P2.54mm',status=FIX,note='RECOM 9-72V input, 5V 500mA; separate logic rail.')
 S('C12','2.2uF / 100V',B,G,'POWER','C',status=FIX);S('C13','22uF / 16V',L,G,'POWER','C',status=FIX);S('R17','470R / 0.25W',L,G,'POWER',status=FIX,note='>=10mA nominal converter minimum load; check low-end 5V tolerance.')
 # VREG decoupling solely 100nF; use local 5V for auxiliary logic and opto collector loads.
 change('C2','100nF / 16V','VREG manufacturer decoupling; short trace to SGND.')
 c.setnet('C5',1,L);change('C5','100nF / 16V','Place at IC1 VCC/GND.')
 for r in ('OC1','OC2','OC3'):c.setnet(r,4,L);change(r,note='Separate regulated 5V collector; emitter active high. PC817 speed to be measured.')
 c.setnet('OC1',3,'STEP_RAW');c.setnet('R7',1,'STEP_RAW');change('R7')
 c.setnet('IC1',16,L);c.setnet('IC1',3,L);c.setnet('IC1',9,G);c.setnet('IC1',10,G);change('IC1','CD74HCT123M','Unused digital inputs grounded; 5V TTL input thresholds; source 74123D replaced with identified CMOS variant.')
 c.setnet('R14',1,L);change('R14','470k','Timing 0.45*R*C; selected value within practical range. Verify RC leakage and tolerance.')
 change('C10','2.2uF','Low-leakage X7R; effective capacitance measured at bias; nominal idle delay 0.465 s.')
 # Use VREG for driver-side pulls and reference. Do not overdrive monitor pins.
 change('R1','51k','Manufacturer typical 40kHz chopping frequency, guaranteed design range 28-52kHz.')
 change('R11','30k 1%','Upper fixed VREF divider.');change('VR1','10k +/-20%','Rheostat: wiper tied to upper end; fixed lower resistor bounds VREF.');c.setnet('VR1',1,'VREF');c.setnet('VR1',3,'REF_LOW');c.setnet('R11',2,'VREF')
 S('R18','3.3k 1%','REF_LOW',G,'CONFIG',status=FIX)
 change('C11','100nF','Fit for reference filtering after divider; source DNP.');c.parts['C11']['dnp']=False
 change('R16','10k','TQ pull-up; SW4 on enables automatic 30% idle current.')
 # Buffer monitored signals and clean STEP; HCT14 two cascaded inverters maintain rising-edge behavior.
 A('U3','SN74HCT14D',blockpins(HCT_NAMES,HCT_TYPES,['STEP_RAW','STEP_N','STEP_N','STEP','ALERT_N','ALARM_H',G,'INDEX_H','MO_N',None,G,None,G,L]),'STATUS',package='SOIC-14_3.9x8.7mm_P1.27mm',status=FIX,note='Schmitt STEP buffer and open-drain status buffers; unused inputs GND.')
 S('R19','33k 1%',V,'ALERT_N','STATUS',status=FIX);S('R20','33k 1%',V,'MO_N','STATUS',status=FIX)
 S('C14','100nF / 16V',L,G,'STATUS','C',status=FIX,note='U3 local decoupling')
 for r,n,net in [('R13','PWR',L),('R10','RUN','INDEX_H'),('R3','ALR','ALARM_H')]:
  c.setnet(r,1,net);change(r,'2.2k');c.setnet('LED_'+n,1,G);change('LED_'+n,note='Buffered; RUN means electrical index, ALR thermal/overcurrent indicator.')
 for r in ('RSA1','RSA2','RSA3','RSB1','RSB2','RSB3'):change(r,'0.62R 1% / 1W','Low-inductance current sense; 3 in parallel; Kelvin sense and thermal validation required.')
 # Standby defaults all M bits low; choose valid mode before power. Enable inactive on disconnected inputs.
 return c

# KiCad 8 schematic with embedded symbols; all connections via named labels, no external library dependency.
# Compact but legible net-labelled symbols; actual CAD load/ERC not available in this environment.
def pin_layout(part):
 pp=part['pins']; n=len(pp);kind=part['kind']; out=[]
 if n==2 and kind!='block':
  for idx,z in enumerate(pp):out.append((z,(-7.62 if idx==0 else 7.62),0,(0 if idx==0 else 180)))
  return out,3.81,2.54
 # Split large pin list, retaining numbers. Evenly space 2.54 mm.
 nl=math.ceil(n/2);nr=n-nl; half=max(3.81,(nl-1)*1.27+2.54);bw=12.7 if n>8 else 8.89
 for side,slice_ in [(0,pp[:nl]),(1,pp[nl:])]:
  for i,z in enumerate(slice_):out.append((z,(-bw-2.54 if side==0 else bw+2.54),(len(slice_)-1)*1.27-i*2.54,0 if side==0 else 180))
 return out,bw,half

def fx(size=1.27,extra=''):return f'(effects (font (size {size} {size})) {extra})'
def symdef(ref,part,embedded=True):
 pl,bw,h=pin_layout(part);id_=f'REI_NGT:{ref}' if embedded else ref
 s=[f'(symbol {Q(id_)} (pin_names (offset 0.5)) (in_bom yes) (on_board yes) (property "Reference" {Q(ref)} (at 0 {h+2.54} 0) {fx()}) (property "Value" {Q(part["value"])} (at 0 {-h-2.54} 0) {fx()}) (property "Footprint" "" (at 0 0 0) {fx(extra="hide")}) (property "Datasheet" "" (at 0 0 0) {fx(extra="hide")})']
 s.append(f'(symbol {Q(ref+"_0_1")} (rectangle (start {-bw} {h}) (end {bw} {-h}) (stroke (width 0.254) (type default)) (fill (type background))))')
 s.append(f'(symbol {Q(ref+"_1_1")}')
 for z,x,y,a in pl:s.append(f'(pin {z["type"]} line (at {x} {y} {a}) (length {3.81 if len(pl)==2 and part["kind"]!="block" else 2.54}) (name {Q(z["name"])} {fx(1)}) (number {Q(z["number"])} {fx(1)}))')
 s.append('))');return '\n'.join(s)

def placements(c):
 # A2 landscape: six functional columns, power split into two columns if needed.
 groups=defaultdict(list)
 for r,x in c.parts.items():groups[x['group']].append(r)
 columns=[('INPUT',groups['INPUT']),('IDLE / CONFIG',groups['IDLE']+groups['CONFIG']),('DRIVER',groups['DRIVER']),('POWER',groups['POWER'][:12]),('POWER / SENSE',groups['POWER'][12:]),('STATUS',groups['STATUS'])]
 pos={}; heads=[]
 for col,(label,refs) in enumerate(columns):
  x=50+col*97; y=23;heads.append((label,x,12))
  for r in refs:
   _,bw,h=pin_layout(c.parts[r]);y+=h+5.08;pos[r]=(x,round(y,2));y+=h+8.89
  assert y<413,(label,y)
 return pos,heads

def make_kicad(c,p):
 root=U();positions,heads=placements(c);s=[f'(kicad_sch (version 20231120) (generator eeschema) (uuid {root}) (paper "A2") (title_block (title {Q(c.name+" - DRAFT NOT VERIFIED")}) (rev "1") (company "Rootcastle Engineering & Innovation - source NGT Automations"))','(lib_symbols']
 for r,part in c.parts.items():s.append(symdef(r,part))
 s.append(')')
 for title,x,y in heads:s.append(f'(text {Q(title)} (at {x} {y} 0) {fx(2.54)} (uuid {U()}))')
 for r,part in c.parts.items():
  cx,cy=positions[r];pl,bw,h=pin_layout(part)
  for pin,dx,dy,a in pl:
   x=round(cx+dx,3);y=round(cy-dy,3);ex=round(x+(-5.08 if a==0 else 5.08),3)
   if pin['net'] is None:s.append(f'(no_connect (at {x} {y}) (uuid {U()}))')
   else:
    s.append(f'(wire (pts (xy {x} {y}) (xy {ex} {y})) (stroke (width 0) (type default)) (uuid {U()}))')
    s.append(f'(label {Q(pin["net"])} (at {ex} {y} {0 if a==0 else 180}) {fx(1.0,"(justify left bottom)" if a==0 else "(justify right bottom)")} (uuid {U()}))')
  i=U();s.append(f'(symbol (lib_id {Q("REI_NGT:"+r)}) (at {cx} {cy} 0) (unit 1) (in_bom yes) (on_board yes) (dnp {"yes" if part["dnp"] else "no"}) (uuid {i}) (property "Reference" {Q(r)} (at {cx} {round(cy-h-2.54,3)} 0) {fx(1.27)}) (property "Value" {Q(part["value"])} (at {cx} {round(cy+h+2.54,3)} 0) {fx(1.0)}) (property "Footprint" "" (at {cx} {cy} 0) {fx(extra="hide")}) (property "Datasheet" "" (at {cx} {cy} 0) {fx(extra="hide")})')
  for z,*_ in pl:s.append(f'(pin {Q(z["number"])} (uuid {U()}))')
  s.append(f'(instances (project {Q(c.name)} (path {Q("/"+root)} (reference {Q(r)}) (unit 1)))))')
 s.append('(sheet_instances (path "/" (page "1"))) )');(p/(c.name+'.kicad_sch')).write_text('\n'.join(s))
 (p/'REI_NGT.kicad_sym').write_text('(kicad_symbol_lib (version 20231120) (generator kicad_symbol_editor)\n'+'\n'.join(symdef(r,x,False) for r,x in c.parts.items())+'\n)')
 (p/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "REI_NGT") (type "KiCad") (uri "${KIPRJMOD}/REI_NGT.kicad_sym") (options "") (descr "Generated net-labelled symbols")))\n')
 # Browser/print preview separate from KiCad renderer.
 esc=lambda t:html.escape(str(t));colors={'INPUT':'#0e3d8a','DRIVER':'#0e3d8a','POWER':'#9a3412','CONFIG':'#228b55','IDLE':'#228b55','STATUS':'#475569'}
 svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 594 420" width="1782" height="1260">','<rect width="594" height="420" fill="#fff"/>','<g font-family="DejaVu Sans,Arial,sans-serif">',f'<text x="7" y="5.5" font-size="3.1" font-weight="bold" fill="#121826">{esc(c.name)} | DRAFT / NOT VERIFIED</text>']
 for title,x,y in heads:svg.append(f'<rect x="{x-44}" y="{y-4}" width="88" height="7" fill="#e9edf2"/><text x="{x}" y="{y+0.5}" text-anchor="middle" font-size="2.6" fill="#253044" font-weight="bold">{esc(title)}</text>')
 for r,part in c.parts.items():
  cx,cy=positions[r];pl,bw,h=pin_layout(part);color=colors[part['group']]
  svg.append(f'<rect x="{cx-bw}" y="{cy-h}" width="{2*bw}" height="{2*h}" fill="#f8fafc" stroke="{color}" stroke-width=".35"/>')
  svg.append(f'<text x="{cx}" y="{cy-h-1.5}" text-anchor="middle" font-size="2.1" font-weight="bold" fill="{color}">{esc(r)}</text><text x="{cx}" y="{cy+h+2.4}" text-anchor="middle" font-size="1.75">{esc(part["value"])}{" [DNP]" if part["dnp"] else ""}</text>')
  for z,dx,dy,a in pl:
   x=cx+dx;y=cy-dy;xx=cx-bw if a==0 else cx+bw;end=x-5 if a==0 else x+5;anchor='end' if a==0 else 'start';tx=end-0.6 if a==0 else end+0.6
   svg.append(f'<path d="M {xx} {y} H {end}" stroke="#58687a" stroke-width=".25" fill="none"/><text x="{tx}" y="{y+.45}" font-size="1.65" text-anchor="{anchor}" fill="#0e3d8a">{esc(z["net"] or "NC")}</text>')
   ix=xx+.5 if a==0 else xx-.5;anc='start' if a==0 else 'end';nm=z['number']+' '+z['name'] if len(pl)>2 else z['name']
   svg.append(f'<text x="{ix}" y="{y+.42}" text-anchor="{anc}" font-size="1.24" fill="#1f2937">{esc(nm)}</text>')
 svg.append('</g></svg>');(p/'schematic_preview.svg').write_text('\n'.join(svg))

# Independent syntax/connection audit: parse generated S-expressions, reconstruct wire/label mapping, compare all physical pins.
def parse(s):
 toks=re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+',s);stack=[];root=None
 for t in toks:
  if t=='(':stack.append([])
  elif t==')':
   a=stack.pop()
   if stack:stack[-1].append(a)
   else:assert root is None;root=a
  else:stack[-1].append(json.loads(t) if t.startswith('"') else t)
 assert not stack;return root

def children(x,k):return [a for a in x if isinstance(a,list) and a and a[0]==k]
def child(x,k):return children(x,k)[0]
def xy(a):return tuple(round(float(x),3) for x in a[1:3])
def audit(c,p):
 root=parse((p/(c.name+'.kicad_sch')).read_text());assert root[0]=='kicad_sch'
 labels={xy(child(l,'at')):l[1] for l in children(root,'label')};nc={xy(child(n,'at')) for n in children(root,'no_connect')};wire={}
 for w in children(root,'wire'):
  a,b=map(xy,child(w,'pts')[1:]);assert a not in wire and b in labels,(a,b);wire[a]=labels[b]
 lib={x[1]:x for x in children(child(root,'lib_symbols'),'symbol')};found={}
 for sym in children(root,'symbol'):
  r=next(a[2] for a in children(sym,'property') if a[1]=='Reference');cx,cy=xy(child(sym,'at'));lid=child(sym,'lib_id')[1]
  for unit in children(lib[lid],'symbol'):
   for pin in children(unit,'pin'):
    dx,dy=xy(child(pin,'at'));number=child(pin,'number')[1];pt=(round(cx+dx,3),round(cy-dy,3));assert pt in wire or pt in nc,(r,number,pt);found[(r,number)]=wire.get(pt)
 expected={(r,z['number']):z['net'] for r,x in c.parts.items() for z in x['pins']};assert found==expected,[(k,v,found.get(k)) for k,v in expected.items() if found.get(k)!=v]
 assert len(found)==sum(len(x['pins']) for x in c.parts.values())
 # Netlist file is a separate export: verify its actual nodes too.
 netroot=parse((p/'circuit.net').read_text());nn={child(x,'name')[1]:sorted((child(n,'ref')[1],child(n,'pin')[1]) for n in children(x,'node')) for x in children(child(netroot,'nets'),'net')};assert nn=={k:sorted(v) for k,v in c.nets().items()}
 assert len(c.parts['U1']['pins'])==25
 assert len(set(c.net('U1',n) for n in (10,12,14,16)))==4
 assert c.net('U1',6)==c.net('U1',20)==B and all(c.net('U1',n)==G for n in (2,13,17))
 assert c.net('U1',11)=='NFB' and c.net('U1',15)=='NFA'
 # Input galvanic separation: no input-side conductor assigned a motor-domain net.
 for o in ('OC1','OC2','OC3'):
  assert c.net(o,1)==I and c.net(o,2).endswith('_K') and c.net(o,3) not in (I,c.net(o,2)) and c.net(o,4)!=I
 for ph in 'AB':
  assert all(c.net(f'RS{ph}{i}',1)=='NF'+ph and c.net(f'RS{ph}{i}',2)==G for i in (1,2,3))
 singles=[n for n,x in c.nets().items() if len(x)<2];assert not singles,singles
 return dict(components=len(c.parts),physical_pins=len(found),nets=len(nn),explicit_nc=len(nc),connected_pins=len(found)-len(nc),unconnected_named_nets=singles,sexpr_roundtrip='PASS',netlist_equality='PASS',driver_power_output_checks='PASS',input_domain_topology='PASS',shunt_topology='PASS',kicad_native_open_erc='NOT VERIFIED',physical_board='NOT VERIFIED')

if __name__=='__main__':
 src=src_circuit();new=corrected(src);report={}
 for c in (src,new):
  p=c.export();make_kicad(c,p);report[c.name]=audit(c,p)
 (P/'validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
