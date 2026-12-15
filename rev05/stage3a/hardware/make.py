"""Rebuild Rev05 from the original watertight print meshes. All distances in mm."""
from pathlib import Path
import trimesh as tr,shutil
from string import ascii_uppercase as letters
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parent
src=root.parents[2]/'thermoseal/exhibit/Rev04/Print-mm'
out=root/'Print-mm'
out.mkdir(exist_ok=True)
def box(x,y,z,w,d,h):
    return tr.creation.box([w,d,h]).apply_translation([x+w/2,y+d/2,z+h/2])
def post(x,y,r,h,z):
    return tr.creation.cylinder(radius=r,height=h,sections=48).apply_translation([x,y,z+h/2])
def export(m,name):
    m.export(out/name)
    part=tr.load(out/name)
    assert part.is_volume and len(part.split())==1
    print(name,part.extents.round(2),round(part.volume/1000,1),'cm3')
base=tr.load(src/'01-Chassis.stl')
holes=[(x,y) for x in (4,66) for y in (4,46)]
for x,y in holes:
    base=base.union(post(x+14,88-y,3.8,9.2,2.8))
    base=base.difference(post(x+14,88-y,1.23,9.5,3.5))
# Three slotted cable tie bridges along analog harness and ambient module.
for x,y in [(38,28),(58,103),(81,138)]:
    base=base.union(box(x,y,2.8,12,5,6).difference(box(x+2,y-1,4,8,7,3)))
# Widen rear portion of existing USB cutout down to 9 mm.
base=base.difference(box(197,120,9,6,40,24))
# Detachable buffer mounting deck, right of the perfboard.
for x in (94,124):
    for y in (45,83):
        base=base.union(post(x,y,3.75,7.2,2.8)).difference(post(x,y,1.23,8,3.6))
deck=box(0,0,0,38,46,2.4)
for x in (4,34):
    for y in (4,42): deck=deck.difference(post(x,y,1.65,5,-1))
for x in (4,31):
    for y in (10,27): deck=deck.difference(box(x,y,-1,3,9,5))
export(deck,'06-Buffer-deck.stl')
export(base,'01-Chassis.stl')
lid=tr.load(src/'02-Lid-face-down.stl')
lid=lid.union(box(22,108,0,27,14,5))
# Face-down print, rotate 180 degrees around X for installation.
for x in range(16,77,6):
    lid=lid.difference(box(x,24,-1,3,34,8))
lid=lid.difference(box(113,30,-1,60,28,8))

# Through slots permit sight of the test loops. Probe only with lid removed.
for col in [7,12,17]:
    lid=lid.difference(post(14+3.25+2.54*col,89+3.41+2.54*12,3.15,7,-1))
export(lid,'02-Lid-face-down.stl')
for f in src.glob('0[345]*.stl'): shutil.copy(f,out/f.name)
# Component view, A1 top left. Point-to-point insulated wiring.
nets={
 'P014 DA0':('#b0670c',['X5','Q4']),
 'A0 drive':('#c43a32',['X7','Q6','O9','R13']),
 'A1 node':('#007c77',['X9','M13','K9','D10']),
 'GND':('#23364c',['Q8','X11','H13','D12'])}
parts=[('J1',['X5','X7','X9','X11']),('BUF',['Q4','Q6','Q8']),('4720',['K9','O9']),
 ('NTC',['D10','D12']),('G',['H13']),('A1',['M13']),('A0',['R13'])]
assert len(set(sum((v[1] for v in nets.values()),[])))==sum(len(p) for _,p in parts)
assert set(sum((v[1] for v in nets.values()),[]))==set(sum((p for _,p in parts),[]))
for mirror in (False,True):
    def X(x):return 70-x if mirror else x
    def xy(p):return X(3.25+2.54*letters.index(p[0])),3.41+2.54*(int(p[1:])-1)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="94mm" height="85mm" viewBox="-12 -12 94 85"><rect x="-12" y="-12" width="94" height="85" fill="white"/><g font-family="Arial" font-size="1.7" text-anchor="middle" fill="#17304a">']
    def label(x,y,t,size=1.7):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{t}</text>')
    def line(x,y,a,b,c,w):
        svg.append(f'<path d="M{x},{y} L{a},{b}" stroke="{c}" stroke-width="{w}"/>')
    label(35,-7,'H017  /  STAGE 3A  /  '+('SOLDER SIDE · MIRRORED' if mirror else 'COMPONENT SIDE · REV05'),3)
    svg.append('<rect width="70" height="50" fill="#f1f6f7" stroke="#284357" stroke-width=".3"/>')
    for x,y in holes:
        svg.append(f'<circle cx="{X(x)}" cy="{y}" r="1.6" stroke="#435367" stroke-width=".35" fill="white"/>')
    for i in letters:
        label(xy(i+'1')[0],-1.5,i)
        for j in range(1,19):
            x,y=xy(i+str(j))
            if i=='A':label(-3,y+.5,j)
            if all((x-a)**2+(y-b)**2>10 for a,b in holes):
                svg.append(f'<circle cx="{x}" cy="{y}" r=".42" fill="#acb9c3"/>')
    if mirror:
        for color,points in nets.values():
            for a,b in zip(points,points[1:]):line(*xy(a),*xy(b),color,.52)
    else:
        for name,points in parts:
            x,y=xy(points[0]);a,b=xy(points[-1])
            line(x,y,a,b,'#afbdc9',1.85)
            label((x+a)/2,(y+b)/2-1.9 if y==b else y-1.8,name)
    for k,(title,(color,points)) in enumerate(nets.items()):
        for p in points:
            x,y=xy(p)
            svg.append(f'<circle cx="{x}" cy="{y}" r=".88" fill="{color}"/>')
        x=k%2*39+1;y=55+k//2*5
        line(x,y,x+4,y,color,.8);label(x+14,y+.6,title,2)
    line(10,66,60,66,'black',.3);label(35,70,'50 mm scale check · print at 100%')
    svg.append('</g></svg>')
    ET.fromstring(''.join(svg))
    (root/('solder.svg' if mirror else 'components.svg')).write_text(''.join(svg),encoding='utf8')
(root/'nets.csv').write_text('Net,From,To\n'+''.join(f'{n},{a},{b}\n' for n,(_,pts) in nets.items() for a,b in zip(pts,pts[1:])))
