import * as T from './node_modules/three/build/three.module.js'
import {RoomEnvironment} from './node_modules/three/examples/jsm/environments/RoomEnvironment.js'
import parts from './mesh.json'
const el=id=>document.getElementById(id),panel=el('viewport'),canvas=el('field'),ambient=el('atmos')
const pref=matchMedia('(prefers-reduced-motion:reduce)')
let leads,inView=true;new IntersectionObserver(([entry])=>{inView=entry.isIntersecting;dirty=true}).observe(panel);let tour=false,startTour=0,slow=false
let motion=!pref.matches,scene,camera,renderer,root,lid,board,point,halo,mode=0,open=0,explode=0,spin=0,tilt=0,drag=null,stamp=0,t=0,dirty=true,drive=.6
function init(){
 renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:'high-performance'})
 const gl=renderer.getContext(),dbg=gl.getExtension('WEBGL_debug_renderer_info')
 slow=!!(dbg&&/swiftshader|llvmpipe/i.test(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL)))
 renderer.setPixelRatio(Math.min(devicePixelRatio,1.65))
 renderer.toneMapping=T.ACESFilmicToneMapping
 renderer.toneMappingExposure=1.16
 renderer.shadowMap.enabled=!slow
 renderer.shadowMap.type=T.PCFSoftShadowMap
 scene=new T.Scene();camera=new T.OrthographicCamera(-200,200,150,-150,1,2000)
 const env=new T.PMREMGenerator(renderer)
 scene.environment=env.fromScene(new RoomEnvironment(),.04).texture
 scene.environmentIntensity=.62;env.dispose()
 root=new T.Group();lid=new T.Group();board=new T.Group()
 root.add(lid,board);scene.add(root)
 leads=new T.Group();root.add(leads)
 for(const [kind,mat,raw] of parts){
  const bin=Uint8Array.from(atob(raw),c=>c.charCodeAt(0)),coords=Float32Array.from(new Int16Array(bin.buffer),x=>x/100)
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.BufferAttribute(coords,3));geo.computeVertexNormals()
  const metal=mat==='AAB7BC'
  const paint=new T.MeshStandardMaterial({color:'#'+mat,roughness:metal?.34:.51,metalness:metal?.65:.09,side:T.DoubleSide})
  const mesh=new T.Mesh(geo,paint)
  mesh.castShadow=mesh.receiveShadow=true
  ;[root,lid,board,leads][kind].add(mesh)
 }
 function light(color,intensity,x,y,z){
  const l=new T.DirectionalLight(color,intensity);l.position.set(x,y,z);scene.add(l);return l
 }
 const key=light(0xfff2da,2.4,-190,340,200)
 key.castShadow=true
 Object.assign(key.shadow.camera,{left:-230,right:230,top:250,bottom:-220,near:1,far:1000})
 key.shadow.mapSize.set(768,768);key.shadow.normalBias=.42;key.shadow.bias=-.00025
 light(0x62ccff,3.7,100,120,-260);light(0xff702d,1.2,240,50,95)
 scene.add(new T.HemisphereLight(0xcbeeff,0x344863,.6))
 const texture=document.createElement('canvas');texture.width=texture.height=128
 const g=texture.getContext('2d'),grad=g.createRadialGradient(64,64,0,64,64,64)
 grad.addColorStop(0,'#fff');grad.addColorStop(.16,'#ffb577cc');grad.addColorStop(.42,'#ff52084f');grad.addColorStop(1,'#ff360000')
 g.fillStyle=grad;g.fillRect(0,0,128,128)
 halo=new T.Sprite(new T.SpriteMaterial({map:new T.CanvasTexture(texture),blending:T.AdditiveBlending,depthWrite:false}))
 halo.position.set(-73,36,66);root.add(halo)
 point=new T.PointLight(0xff611f,100,50,1.6);point.position.set(-73,41,66);root.add(point)

}
let zoom=1,px=0,py=0,pan=false,poseTime=0
const fingers=new Map()
function clampPan(){
 const w=panel.clientWidth,h=panel.clientHeight
 const limit=(x,size)=>Math.max(-size*(zoom-1)*.5,Math.min(size*(zoom-1)*.5,x))
 px=zoom>1?limit(px,w):0;py=zoom>1?limit(py,h):0
 el('still').style.transform='translate('+px+'px,'+py+'px) scale('+zoom+')'
 dirty=true
}
function setZoom(z,x=0,y=0){
 const old=zoom;zoom=Math.min(4,Math.max(.6,Math.round(z*100)/100))
 px=x+(px-x)*zoom/old;py=y+(py-y)*zoom/old
 if(zoom<=1)pan=false
 el('pan').disabled=zoom<=1
 el('pan').setAttribute('aria-pressed',pan)
 el('plus').disabled=zoom===4;el('minus').disabled=zoom===.6
 el('scale').textContent=Math.round(100*zoom)+'%'
 el('hint').textContent=!renderer?'CAD stills · WebGL unavailable':pan?'Drag to pan':zoom>1?'Shift + drag to pan':'Drag to rotate'
 clampPan()
}
function adjust(z,x,y){stopTour();setZoom(z,x,y)}
el('minus').onclick=()=>adjust(zoom-.25)
el('plus').onclick=()=>adjust(zoom+.25)
el('scale').onclick=()=>adjust(1)
el('pan').onclick=()=>{pan=!pan;adjust(zoom)}
panel.onwheel=e=>{
 if(e.ctrlKey||e.metaKey)return
 e.preventDefault()
 const r=panel.getBoundingClientRect()
 adjust(zoom*Math.exp(-Math.sign(e.deltaY)*.13),e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2)
}
panel.ondblclick=()=>adjust(zoom===1?2:1)
function pair(){
 const [a,b]=[...fingers.values()]
 return [(a[0]+b[0])/2,(a[1]+b[1])/2,Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1]))]
}
panel.onpointerdown=e=>{
 if(e.button!==0)return
 stopTour();panel.setPointerCapture(e.pointerId)
 fingers.set(e.pointerId,[e.clientX,e.clientY])
}
panel.onpointermove=e=>{
 if(!fingers.has(e.pointerId))return
 const [x,y]=fingers.get(e.pointerId),before=fingers.size===2?pair():null
 fingers.set(e.pointerId,[e.clientX,e.clientY])
 const dx=e.clientX-x,dy=e.clientY-y
 if(before){
  const [cx,cy,d]=pair(),r=panel.getBoundingClientRect()
  px+=cx-before[0];py+=cy-before[1]
  setZoom(zoom*d/before[2],cx-r.left-r.width/2,cy-r.top-r.height/2)
 }else if(pan||e.shiftKey||!renderer){px+=dx;py+=dy;clampPan()}
 else{spin-=dx*.009;tilt=Math.max(-.28,Math.min(.34,tilt+dy*.006));dirty=true}
}
panel.onlostpointercapture=e=>fingers.delete(e.pointerId)
panel.onkeydown=e=>{
 if(e.key==='+'||e.key==='=')adjust(zoom+.25)
 else if(e.key==='-')adjust(zoom-.25)
 else if(e.key==='0')adjust(1)
 else if(e.key.startsWith('Arrow')){
  e.preventDefault();stopTour()
  const dx=(e.key==='ArrowLeft')-(e.key==='ArrowRight'),dy=(e.key==='ArrowUp')-(e.key==='ArrowDown')
  if(pan||e.shiftKey||!renderer){px+=dx*24;py+=dy*24;clampPan()}
  else{spin-=dx*.18;tilt=Math.max(-.28,Math.min(.34,tilt+dy*.1));dirty=true}
 }
}

function size(){
 clampPan()
 const w=panel.clientWidth,h=panel.clientHeight
 if(renderer)renderer.setSize(w,h,false)
 el('leaders').width=w*2;el('leaders').height=h*2
 const d=Math.min(devicePixelRatio,1.5)
 ambient.width=ambient.clientWidth*d;ambient.height=ambient.clientHeight*d;dirty=true
}
const dust=Array.from({length:92},(_,k)=>[(k*.6180339)%1,(k*.41421356)%1,.3+k%6*.13])
function backdrop(){
 const g=ambient.getContext('2d'),w=ambient.clientWidth,h=ambient.clientHeight,d=ambient.width/w
 g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h)
 const box=panel.getBoundingClientRect(),base=ambient.getBoundingClientRect()
 const x=box.left-base.left+box.width/2,y=box.top-base.top+box.height*.665
 const rad=Math.min(box.width*.46,box.height*.82)
 const fog=g.createRadialGradient(x+Math.sin(t*.21)*rad*.42,y-rad*.5,0,x,y,rad*1.9)
 fog.addColorStop(0,'#89adbd47');fog.addColorStop(.56,'#8bafb515');fog.addColorStop(1,'#07141d00')
 g.fillStyle=fog;g.fillRect(0,0,w,h)
 // Thermal contour field. The flow is decorative, not a temperature scale.
 const field=g.createLinearGradient(x-rad,y,x+rad,y)
 field.addColorStop(0,'#ff7032');field.addColorStop(.48,'#ffc198');field.addColorStop(1,'#95ccc8')
 g.save();g.strokeStyle=field
 for(let n=0;n<29;n++){
  g.beginPath()
  for(let j=-75;j<=75;j++){
   const u=j/50,phase=u*4.4+t*.62+n*.12
   const v=Math.exp(-u*u*.92)*Math.sin(phase)*(.09+.065*drive)+.038*Math.sin(phase*2.14-t*.55)
   g.lineTo(x+u*rad,y+rad*(v-.61+n*.024+.08*Math.sin(u*3-t*.4+n*.05)))
  }
  g.globalAlpha=.036+.087*Math.pow(Math.cos(n*.22-t*.48),8);g.lineWidth=n%7? .85:1.6;g.stroke()
 }
 g.restore()
 for(const [a,b,v] of dust){
  g.fillStyle='rgba(153,211,224,'+(.12+.26*v*(.5+.5*Math.sin(t*.68+12*a)))+')'
  g.fillRect((a*w+t*v*5)%w,((b+1)*h-t*v*2%h)%h,1.4*v,1.4*v)
 }
 g.save();g.translate(x,y);g.scale(1,.34)
 for(let k=-22;k<=22;k++){
  const pos=(k+(t*.14)%1)*rad/6
  g.strokeStyle='rgba(99,166,185,'+Math.max(0,.070-Math.abs(k)*.006)+')';g.lineWidth=1
  g.beginPath();g.moveTo(-w,pos);g.lineTo(w,pos);g.stroke()
  g.beginPath();g.moveTo(k*rad/6,-rad*1.65);g.lineTo(k*rad/5,rad*1.9);g.stroke()
 }
 const shadow=g.createRadialGradient(0,0,0,0,0,rad)
 shadow.addColorStop(0,'#000d');shadow.addColorStop(.62,'#01080cbb');shadow.addColorStop(1,'#0000')
 g.fillStyle=shadow;g.fillRect(-rad,-rad,2*rad,2*rad)
 function arc(r,a,b,color,width){g.beginPath();g.arc(0,0,r,a,b);g.strokeStyle=color;g.lineWidth=width;g.stroke()}
 arc(rad,0,7,'#dce6e553',1.8);arc(rad*.94,0,7,'#a7c3c322',1.4)
 for(let j=0;j<144;j++){
  const angle=j*Math.PI/72+t*.025
  arc(rad*1.035,angle,angle+.005,j%6?'#a9babe60':'#c2dddba6',j%6?5:14)
 }
 for(let j=0;j<3;j++)arc(rad,t*.092+2.094*j,t*.092+2.094*j+.39,j===0?'#ff7a3e':'#a0cdc9',4.7)
 for(let j=0;j<2;j++){
  let phase=(t*.28+j*.5)%1
  g.globalAlpha=(1-phase)*.18;arc(rad*(.8+phase*.48),0,7,j?'#ff8545':'#56e8ef',2)
 }
 g.restore()
}
function render(){
 backdrop()
 if(!renderer)return
 const w=panel.clientWidth,h=panel.clientHeight
 const f=Math.max(256+explode*104,(320+explode*46)*h/w)
 camera.zoom=zoom;camera.setViewOffset(w,h,-px,-py,w,h)
 camera.left=-f*w/h/2;camera.right=-camera.left;camera.top=f/2;camera.bottom=-f/2;camera.updateProjectionMatrix()
 if(zoom===1)poseTime=t
 const az=.48+spin+.102*Math.sin(poseTime*.29),elev=.654+tilt+.29*open-.49*explode+.023*Math.sin(poseTime*.47)
 const center=36+explode*70
 camera.position.set(600*Math.sin(az)*Math.cos(elev),center+600*Math.sin(elev),600*Math.cos(az)*Math.cos(elev));camera.lookAt(0,center,0)
 const lift=open*(1-explode)
 lid.position.set(0,explode*138+lift*105,-lift*330)
 lid.visible=lift<.98
 board.position.y=explode*71
 leads.visible=open<.05
 root.position.y=1.7*Math.sin(t*1.15)
 halo.scale.setScalar(15+drive*21+2*Math.sin(2*t));point.intensity=60+drive*180
 renderer.render(scene,camera)
 const ov=el('leaders'),g=ov.getContext('2d'),d=ov.width/w
 g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h)
 if(zoom>1.3||w<488||Math.abs(spin)>.67||Math.abs(tilt)>.24||Math.abs(open-Math.round(open))>.025||Math.abs(explode-Math.round(explode))>.025)return
 function leader(pos,txt,right,top,accent){
  const v=new T.Vector3(...pos).project(camera),u=w*(1+v.x)/2,y=h*(1-v.y)/2
  const bx=right?w*.97:w*.032,by=h*top,length=txt.length*7.6
  if(y<35||y>h-32||Math.abs(u-bx)<length+22)return
  const corner=bx+(right?-1:1)*length
  g.font='12px Consolas,monospace';g.textAlign=right?'right':'left'
  g.fillStyle=accent;g.fillText(txt,bx,by-6)
  g.beginPath();g.arc(u,y,3,0,7);g.fill()
  g.beginPath();g.moveTo(bx,by);g.lineTo(corner,by);g.lineTo(u,y);g.strokeStyle=accent+'99';g.lineWidth=1;g.stroke()
 }
 if(!mode){leader([-73,36,66],'NTC BEAD',false,.67,'#ff9861');leader([9,67,21],'SFM-27',true,.35,'#9beaf4')}
 if(mode===1){leader([-52,34,-60],'HS4001',false,.48,'#ff9861');leader([19,36,-42],'RA6E2',true,.31,'#9beaf4')}
 if(mode===2){leader([-58,106,-23],'DA16600',false,.50,'#ff9861');leader([15,23,7],'POWER BANK',true,.32,'#9beaf4')}
}
function draw(ts){
 if(inView&&!document.hidden&&(dirty||motion)&&(!stamp||ts-stamp>=31)){
  const dt=Math.min(300,ts-stamp)*.001;stamp=ts
  if(motion)t+=dt
  if(tour){
    const idx=[0,1,2,0][Math.min(3,Math.floor((t-startTour)/3.5))]
    if(idx!==mode)setMode(idx)
    if(t-startTour>12)stopTour()
  }
  const target=mode===0?0:1,split=mode===2?1:0
  const k=motion?1-Math.exp(-dt*5.8):1
  open+=(target-open)*k;explode+=(split-explode)*k
  if(Math.abs(open-target)<.002)open=target
  if(Math.abs(explode-split)<.002)explode=split
  dirty=false;render()
 }
 requestAnimationFrame(draw)
}
const tabs=[...document.querySelectorAll('#views button')]
function setMode(j){
 mode=j;spin=tilt=0;setZoom(1);dirty=true
 tabs.forEach((b,k)=>b.setAttribute('aria-pressed',j===k))
 el('annotation').textContent=['NTC highlight follows measured drive','Direct PMOD connections','Power bank, stands, boards and deck'][j]
 if(!renderer)el('still').src=window.frames3d[j]
}
function stopTour(){tour=false;el('tour').textContent='▷　Tour'}
el('tour').onclick=()=>{
 if(tour){stopTour();return}
 setMotion(true);setMode(0);startTour=t;tour=true;el('tour').textContent='■　Stop'
}
tabs.forEach((b,j)=>b.onclick=()=>{stopTour();setMode(j)})
el('zero').onclick=()=>{stopTour();setMode(mode)}
function setMotion(v){motion=v;document.body.classList.toggle('still',!v);if(!motion)stopTour();dirty=true;el('motion').setAttribute('aria-pressed',v);el('motion').textContent=v?'Motion on':'Motion off'}
el('motion').onclick=()=>setMotion(!motion)
pref.onchange=()=>setMotion(!pref.matches)
setMotion(motion)
try{init()}catch(error){
 console.warn(error);renderer=null;canvas.hidden=true;el('still').hidden=false;el('zero').hidden=false
 el('hint').textContent='CAD stills · WebGL unavailable'
}
window.setDrive=value=>{if(value/3200!==drive){drive=value/3200;dirty=true}}
setMode(0);size();new ResizeObserver(size).observe(panel);requestAnimationFrame(draw)
