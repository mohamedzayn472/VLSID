"""Bake world-space geometry from the Rev05 design. The input scene stays read-only."""
import bpy as b,struct,json,base64,collections
from pathlib import Path
s=b.context.scene
s.frame_set(1)
pack=collections.defaultdict(bytearray)
for o in list(s.objects):
 if o.name.startswith(('01-Chassis','02-Lid','06-Buffer')):
    m=o.modifiers.new('Soft edge','BEVEL');m.width=.42;m.segments=3;m.limit_method='ANGLE'
graph=b.context.evaluated_depsgraph_get()
for o in s.objects:
 if o.type not in ('MESH','FONT'):continue
 obj=o.evaluated_get(graph)
 mesh=obj.to_mesh()
 mesh.transform(o.matrix_world)
 mesh.calc_loop_triangles()
 layer=1 if o.location.z>=57 else 0 if o.name.startswith(('Pipe','Centre','01-','Sensor','MF52','Movable')) else 2
 mat=o.active_material.name
 buf=pack[(layer,mat)]
 for tri in mesh.loop_triangles:
    for v in tri.vertices:
        x,y,z=mesh.vertices[v].co
        buf.extend(struct.pack('<hhh',round((x-90)*100),round(z*100),round((79-y)*100)))
 obj.to_mesh_clear()
out=[[a,m,base64.b64encode(buf).decode()] for (a,m),buf in pack.items()]
Path(__file__).with_name('mesh.json').write_text(json.dumps(out))
print('triangles',sum(len(x)//18 for x in pack.values()))
