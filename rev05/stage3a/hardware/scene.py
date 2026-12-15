"""Run with Blender in background on the original Rev04 file."""
import bpy as b,math
from pathlib import Path
from mathutils import Vector
p=Path(__file__).resolve().parent
s=b.context.scene
for other in list(b.data.scenes):
    if other!=s:b.data.scenes.remove(other)
s.name='ThermoSeal H017 • frames 1 closed, 100 service, 180 exploded'
for o in list(s.objects):
    if o.type in ('CAMERA','LIGHT') or o.name.startswith(('Pipe half','Pipe support','Centre sleeve','Renesas board','Movable insulating','MCU package','Pin header','J8 position','LED1 position','USB plug','MF52','Sensor strain','Board label','Board dimensions','Ground','Floor','Studio')): continue
    b.data.objects.remove(o,do_unlink=True)
def mat(name,color):
    m=b.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
    m.node_tree.nodes.get('Principled BSDF').inputs[0].default_value=m.diffuse_color
    return m
ink=mat('Midnight',(.022,.055,.105));white=mat('Ivory',(.8,.86,.88));orange=mat('Orange',(.98,.23,.035))
green=mat('Solder mask',(.015,.235,.18));gold=mat('ENIG',(.89,.54,.19));black=mat('Package',(.013,.018,.028))
def finish(o,name,m):
    o.name=name;o.data.materials.append(m);return o
def box(name,loc,size,m):
    b.ops.mesh.primitive_cube_add(size=1,location=loc);o=b.context.object;o.dimensions=size
    b.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mod=o.modifiers.new('Edge','BEVEL');mod.width=min(.6,min(size)*.15);mod.segments=3
    return finish(o,name,m)
def label(text,x,y,z,size,m):
    b.ops.object.text_add(location=(x,y,z));o=b.context.object;o.data.body=text;o.data.size=size
    o.data.align_x='CENTER';o.data.align_y='CENTER';o.data.extrude=.05
    return finish(o,text,m)
def part(i,loc,m):
    b.ops.wm.stl_import(filepath=str(next((p/'Print-mm').glob(i+'*.stl'))))
    o=b.context.object;o.location=loc;o.data.materials.append(m);return o
base=part('01',(-10.5,15,0),ink)
lid=part('02',(-10.5,192,58),ink);lid.rotation_euler.x=math.pi
top=[lid,label('ThermoSeal',85,101,58.15,17,white),label('H017    /    STAGE 3A    /    REV 05',85,86,58.15,4.3,orange),
    label('AMBIENT',35,128,58.1,3.6,white),label('STATUS',132,129,58.1,3.6,white),box('Stripe',(85,114,58.1),(92,1.3,.2),orange)]
for x,t in [(24.53,'GND'),(37.23,'A1'),(49.93,'A0')]:
    top.append(label(t,x,62.5,58.2,3.6,orange))
for o in top:
    initial=o.location.copy()
    for frame,offset in [(1,(0,0,0)),(35,(0,0,0)),(65,(0,0,58)),(100,(0,245,80)),(130,(0,245,80)),(180,(0,88,130)),(215,(0,88,130)),(255,(0,0,58)),(285,(0,0,0))]:
        o.location=initial+Vector(offset);o.keyframe_insert(data_path='location',frame=frame)
before=set(s.objects)
box('70 × 50 mm perfboard',(38.5,78,12.8),(70,50,1.6),green)
# Linked pad geometry.
b.ops.mesh.primitive_cylinder_add(vertices=10,radius=.78,depth=.1)
pad=finish(b.context.object,'Pad',gold)
for i in range(26):
    for j in range(18):
        if i in (0,1,24,25) and j in (0,1,16,17):continue
        o=pad.copy();s.collection.objects.link(o);o.location=(6.75+i*2.54,99.59-j*2.54,13.65)
b.data.objects.remove(pad,do_unlink=True)
for x in (7.5,69.5):
    for y in (57,99):
        b.ops.mesh.primitive_cylinder_add(vertices=16,radius=2.7,depth=1.8,location=(x,y,14.5));finish(b.context.object,'M3',white)
for x,y,w,d in [(65.17,81.81,4,18),(47.39,86.89,4,13),(14.37,74.19,7,10)]:
    box('Connector',(x,y,16.7),(w,d,6.2),black)
box('Series resistor',(37.23,79.27,15.5),(9,3,3),white)
label('4720',37.23,79.27,17.2,2.5,ink)
for x in (24.53,37.23,49.93):
    box('Test post',(x,69.11,16),(1.6,1.6,5),gold)
deck=part('06',(79.5,56,10),white)
label('BUFFER',98.5,79,12.6,4,ink)
box('HS4001 carrier • proxy',(35,150,12),(46,30,1.6),green)
box('HS4001',(35,152,14),(5,5,2.5),black);label('HS4001',35,142,13,4,white)
box('DA16600 carrier • proxy',(154,82,12),(55,37,1.6),green)
box('Radio',(154,86,15),(31,21,4),white);label('DA16600',154,86,17.2,5,ink)
for o in set(s.objects)-before:
    for frame,dz in [(130,0),(180,52),(215,52),(250,0)]:
        if frame==130:z=o.location.z
        o.location.z=z+dz;o.keyframe_insert(data_path='location',frame=frame)
cam=s.camera;cam.data.type='ORTHO';cam.data.clip_end=5000
for frame,scale,y,z in [(1,495,83,26),(100,495,83,26),(130,495,83,26),(180,765,138,75),(215,765,138,75),(285,495,83,26)]:
    target=Vector((90,y,z));cam.location=target+Vector((165,-420,570));cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.ortho_scale=scale;cam.data.keyframe_insert(data_path='ortho_scale',frame=frame);cam.keyframe_insert(data_path='location',frame=frame)
s.frame_start=1;s.frame_end=288;s.render.fps=24;s.render.resolution_x=1920;s.render.resolution_y=1080;s.render.resolution_percentage=100
s.render.engine='CYCLES';s.cycles.samples=10;s.cycles.use_denoising=True;s.render.image_settings.file_format='PNG'
s.frame_set(100);s.render.filepath='//frames/assembly_'
b.context.preferences.filepaths.save_version=0
b.ops.wm.save_as_mainfile(filepath=str(p/'ThermoSeal-Rev05-H017.blend'))
s.render.resolution_percentage=50;s.cycles.samples=3
for i in (100,1,180):
    s.frame_set(i);s.render.filepath=str(p.parent/'media'/f'assembly-{i}.png');b.ops.render.render(write_still=True)
