const $=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)],put=(s,v)=>$(s).textContent=v
const hot='#ff804f',cool='#71edf0',fmt=n=>n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
const R=([t,a,b])=>4720*b/(a-b),reduced=matchMedia('(prefers-reduced-motion:reduce)')
let probe=2,cycle=2,i=640,run,values,playing=false,ohms=false,tick=0,anim=0,last=0
const clamp=x=>Math.max(0,Math.min(1499,Math.round(x)))
for(let n=0;n<3;n++){
 const group=runs.slice(n*3,n*3+3),m=group.map(r=>r.stats[0][0])
 const b=document.createElement('button')
 b.className='specimen'
 b.innerHTML='<strong>'+group[0].name+'</strong><svg viewBox="0 0 92 34"><path stroke="currentColor" fill="none" stroke-width="1.6" d="'+m.map((x,k)=>(k?'L':'M')+(5+41*k)+' '+(17-(x-m[0])*.15)).join(' ')+'"/>'+m.map((x,k)=>'<circle fill="currentColor" cx="'+(5+41*k)+'" cy="'+(17-(x-m[0])*.15)+'" r="3"/>').join('')+'</svg><b>'+fmt(m.reduce((a,b)=>a+b)/3)+' Ω</b>'
 b.title='Low mean by cycle (Ω) · '+m.map(fmt).join(' / ')
 b.onclick=()=>{probe=n;choose()}
 $('#probes').append(b)
}
$('tbody').innerHTML=runs.map(r=>'<tr><td>'+r.name+'</td><td>'+r.cycle+'</td>'+r.stats.map(s=>'<td>'+fmt(s[0])+'</td>').join('')+'</tr>').join('')
function choose(){
 run=runs[probe*3+cycle];values=run.s.map(R)
 all('.specimen').forEach((b,j)=>b.setAttribute('aria-pressed',j===probe))
 all('#cycles button').forEach((b,j)=>b.setAttribute('aria-pressed',j===cycle))
 $('#name').innerHTML=run.name+' <span>/ Cycle 0'+run.cycle+'</span>'
 $('#summary').innerHTML=['Low mean','High mean','Return mean','Return SD'].map((label,j)=>'<div class="row">'+label+'<b>'+fmt(j===3?run.stats[2][1]:run.stats[j][0])+'</b></div>').join('')
 if(!reduced.matches)$('#field').animate([{opacity:.2,transform:'translateY(9px)'},{opacity:1,transform:'none'}],{duration:360})
 seek(i)
}
function layer(sel){
 let c=$(sel),w=c.clientWidth,h=c.clientHeight,d=Math.min(2,devicePixelRatio)
 if(c.width!==Math.round(w*d)||c.height!==Math.round(h*d)){c.width=Math.round(w*d);c.height=Math.round(h*d)}
 let g=c.getContext('2d');g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h);return [g,w,h]
}
// Orthographic projection of the measured drive envelope, with A1/A0 shaping the rim.
function sculpture(){
 const [g,w,h]=layer('#field'),narrow=w<550,span=narrow?w*.69:w*.455
 const cx=narrow?w*.5:w*.704,cy=h*(narrow?.67:.484),amp=Math.min(span*.22,narrow?66:h*.258)
 const p=i/1499,theta=anim*.00045
 g.lineWidth=1
 for(let j=0;j<=120;j++){
  let u=j/120
  g.fillStyle=j%10?'#667784':'#bdcbd0'
  g.fillRect(cx+span*(u-.5),cy+amp*1.37,1,j%10?3:8)
 }
 function ring(u,active){
  let k=clamp(u*1499),[,a,b]=run.s[k],x=cx+span*(u-.5),y=cy-span*.115*(u-.5)
  const rad=amp*(.23+a/3300),phase=theta+u*8
  g.lineWidth=active?2.5:1
  const gradient=g.createLinearGradient(x,y-rad,x,y+rad)
  gradient.addColorStop(0,active?'#fff5d1':hot);gradient.addColorStop(.46,active?'#ffebbf':'#d45432')
  gradient.addColorStop(.72,active?'#ffe1ae':'#35727b');gradient.addColorStop(1,active?'white':cool)
  g.strokeStyle=gradient;g.globalAlpha=active?1:.39+.46*Math.exp(-Math.abs(u-p)*9)+.1*Math.sin(phase)
  g.beginPath()
  for(let n=0;n<=64;n++){
   let angle=n*Math.PI/32,r=rad*(1+.046*Math.sin(3*angle+phase)+.04*Math.cos(5*angle-phase)+.4*(b/a-.5))
   g.lineTo(x+r*.39*Math.cos(angle)+.13*r*Math.sin(angle),y+r*Math.sin(angle))
  }
  g.stroke()
  if(active){g.shadowBlur=14;g.shadowColor=hot;g.stroke();g.shadowBlur=0;g.fillStyle=hot;g.fillRect(x-2,cy+amp*1.37-3,4,13)}
 }
 for(let j=0;j<=116;j++)ring(j/116,false)
 ring(p,true);g.globalAlpha=1
}
function graph(){
 const [g,w,h]=layer('#trace'),x=k=>54+(w-64)*k/1500
 let low=ohms?Math.floor(Math.min(...values)/50)*50:0,high=ohms?Math.ceil(Math.max(...values)/50)*50:3000
 const y=n=>h-28-(h-42)*(n-low)/(high-low)
 g.font='11px Consolas,monospace';g.lineWidth=1;g.fillStyle='#a5b2bc'
 for(let j=0;j<=4;j++){
  const v=low+(high-low)*j/4;g.fillText(Math.round(v),5,y(v)+4);g.fillRect(54,y(v),w-64,.25)
 }
 for(let k=0;k<=1500;k+=250){
  g.fillRect(x(k),10,.36,h-38)
  if(w>400||k%500===0)g.fillText(k/50+'s',x(k)-9,h-7)
 }
 for(let k of [0,500,1000]){g.fillStyle='#cdd5df13';g.fillRect(x(k),8,x(25)-54,h-36)}
 for(const [arr,color] of ohms?[[values,'#ffd4a8']]:[[run.s.map(r=>r[1]),hot],[run.s.map(r=>r[2]),cool]]){
  g.strokeStyle=color;g.lineWidth=ohms?1:1.9;g.beginPath()
  arr.forEach((n,k)=>g.lineTo(x(k),y(n)));g.stroke()
  g.lineTo(x(1499),h-28);g.lineTo(54,h-28);g.closePath()
  const grad=g.createLinearGradient(0,0,0,h);grad.addColorStop(0,color+'34');grad.addColorStop(1,color+'00')
  g.fillStyle=grad;g.fill()
  g.fillStyle=color;g.beginPath();g.arc(x(i),y(arr[i]),4,0,7);g.fill()
 }
 g.fillStyle='#ffffffb0';g.fillRect(x(i),6,1,h-30)
}
function seek(k){
 i=clamp(k);tick=i
 const [t,a,b]=run.s[i],phase=Math.floor(i/500)
 put('#ohm',fmt(values[i]));put('#a',a);put('#b',b);put('#time',(t/1e6).toFixed(2)+' s')
 $('input').value=i;put('#pair','Pair '+(i+1)+' / 1500')
 put('#dac','DAC '+(phase===1?3200:1200));put('#mean',i%500<25?'Excluded from mean':'Phase μ '+fmt(run.stats[phase][0])+' Ω')
 all('.bands button').forEach((b,j)=>b.classList.toggle('on',j===phase))
 graph();sculpture()
}
function play(v){
 playing=v;if(v&&i===1499)seek(0)
 put('#play',v?'Ⅱ':'▶');$('#play').setAttribute('aria-label',v?'Pause':'Play')
}
function frame(t){
 let dt=last?t-last:0
 if(dt>=32||!last){
  last=t
  if(!reduced.matches&&!document.hidden)anim+=dt
  if(playing&&!document.hidden){
   const next=tick+dt/20*Number($('select').value)
   seek(Math.floor(next));tick=next;if(i===1499)play(false)
  }else if(!reduced.matches&&!document.hidden)sculpture()
 }
 requestAnimationFrame(frame)
}
document.addEventListener('visibilitychange',()=>last=0)
$('#play').onclick=()=>play(!playing);$('#restart').onclick=()=>{seek(0);play(true)}
$('input').oninput=e=>{play(false);seek(+e.target.value)}
all('#cycles button').forEach((b,j)=>b.onclick=()=>{cycle=j;choose()})
all('.bands button').forEach((b,j)=>b.onclick=()=>seek(500*j))
for(const id of ['#counts','#res'])$(id).onclick=()=>{ohms=id==='#res';$('#res').setAttribute('aria-pressed',ohms);$('#counts').setAttribute('aria-pressed',!ohms);graph()}
$('#trace').onclick=e=>{play(false);seek((e.offsetX-54)/($('#trace').clientWidth-64)*1500)}
$('#trace').onkeydown=e=>{if(['ArrowRight','ArrowLeft'].includes(e.key)){e.preventDefault();play(false);seek(i+(e.key==='ArrowRight'?1:-1))}}
$('#expand').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()
$('#details').onclick=()=>{play(false);$('dialog').showModal()};$('#close').onclick=()=>$('dialog').close()
$('#csv').onclick=()=>{
 const lines=run.s.map(([t,a,b],k)=>['Stage3A-recorded',run.name,run.cycle,k,t,[1200,3200,1200][Math.floor(k/500)],a,b,values[k].toFixed(5),k%500>=25].join(','))
 lines.unshift('source,bench_sensor,bench_cycle,index,timestamp_us,dac_code,A0,A1,ohms,in_phase_mean')
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv'}));a.download=run.name+'-C'+run.cycle+'-derived.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
window.onresize=()=>{graph();sculpture()};choose();requestAnimationFrame(frame)
