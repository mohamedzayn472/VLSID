"""Run Blender on hardware/R22/ThermoSeal-R22.blend with -b and -P mesh.py."""
import bpy,base64,struct,json
from pathlib import Path
from mathutils import Vector
from collections import defaultdict
here=Path(__file__).resolve().parent
pack=defaultdict(bytearray)
scene=bpy.context.scene
for o in list(scene.objects):
 if o.type!='MESH' or o.name.startswith('Plane'): continue
 n=o.name
 group=o.users_collection[0].name[:2]
 if 'route' in n and not n.startswith('USB') or n.startswith('Probe'): layer=3
 elif group=='04': layer=1
 elif group=='02' and not n.startswith(('NTC','Stand tape','Bank tape','Foam','Sensor pad','Radio pad')): layer=2
 else: layer=0
 mat=o.active_material.name[:6]
 buf=pack[layer,mat]
 mesh=o.data
 mesh.calc_loop_triangles()
 coords=[]
 for v in mesh.vertices:
  x,y,z=o.matrix_world @ v.co
  coords.append(struct.pack('<hhh',round((x-113)*100),round(z*100),round((46-y)*100)))
 for tri in mesh.loop_triangles:
  for idx in tri.vertices:buf.extend(coords[idx])
 o.hide_render=layer==3
 o.location.z+=[0,138,71,0][layer]
(here/'mesh.json').write_text(json.dumps([[k,m,base64.b64encode(v).decode()] for (k,m),v in sorted(pack.items())]))
cam=scene.camera
cam.location=(315,-324,301)
cam.rotation_euler=(Vector((112,46,105))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.ortho_scale=406
scene.render.filepath=str(here/'r22/Exploded.png')
bpy.ops.render.render(write_still=True)
