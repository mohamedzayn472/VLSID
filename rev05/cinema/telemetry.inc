<div id="finalsConsole"></div><template id="consoleTemplate"><style>
*{box-sizing:border-box}body{margin:0;background:#0a1422;color:#f4f7fc;font:16px 'Segoe UI',sans-serif}main{max-width:1350px;margin:auto;padding:3vw 4vw}header,.flex,nav{display:flex;align-items:center;gap:14px;flex-wrap:wrap}header,.flex{justify-content:space-between}header{padding-bottom:22px;border-bottom:1px solid #304053}strong{font-size:25px;letter-spacing:-1px}strong i{font-style:normal;color:#ff9955}a,button,#mode{font:600 14px inherit;font-family:inherit;font-size:14px;color:white;padding:12px 16px;border:1px solid #40516a;border-radius:8px;background:#162538;text-decoration:none;cursor:pointer}a:hover,button:hover{background:#29415b}#mode{background:#ffab68;color:#182335;font-weight:750;cursor:default;text-transform:uppercase;letter-spacing:1px}h1{font-size:clamp(24px,3vw,38px);letter-spacing:-1px}small,dt,time{color:#adbed4;font-size:14px}section,article{border-radius:14px;background:#121f31;padding:22px;border:1px solid #28374a}#tiles,.pair{display:grid;gap:16px;grid-template-columns:repeat(4,1fr);margin-bottom:16px}.pair{grid-template-columns:2fr 1fr}b{display:block;font-size:clamp(24px,3.5vw,46px);letter-spacing:-1px;font-weight:600;font-variant-numeric:tabular-nums}b span{font-size:18px;color:#afc1d8}h2{font-size:18px;margin:0 0 14px}dl{margin:0}dl div,#log div{padding:11px 0;border-top:1px solid #293b50;display:flex;gap:14px;justify-content:space-between;align-items:center}dd{margin:0;text-align:right;overflow-wrap:anywhere}canvas{width:100%;height:220px}#log div{justify-content:start}#log{font-size:15px}.warn{color:#ffb374}.ok{color:#68e1cb}footer{color:#acbdd0;font-size:14px;margin:15px 0} @media(max-width:800px){#tiles{grid-template-columns:1fr 1fr}.pair{grid-template-columns:1fr}section,article{padding:14px}nav{gap:7px}#tiles,.pair{gap:10px}#mode{padding:11px}header{padding:14px 0}b span{font-size:14px;margin-left:5px}main{padding:12px}} </style>
 <style>
body{font:15px 'Segoe UI',Arial,sans-serif;background:#0a1422}main{padding:22px 3%;max-width:1510px}header{padding-bottom:16px}button,select{font:600 13px 'Segoe UI',sans-serif;background:#162538;border:1px solid #35485e;color:white;border-radius:8px;padding:9px 13px;cursor:pointer}button.on{background:#ffab68;color:#142032;border-color:#ffab68}nav{gap:6px}h1{font-size:28px;margin:16px 0}h2{margin:0;font-size:18px}small,time,dt,footer{font-size:13px;color:#adc0d7}section,article{padding:17px;margin-bottom:14px}#tiles{grid-template-columns:repeat(6,1fr);gap:10px}article,.pair section{margin:0}b{font-size:clamp(22px,2.3vw,35px);margin:7px 0}b span{font-size:14px}#lights{display:grid;grid-template-columns:repeat(9,1fr);gap:12px;border-block:1px solid #26384e;padding:14px 0;margin-bottom:14px}em{font-style:normal;font-weight:650;display:block;font-size:12px;margin-top:6px;color:#acbfd9}em:before{content:'● ';font-size:10px}.bad{color:#ff8891}.pair{grid-template-columns:1fr 1fr;gap:14px}.pair>*{min-width:0}canvas{display:block;height:225px;margin-top:10px}#c0{height:272px}.legend{display:flex;flex-wrap:wrap;gap:14px;margin-top:10px;font-size:13px}.legend span{display:flex;align-items:center;gap:6px}.legend i{width:20px;border-top:3px solid}.hint{color:#acc2da;font-size:13px;margin:9px 0 0}.bar{padding:12px 0;display:flex;align-items:center;flex-wrap:wrap;gap:9px}#message{flex:1;min-width:200px}#verdict{font-size:15px;font-weight:650}.tab{background:none;border:none;color:#a4bad3;font-size:15px;padding:10px 12px}.tab.sel{color:white;box-shadow:inset 0 -2px #ff9955;border-radius:0}dd{max-width:65%}#log{max-height:290px;overflow:auto}#log time{min-width:110px}#info{line-height:1.8}#tip{position:fixed;pointer-events:none;padding:10px;background:#09121ff5;border:1px solid #52647d;border-radius:7px;font-size:13px;white-space:pre;z-index:5}button:disabled{opacity:.5}select{max-width:100%}strong i{font-size:28px}#summary{padding:0 0 13px}[hidden]{display:none!important}
@media(max-width:1100px){#lights{grid-template-columns:repeat(5,1fr)}#tiles{grid-template-columns:repeat(3,1fr)}}@media(max-width:780px){.pair{grid-template-columns:1fr}#lights{grid-template-columns:repeat(3,1fr)}#tiles{grid-template-columns:repeat(2,1fr)}main{padding:12px}article{padding:12px}header{gap:8px}.tab{padding:9px 6px;font-size:13px}em{font-size:10px}}
</style><style>
:host{display:block;color:#edf6fc;background:#070e15;font:15px 'Segoe UI',sans-serif}
main{max-width:none;padding:16px 3.3vw 42px}header{padding:12px 0;border-color:var(--line)}
section,article{background:#0b171f;border:1px solid var(--line);border-radius:5px}article{background:linear-gradient(120deg,#10212c,#0b171f)}
button,select{background:#10202a;border:1px solid #b4e6fa28;border-radius:5px;color:#d7e9ef;font-weight:500}
button.on{background:#ff804f20;color:#ffab82;border-color:#ff804f75}
button:hover,select:hover{background:#17333e}.tab.sel{box-shadow:inset 0 -2px #71edf0;border-radius:0;color:#71edf0}
small,dt,time,footer,.hint{color:#a0b4bf}#lights small,article small,#summary,#device{font:12px Consolas,monospace;letter-spacing:.04em;text-transform:uppercase}
#summary{line-height:1.8}#lights{border-color:var(--line)}#lights em{font:600 12px Consolas,monospace}h1{font-size:24px}#tiles article:first-child b{color:#ff985e}#tiles article:nth-child(5) b,.ok{color:#71edf0}b span{margin-left:5px}#tip{z-index:200}
@media(max-width:700px){#lights small,article small{font-size:10px}#lights em{font-size:10px}main{padding:12px}#summary{font-size:11px}}

:host{background:radial-gradient(ellipse 70% 430px at 75% 0,#10334586,transparent),linear-gradient(160deg,#08141e,#060d14 60%);font-variant-numeric:tabular-nums}
header{gap:12px}#device{color:#b9d3df}#lights{padding-block:18px}
#tiles article,section{border-radius:12px;box-shadow:0 12px 30px #0002}
section{background:linear-gradient(140deg,#0e202beb,#09141de8 68%)}
#tiles article{position:relative;overflow:hidden;background:linear-gradient(125deg,#132938,#0c1923);transition:transform .2s,border-color .2s}
#tiles article:first-child{background:linear-gradient(120deg,#322321,#111c25);border-color:#ff975245}
#tiles article:nth-child(5){background:linear-gradient(120deg,#0c3038,#101e29);border-color:#6ef7f339}
#tiles article:hover{transform:translateY(-3px);border-color:#70dcdf75}
#tiles b{letter-spacing:-.035em}#tiles b span{letter-spacing:0}
#live.on{background:#73ede917;border-color:#73ede98c;color:#79efec}
button:focus-visible,select:focus-visible{outline:2px solid #86fbff;outline-offset:3px}
@keyframes reveal{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@media(prefers-reduced-motion:no-preference){[id^=pan]:not([hidden]){animation:reveal .32s ease-out}}
:host-context(.still) *{animation:none!important;transition:none!important;transform:none!important}
@media(prefers-reduced-motion:reduce){*{transition:none!important}#tiles article:hover{transform:none}}

:host{background:linear-gradient(155deg,#191e22 0,#101316 38%,#0f1113);font-family:var(--sans);color:#f2f2ee}
button,select,h1,h2,#tiles b,#verdict,.tab{font-family:var(--sans);font-variant-numeric:tabular-nums}
button,select{background:#20252a;color:#e3e6e8;border-color:#ffffff25;font-weight:500}
button:hover,select:hover{background:#33393f}
h1{font-size:clamp(25px,2.2vw,38px);font-weight:520;letter-spacing:-.055em;margin:22px 0}
h2{font-size:18px;font-weight:560;letter-spacing:-.035em}
section,#tiles article{background:linear-gradient(142deg,#1b2024,#15191d);border-radius:9px;box-shadow:none}
#tiles article:first-child{background:linear-gradient(120deg,#34251f,#1c1c1c);border-color:#ff97523b}
#tiles article:nth-child(5){background:linear-gradient(120deg,#1b302f,#171e20);border-color:#a8d7cf3b}
#tiles b{font-size:clamp(23px,2.25vw,42px);font-weight:500;letter-spacing:-.055em}
#tiles b span{font-size:14px;font-weight:450;color:#b4bdc4}
small,dt,time,footer,.hint{color:#b7bfc6}
#lights em,#lights small,article small{font-size:11px}
#tiles article:nth-child(5) b,.ok,.tab.sel{color:#9edfd9}
.tab.sel{box-shadow:inset 0 -2px #9edfd9}
#summary{letter-spacing:.02em;margin-block:6px}
@media(max-width:700px){#lights small,#lights em,article small{font-size:10px}#tiles b{font-size:23px}#tiles b span{font-size:12px}h2{font-size:16px}}
</style><main>
<header><button id="back">↑ Assembly</button><small id="device"></small><nav><button id="live">LIVE</button><button id="replay">REPLAY</button><button id="load">Import JSON</button><input hidden type="file" id="file" accept=".json"><button id="full">⛶ Full screen</button></nav></header>
<div class="bar"><small id="message"></small><nav id="controls"><button id="play">▶ Play</button><select id="pick"></select></nav></div>
<div class="flex"><h1>Pipe monitoring</h1><div id="verdict"></div></div>
<div id="lights"></div><div id="tiles"></div><small class="flex" id="summary"></small>
<nav style="margin-bottom:14px"><button class="tab sel">Monitoring</button><button class="tab">Security</button><button class="tab">Fault analysis</button></nav>
<div id="pan0"><div id="plot0"></div><div class="pair" id="pair1"></div><div class="pair" id="pair2"></div><section><h2>Acquisition details</h2><dl id="diag"></dl></section></div>
<div id="pan1" hidden><div class="pair"><section><h2>Authentication</h2><dl id="auth"></dl></section><section><h2>Arm TrustZone</h2><dl id="trust"></dl></section></div></div>
<div id="pan2" hidden><div id="plot5"></div><section><h2>Fault classification</h2><dl id="fault"></dl></section></div>
<section><div class="flex"><h2>Security and fault timeline</h2><nav><button id="csv">CSV ↓</button><button id="json">JSON ↓</button></nav></div><canvas id="c6" style="height:120px"></canvas><button id="p6">Timeline PNG</button><div id="log"></div></section>
<footer id="info"></footer></main><div id="tip" hidden></div>
</template><script>window.pauseCinema=()=>play(false);(()=>{const root=document.getElementById("finalsConsole").attachShadow({mode:"open"});root.append(document.getElementById("consoleTemplate").content.cloneNode(true));

const $=id=>root.getElementById(id),num=Number.isFinite,fmt=(x,d=2)=>num(x)?x.toFixed(d):'—',U='UNVERIFIED',N='UNAVAILABLE',A='ALARM',W='WARNING',O='NORMAL',colors=['#65adff','#65e0bc','#ff994c','#ffda61','#ff707c','#bd9bff'],clock=x=>num(x)?new Date(x*1000).toLocaleTimeString():'—';
function el(p,t,v,c=''){let x=document.createElement(t);p.append(x);x.textContent=v;x.className=c;return x}
const trials=[['Normal thermistor',4905.58,25.985,O],['Finger warming',4281,29.01,O],['Overheating simulation',1585.90,54.229,A],['Fixed resistor',2332.71,43.809,'SUBSTITUTION SUSPECTED'],['Non-response test',2334.13,43.842,'SUBSTITUTION SUSPECTED'],['Open circuit',null,null,'SENSOR FAULT'],['Reconnection and restart',4898.44,25.949,O]].map(([event,ohms,pipe,state])=>({event,ohms,pipe,state}))
const tz=['Secure gateway','Secure execution','Non-secure execution','Secure acquisition','Protected alarm','Unauthorised access','Secure fault count','Protected fault log','Authorised recovery','Duplicate recovery rejection']
let rows=[],tab=0,isLive=false,feed=false,source='',status='',timer,playing=false,generation=0,cache=[],sourceRows=trials,selected=6
const fields='time pipe ambient rh ohms seq adc state identity auth event device boot challenge tag count vref a0 a1 dac samples buzzer acquisition trust zone enrolled fixed current rate prediction'.split(' ')
function clean(r){
let o={};for(let k of fields){let v=r[k];if(k==='zone'&&v&&typeof v==='object'){o.zone={};for(let j of tz)if(['string','number'].includes(typeof v[j]))o.zone[j]=v[j];continue}
if(['samples','fixed','enrolled','current'].includes(k)&&Array.isArray(v)){o[k]=v.map(a=>k==='samples'?{a0:a?.a0,a1:a?.a1,dac:a?.dac}:num(a)?a:null);continue}
if(['time','pipe','ambient','rh','ohms','adc','vref','a0','a1','dac','rate','prediction','count'].includes(k)&&!num(v))continue;if(['number','string'].includes(typeof v))o[k]=v}return o}
function analyze(r,i){
let state=String(r.state||''),msg=String(r.event||''),reject=r.auth==='Rejected',replay=reject&&/stale boot|replay|duplicate/i.test(msg),auth=r.auth==='Accepted'?(isLive?'VERIFIED':'ACCEPTED IN REPLAY'):r.auth==='Unsigned'?'UNSIGNED':reject&&/tag mismatch|bad tag/i.test(msg)?'FAILED':U
let fresh=replay?'REPLAY':auth==='VERIFIED'?'FRESH':auth==='ACCEPTED IN REPLAY'?'REPLAY RECORD':U
let adcFault=/rail|adc fault|timeout|poor_fit/i.test(state)||[r.adc,r.a0,r.a1,...(r.samples||[]).flatMap(a=>[a.a0,a.a1])].some(v=>v!=null&&(!Number.isInteger(v)||v<0||v>4095))
let health=/dropout|disconnect|sensor fault|open circuit/i.test(state)?'SENSOR FAULT':adcFault?'ADC FAULT':/unresponsive/i.test(state)?'SENSOR UNRESPONSIVE':/substitut|identity_mismatch/i.test(state)||r.identity==='Mismatch'?'SUBSTITUTION SUSPECTED':state===O||state===A||r.identity==='Match'?O:U
let invalid=reject||/FAULT|UNRESPONSIVE/.test(health),pipe=invalid?null:r.pipe,ohms=invalid?null:r.ohms,ambient=reject?null:r.ambient,rh=reject?null:r.rh,delta=num(pipe)&&num(ambient)?pipe-ambient:null
let thermal=num(delta)?Math.abs(delta)>=8?A:Math.abs(delta)>=3?W:O:!feed&&source==='Lab experiments'&&!invalid&&[O,A].includes(state)?state:N
let moisture=num(rh)?rh>=75?W:O:N
let prev=rows[i-1],dt=r.time-prev?.time,rate=!num(pipe)?null:num(r.rate)?r.rate:dt>0&&dt<=15&&num(prev?.pipe)&&prev.boot===r.boot&&prev.device===r.device?(pipe-prev.pipe)/dt:null
return {...r,pipe,ohms,ambient,rh,delta,rate,prediction:num(pipe)?num(r.prediction)?r.prediction:num(rate)?pipe+rate*30:null:null,thermal,health,moisture,authentication:auth,fresh,reject,trust:feed&&isLive&&['FAULT','VERIFIED'].includes(r.trust)?r.trust:U,buzzer:r.buzzer||'UNKNOWN',acquisition:r.acquisition||(reject?'FAILED':num(r.seq)||!feed?'COMPLETED':U)}}
const tone=v=>v==='REPLAY MODE'?'':/FAILED|REPLAY|FAULT|ALARM|DISCONNECTED|MISMATCH|UNRESPONSIVE/.test(v)?'bad':/SUSPECTED|WARNING|UNSIGNED|MUTED/.test(v)?'warn':/^(NORMAL|FRESH|CONNECTED|VERIFIED|COMPLETED|RECOVERED)$/.test(v)?'ok':''
function list(id,items){let p=$(id);p.replaceChildren();for(let [k,v] of items){let a=el(p,'div','');el(a,'dt',k);el(a,'dd',v??U,tone(String(v)))}}
function save(name,blob){let a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='ThermoSeal-'+(isLive?'LIVE':'REPLAY')+'-'+name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}
const titles=['Live thermal monitoring','Thermistor resistance','Relative humidity','Thermal deviation','ADC and excitation','Sensor response comparison']
for(let i=0;i<6;i++){let p=el($(i===0||i===5?'plot'+i:i<3?'pair1':'pair2'),'section',''),h=el(p,'div','','flex');el(h,'h2',titles[i]).id='h'+i;el(h,'button','PNG ↓').onclick=()=>png(i);el(p,'div','','legend').id='l'+i;el(p,'canvas','').id='c'+i;el(p,'div','','hint').id='n'+i}
function png(i){let c=$('c'+i),out=document.createElement('canvas');out.width=c.width;out.height=c.height+144;let g=out.getContext('2d');g.fillStyle='#0b171f';g.fillRect(0,0,out.width,out.height);g.fillStyle='white';g.font='bold 28px Segoe UI';g.fillText('ThermoSeal   /   '+(titles[i]||'Events'),24,40,out.width-40);g.font='22px Segoe UI';let x=24,y=84;for(let el of Array.from($('l'+i)?.children||[])){let w=g.measureText(el.textContent).width+30;if(x+w>out.width){y+=30;x=24}g.fillStyle=el.firstChild.style.borderTopColor;g.fillText(el.textContent,x,y);x+=w}g.drawImage(c,0,144);out.toBlob(b=>save((titles[i]||'Timeline')+'.png',b))}
$('p6').onclick=()=>png(6)

function graph(i,series,unit,note='',range=null,axis=null){
let c=$('c'+i),w=c.clientWidth,h=c.clientHeight;if(!w)return
let g=c.getContext('2d');c.width=w*2;c.height=h*2;g.scale(2,2);g.fillStyle='#0b171f';g.fillRect(0,0,w,h);g.font='12px Segoe UI,Arial';let L=$('l'+i);if(L){L.replaceChildren();$('n'+i).textContent=note}
let count=Math.max(0,...series.map(a=>a[1].length)),min=Infinity,max=-Infinity
for(let [name,a,col,dash] of series){if(L){let m=el(L,'span',name),b=document.createElement('i');b.style.borderTop='3px '+(dash?dash[0]<4?'dotted':'dashed':'solid')+' '+colors[col];m.prepend(b)}
for(let v of a)if(num(v)){min=Math.min(min,v);max=Math.max(max,v)}}
let timed=!axis&&rows.length>1&&rows.every((r,j)=>num(r.time)&&(!j||r.time>=rows[j-1].time))&&rows.at(-1).time>rows[0].time
let xs=Array.from({length:count},(_,j)=>timed?rows[j].time-rows[0].time:j+1),left=54,right=w-18,top=25,bottom=h-32,pad=Math.max(1,(max-min)*.13),[lo,hi]=range||[min-pad,max+pad],X=j=>count===1?(left+right)/2:left+(xs[j]-xs[0])/(xs.at(-1)-xs[0])*(right-left),Y=v=>bottom-(v-lo)/(hi-lo)*(bottom-top)
g.fillStyle='#acc2da';g.fillText(unit,3,13);g.textAlign='right';g.fillText((isLive?'LIVE':'REPLAY')+'   /   '+(axis||(timed?'Elapsed seconds':source==='Lab experiments'?'Experiment':'Capture')),w-4,13)
if(!num(min)){g.textAlign='center';g.fillStyle='#a7b9ce';g.fillText(['No temperature data','No resistance data','Waiting for HS4001 readings','Ambient temperature required','Waiting for ADC samples','No comparison traces supplied'][i]||'No events',w/2,h/2);c.onpointermove=null;return}
function band(a,b,color){g.fillStyle=color;g.fillRect(left,Y(b),right-left,Y(a)-Y(b))}
if(i===2)band(75,100,'#ffbc4720')
if(i===3){band(lo,hi,'#ff646420');band(-8,8,'#ffab5722');band(-3,3,'#45f9af26')}
let ticks=i===6?2:4
for(let j=0;j<=ticks;j++){let v=lo+(hi-lo)*j/ticks,y=Y(v);g.fillStyle='#304259';g.fillRect(left,y,right-left,1);g.fillStyle='#adc0d7';g.fillText(i===6?['Data','Watch','Fault'][j]:v.toFixed(hi-lo<10?2:hi-lo<60?1:0),left-8,y+4)}
g.textAlign='center';let last=-50;xs.forEach((v,j)=>{if(X(j)-last>41){g.fillText(String(+v.toFixed(1)),X(j),h-10);last=X(j)}})
for(let [name,a,col,dash] of series){g.strokeStyle=g.fillStyle=colors[col];g.lineWidth=dash?1.6:2.4;g.setLineDash(dash||[]);let active=false;g.beginPath();a.forEach((v,j)=>{if(!num(v)){active=false;return}if(active&&i!==6)g.lineTo(X(j),Y(v));else g.moveTo(X(j),Y(v));active=true});g.stroke();if(!dash||count===1||col===2)a.forEach((v,j)=>{if(num(v)){g.beginPath();g.arc(X(j),Y(v),count>100?1.6:4,0,7);g.fill()}})}
c.onpointermove=e=>{let j=xs.reduce((a,v,k)=>Math.abs(X(k)-e.offsetX)<Math.abs(X(a)-e.offsetX)?k:a,0),t=$('tip');t.hidden=false;t.textContent=(axis|| (timed?'Seconds':'#'))+' '+(+xs[j].toFixed(2))+'\n'+series.map(([name,a])=>name+'  '+fmt(a[j],3)).join('\n');t.style.left=Math.max(0,Math.min(innerWidth-t.offsetWidth-8,e.clientX+12))+'px';t.style.top=Math.max(0,Math.min(innerHeight-t.offsetHeight-8,e.clientY+8))+'px'};c.onpointerleave=()=>$('tip').hidden=true
}
let events=[],current={}
function plots(){
let r=current,a=k=>rows.map(v=>v[k]),b=d=>rows.map(v=>num(v.ambient)?v.ambient+d:null),lim=[3,-3,8,-8].map(d=>[(d>0?'+':'')+d+' °C',b(d),Math.abs(d)===3?3:4,[7,5]])
$('h0').textContent=isLive?'Live thermal monitoring':'Thermal monitoring · Replay'
graph(0,[['Probe',a('pipe'),0],['Ambient',a('ambient'),1],['30 s forecast',a('prediction'),2,[2,5]],...lim],'°C',source==='Lab experiments'?'Seven recorded experiments. No timestamps or ambient readings supplied. Gaps indicate an invalid probe.':'Forecast at each capture uses the latest slope unless supplied. Dashed lines follow ambient ±3 °C and ±8 °C.')
graph(1,[['NTC',a('ohms'),0]],'Ω','Gaps indicate missing or invalid readings. A flat trace alone cannot establish substitution.')
graph(2,[['HS4001',a('rh'),1],['Warning ≥75%',rows.some(x=>num(x.rh))?rows.map(()=>75):[],3,[6,4]]],'% RH','One point per available environmental reading.',[0,100])
let max=rows.reduce((m,v)=>Math.max(m,Math.ceil(Math.abs(v.delta||0))+1),10)
graph(3,[['Pipe − ambient',a('delta'),0],...[3,-3,8,-8].map((d,j)=>[lim[j][0],rows.some(x=>num(x.delta))?rows.map(()=>d):[],lim[j][2],[5,4]])],'°C','Absolute difference below 3 °C is normal, 3–8 °C warns, 8 °C or more triggers alarm.',[-max,max])
let archive=!feed&&source==='Lab experiments'
let pts=archive?run.s.map((v,j)=>({a0:v[1],a1:v[2],dac:j>=500&&j<1000?3200:1200})):r.samples?.length?r.samples:rows
let label='H017 • '+run.name+' / Cycle '+run.cycle+' • 1,500 pairs'
$('h4').textContent=archive?'ADC • '+run.name+' / C'+run.cycle+' · Archive':'ADC and excitation'

graph(4,[['A0 measured',pts.map(x=>x.a0),0],['A1 divider',pts.map(x=>x.a1),1],['DAC command',pts.map(x=>x.dac),2,[3,4]],...(pts.some(x=>num(x.adc))?[['Legacy ADC',pts.map(x=>x.adc),5]]:[])],'Counts',archive?label+' • Independent of the finals trials. DAC commands follow the original phase schedule.':'DAC command is optional. P014 is disconnected in the passive design.',[0,4095],archive||r.samples?.length?'Sample':'Capture')
let lab=source==='Lab experiments'
graph(5,[['Enrolled NTC',r.enrolled||[],1],['Current',r.current||(lab?rows.map((v,j)=>[3,4].includes(j)?null:v.ohms):a('ohms')),0],['Fixed resistor',r.fixed||(lab?rows.map((v,j)=>[3,4].includes(j)?v.ohms:null):[]),2]],'Ω',lab?'Recorded endpoints only. The two fixed-resistor trials differ by 1.42 Ω. No enrolled trace or validated acceptance limit.':'Compare aligned resistance samples during warming and cooling. No validated acceptance limits.',r.current||r.enrolled||r.fixed?undefined:null,r.current||r.enrolled||r.fixed?'Sample':null)
graph(6,[0,1,2].map((v,j)=>[['Data','Watch','Fault'][j],events.map(e=>e.level===v?v:null),[0,3,4][j]]),'Events','',[0,2],'Event number')
}
function draw(){
let log=$('log');log.replaceChildren();events=[]
let stale=feed&&!['Receiving','Finished'].includes(status),mismatch=status==='DATA MISMATCH',r=current=stale?{}:rows.at(-1)||{},comm=mismatch?status:isLive?stale?'DISCONNECTED':'CONNECTED':'REPLAY MODE'
let verdict=stale?comm:r.trust==='FAULT'?'TRUSTZONE FAULT':r.reject?'RECORD REJECTED':r.health&&![O,U].includes(r.health)?r.health:r.thermal===A?'THERMAL ALARM':r.moisture===W?'MOISTURE WARNING':r.thermal===W?'THERMAL WARNING':r.thermal===O?'NORMAL':'AWAITING DATA'
document.getElementById('cinemaLink').textContent='Monitoring  /  '+(isLive?'LIVE':'REPLAY')+'  '+(num(r.pipe)?fmt(r.pipe,2)+' °C':verdict)+'  ↓'
$('verdict').textContent=verdict;$('verdict').className=tone(verdict)
$('device').textContent='Device '+(r.device??'—')+'   /   '+source
$('message').textContent=(isLive?'LIVE · ':'REPLAY · ')+(feed?status:source==='Lab experiments'?'Recorded experiments • No live hardware':'Imported data • Historical only')+'   /   '+(isLive&&r.authentication==='VERIFIED'?'Authenticated record':'Provisional or historical readings')
$('lights').replaceChildren()
for(let [k,v] of Object.entries({'Authentication':r.authentication||U,Freshness:r.fresh||U,'Sensor health':r.health||U,TrustZone:r.trust||U,Overtemperature:r.thermal||N,Moisture:r.moisture||N,Communication:comm,Buzzer:r.buzzer||'UNKNOWN',Acquisition:stale?'FAILED':r.acquisition||U})){let x=el($('lights'),'div','');el(x,'small',k);el(x,'em',v,tone(v))}
$('tiles').replaceChildren()
for(let [k,x,u,d] of [['Probe estimate',r.pipe,'°C',3],['Ambient',r.ambient,'°C',2],['Humidity',r.rh,'% RH',1],['Thermal ΔT',r.delta,'°C',2],['Resistance',r.ohms,'Ω',2],['Forecast +30 s',r.prediction,'°C',2]]){let y=el($('tiles'),'article','');el(y,'small',k);el(el(y,'b',fmt(x,d)),'span',' '+u)}
let count=r.count??r.samples?.length
$('summary').textContent='Rate  '+fmt(r.rate,3)+' °C/s     •     Samples  '+(count??'—')+'/96     •     Sequence  '+(r.seq??'—')+'     •     Updated  '+(num(r.time)?new Date(r.time*1000).toLocaleString():'—')
let z=r.samples?.at(-1)||r,vol=v=>num(v)?v+' counts'+(num(r.vref)?' / '+fmt(v*r.vref/4095,4)+' V':''):N
list('diag',[['A0 measured excitation',vol(z.a0)],['A1 divider output',vol(z.a1)],['DAC command',num(z.dac)?z.dac+' equivalent counts':N],['Legacy ADC',vol(r.adc)],['ADC reference',num(r.vref)?r.vref+' V':U]])
let accepted=rows.filter(x=>x.auth==='Accepted')
list('auth',[['Device ID',r.device],['Packet sequence',r.seq],['Boot / session',r.boot??String(r.event).match(/Boot (\d+)/)?.[1]],['Challenge',r.challenge],['HMAC tag',r.tag],['Authentication',r.authentication],['Freshness',r.fresh],['Accepted in history',accepted.length],['Rejected in history',rows.filter(x=>x.reject).length],['Last authenticated',num(accepted.at(-1)?.time)?new Date(accepted.at(-1).time*1000).toLocaleString():U]])
list('trust',tz.map(k=>[k,isLive?r.zone?.[k]:U]))
let recovery=/reconnection|recovered/i.test(r.event||'')
list('fault',[['Probe / ADC',r.health],['Substitution',r.health?.includes('SUSPECTED')?r.health:U],['Response test',/non-response/i.test(r.event||'')?'SENSOR UNRESPONSIVE · experiment':U],['Thermal condition',r.thermal===A?'THERMAL ALARM':r.thermal],['Humidity',r.moisture===W?'MOISTURE WARNING':r.moisture],['Network',comm==='DISCONNECTED'?'CONNECTION LOST':comm],['Sensor recovery',recovery?'RECOVERED':U],['Resistance range in history',spread()]])
rows.forEach((v,j)=>{let items=[v.event||'Measurement received',v.authentication,v.fresh,v.health,v.thermal===A?'THERMAL ALARM':v.thermal===W?'THERMAL WARNING':'',v.moisture===W?'MOISTURE WARNING':'',v.buzzer==='ACTIVE'?'Alarm activated':'',v.trust==='FAULT'?'TrustZone fault':'',v.zone?.['Authorised recovery']==='COMPLETED'?'Recovery completed':''].filter(a=>a&&a!==U);events.push({time:num(v.time)?new Date(v.time*1000).toLocaleString():'#'+(j+1),text:items.join(' · '),level:v.reject||items.some(x=>tone(x)==='bad')?2:items.some(x=>tone(x)==='warn')?1:0})})
if(stale)events.push({time:new Date().toLocaleString(),text:comm,level:2})
for(let e of events.slice().reverse()){let d=el(log,'div','');el(d,'time',e.time);el(d,'span',e.text,['','warn','bad'][e.level])}
$('info').textContent=source==='Lab experiments'?'REPLAY • Values and outcomes supplied by the team. Finger warming values are approximate. Missing readings are never interpolated. Security and buzzer telemetry were not recorded.':(isLive?'LIVE • Polling /data every 5 seconds. ':'REPLAY • Historical or scripted results only. ')+'Security indicators reflect supplied verifier evidence. No local key storage. Forecast is a linear estimate.'
plots()
}
function spread(){let a=rows.map(x=>x.ohms).filter(num);return a.length?fmt(Math.min(...a))+' – '+fmt(Math.max(...a))+' Ω':N}

function loadRows(a){rows=[];for(let v of a)rows.push(analyze(v,rows.length));draw()}
function stop(){clearInterval(timer);playing=false;$('play').textContent='▶ Play'}
function mode(f){generation++;stop();feed=f;isLive=f;$('controls').hidden=f;$('live').classList.toggle('on',f);$('replay').classList.toggle('on',!f)}
function replay(data=trials){$('live').textContent='LIVE';mode(false);sourceRows=data;source=data===trials?'Lab experiments':'Imported recording';$('pick').replaceChildren();data.forEach((v,j)=>el($('pick'),'option',(j+1)+' · '+(v.event||'Capture')).value=j);select(data.length-1)}
function select(j){selected=j;$('pick').value=j;loadRows(sourceRows.slice(0,j+1));if(j===sourceRows.length-1)stop()}
$('play').onclick=()=>{if(playing)return stop();if(selected===sourceRows.length-1)select(0);playing=true;$('play').textContent='Ⅱ Pause';timer=setInterval(()=>select((selected+1)%sourceRows.length),5000)}
$('pick').onchange=()=>{stop();select(+$('pick').value)}
$('replay').onclick=()=>replay()
async function poll(g){
try{if(location.protocol==='file:')throw Error('Offline Cinema • LIVE needs the monitor’s same-origin /data feed. Replay is available here.')
let a=await(await fetch('/data',{cache:'no-store',signal:AbortSignal.timeout(3800)})).json();if(g!==generation)return
if(!Array.isArray(a.rows)||typeof a.mode!=='string'||!a.rows.every(v=>v&&typeof v==='object'&&num(v.time)&&Math.abs(v.time)<8e12))throw Error('DATA MISMATCH')
isLive=/^(USB|Wi-Fi|Live)/i.test(a.mode);if(source!==a.mode)cache=[];source=a.mode;status=a.status;if(!isLive&&!/^(Recorded|Simulation)/.test(source))throw Error('DATA MISMATCH')
if(isLive&&status==='Finished')status='Stopped'
let keys=new Set(cache.map(v=>v.time+'|'+v.seq+'|'+v.event))
for(let v of a.rows)if(!keys.has(v.time+'|'+v.seq+'|'+v.event))cache.push(clean(v))
cache=cache.slice(-3600)
if(isLive&&status==='Receiving'&&(!a.rows.length||!cache.length||Date.now()/1000-cache.at(-1).time>10))status='Stale'
if(!isLive&&status==='Receiving')status='Receiving'
$('live').textContent=isLive?'LIVE':'REPLAY FEED'
loadRows(cache)
}catch(e){if(g!==generation)return;status=e.message==='DATA MISMATCH'||e instanceof SyntaxError?'DATA MISMATCH':'Disconnected';draw();if(location.protocol==='file:')$('message').textContent=e.message}
if(g===generation&&location.protocol!=='file:')setTimeout(()=>poll(g),5000)
}
$('live').onclick=()=>{mode(true);$('live').textContent='LIVE';cache=[];source='Monitor';status='Connecting';loadRows([]);poll(generation)}
$('load').onclick=()=>$('file').click()
$('file').onchange=async e=>{try{let a=JSON.parse(await e.target.files[0].text());a=a.rows||a;if(!Array.isArray(a)||!a.length||a.length>3600||a.some(v=>!v||typeof v!=='object'||!(fields.some(k=>k in v))))throw Error();replay(a.map(clean))}catch{alert('Expected a JSON array of 1–3600 capture rows or a rows object.')}e.target.value=''}
$('csv').onclick=()=>{let keys=['mode','source','time','seq','pipe','ambient','rh','delta','ohms','rate','prediction','authentication','fresh','health','thermal','moisture','buzzer','trust','acquisition','event','adc','a0','a1','dac','count','samples'];let esc=v=>'"'+(typeof v==='object'&&v?JSON.stringify(v):typeof v==='string'?v.replace(/^[=+@-]/,"'$&"):String(v??'')).replaceAll('"','""')+'"';save('captures.csv',new Blob(['\uFEFF'+[keys.join(','),...rows.map(x=>keys.map(k=>esc(({...x,source,mode:isLive?'LIVE':'REPLAY'})[k])).join(','))].join('\r\n')],{type:'text/csv'}))}
$('json').onclick=()=>save('history.json',new Blob([JSON.stringify({mode:isLive?'LIVE':'REPLAY',source,status:feed?status:'Historical',rows,events},null,2)],{type:'application/json'}))
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()
root.querySelectorAll('.tab').forEach((btn,k)=>btn.onclick=()=>{root.querySelectorAll('.tab').forEach((b,j)=>{b.classList.toggle('sel',k===j);$('pan'+j).hidden=k!==j});plots()})
window.addEventListener('resize',plots);replay()
window.refreshCinemaTelemetry=()=>{if(!feed)plots()}
$('back').onclick=()=>window.scrollTo({top:0,behavior:document.body.classList.contains('still')?'instant':'smooth'})
document.getElementById('cinemaLink').onclick=()=>{pauseCinema();document.getElementById('finalsConsole').scrollIntoView({behavior:document.body.classList.contains('still')?'instant':'smooth'})}


})();</script>