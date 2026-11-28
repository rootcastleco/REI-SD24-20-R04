from pathlib import Path
import json,html,collections
R=Path(__file__).resolve().parent;s=json.loads((R/'routing.json').read_text());A=R/'assets';A.mkdir(exist_ok=True);W,H=s['board_mm'];q=lambda z:html.escape(str(z));f=lambda n:f'{n:.4f}'.rstrip('0').rstrip('.') or '0'
# Native geometry-derived SVG, not a product photograph; grouped by width to keep assets compact.
for name,ls in [('pcb-layout',[0,1]),('pcb-front',[0]),('pcb-back',[1])]:
 out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 925" role="img" aria-labelledby="title desc">','<title id="title">REI SD24-20 R04 optimized PCB</title><desc id="desc">Exact routed geometry preview. Engineering draft, not for fabrication.</desc>','<rect width="1200" height="925" fill="#0a1015"/>','<rect x="36" y="30" width="7" height="66" fill="#0E3D8A"/>','<text x="57" y="52" fill="#b6c0cc" font-family="sans-serif" font-size="16" letter-spacing="3">ROOTCASTLE ENGINEERING &amp; INNOVATION</text>','<text x="57" y="90" fill="#fff" font-family="sans-serif" font-size="35" font-weight="bold">REI SD24-20 / R04 OPT</text>',f'<text x="1164" y="52" text-anchor="end" fill="#d7e0e8" font-family="monospace" font-size="16">120 × 85 mm</text><text x="1164" y="82" text-anchor="end" fill="#a8c1b1" font-family="monospace" font-size="14">44 NETS / 58 VIAS</text>', '<g transform="translate(45 125) scale(9.25)">','<rect width="120" height="85" rx="0.2" fill="#152922" stroke="#9ab1a5" stroke-width=".12"/>']
 for l in ls:
  groups=collections.defaultdict(list)
  for t in s['tracks']:
   if t['layer']==l:groups[t['width']].append('M'+','.join(map(f,t['a']))+'L'+','.join(map(f,t['b'])))
  for w,d in sorted(groups.items()):out.append(f'<path d="{" ".join(d)}" fill="none" stroke="{("#ee6659","#42b9b5")[l]}" stroke-opacity=".88" stroke-width="{f(w)}" stroke-linecap="round" stroke-linejoin="round"/>')
 for p in s['pads']:
  if not set(ls)&set(p['layers']):continue
  x,y,w,h=p['x'],p['y'],p['w'],p['h']
  if p['kind']=='th':out.extend([f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(w/2)}" fill="#dcb66b"/>',f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(p["drill"]/2)}" fill="#0a1015"/>'])
  else:out.append(f'<rect x="{f(x-w/2)}" y="{f(y-h/2)}" width="{f(w)}" height="{f(h)}" fill="#dcb66b"/>')
 for v in s['vias']:
  x,y=v['at'];out.extend([f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(v["size"]/2)}" fill="#dcb66b"/>',f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(v["drill"]/2)}" fill="#0a1015"/>'])
 for x,y in s['mounting_holes']:out.append(f'<circle cx="{x}" cy="{y}" r="1.6" fill="#0a1015" stroke="#93a39a" stroke-width=".12"/>')
 for ref,p in s['parts'].items():
  x,y=p['x'],p['y'];w,h=p['body'];out.append(f'<rect x="{f(x-w/2)}" y="{f(y-h/2)}" width="{f(w)}" height="{f(h)}" fill="none" stroke="#b4c5b9" stroke-width=".07" stroke-dasharray=".35 .22"/><text x="{f(x)}" y="{f(y-h/2-.28)}" font-size=".9" fill="#eff5ef" font-family="sans-serif" text-anchor="middle">{q(ref)}</text>')
 out+=['</g>', '<rect x="45" y="898" width="16" height="4" fill="#ee6659"/><text x="68" y="905" fill="#cad4da" font-family="sans-serif" font-size="13">F.Cu</text><rect x="136" y="898" width="16" height="4" fill="#42b9b5"/><text x="159" y="905" fill="#cad4da" font-family="sans-serif" font-size="13">B.Cu</text><text x="1164" y="905" text-anchor="end" fill="#ffbd79" font-family="monospace" font-size="13">ENGINEERING DRAFT / NOT FOR FABRICATION</text>','</svg>'];(A/(name+'.svg')).write_text('\n'.join(out)+'\n')
