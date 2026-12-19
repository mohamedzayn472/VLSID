// Use device time only. No wall-clock latency can be inferred from file playback.
function avg(v){return v.reduce((s,n)=>s+n,0)/v.length}
function signed(v){return (v>0?'+':'')+fmt(v)}
function updateDiagnostics(){
 const s=run.s, phase=Math.floor(i/500), boundary=phase*500+25
 const now=s[i][0]
 let first=i
 while(first>boundary && now-s[first-1][0]<1000000)first--
 const sample=boundary<=i?values.slice(first,i+1):[]
 const n=sample.length, mean=n?avg(sample):0
 const sd=n>1?Math.sqrt(sample.reduce((sum,r)=>sum+(r-mean)**2,0)/(n-1)):null
 const ref=runs[probe*3].stats[0][0]
 const low=values.slice(25,Math.min(i+1,500))
 const baseline=low.length?avg(low):null
 const span=s.slice(first,i+1)
 const hz=span.length>1?(span.length-1)*1e6/(now-span[0][0]):null
 let gaps=0,invalid=0
 for(let k=0;k<=i;k++){
  if(k&&s[k][0]-s[k-1][0]>30000)gaps++
  if(!(s[k][1]>s[k][2]&&s[k][2]>0&&s[k][1]<=4095))invalid++
 }
 put('#rolling',n?fmt(mean)+' Ω':'Settling')
 put('#range',n?fmt(Math.min(...sample))+' – '+fmt(Math.max(...sample))+' Ω':'First 25 pairs excluded')
 put('#noise',sd===null?'—':fmt(sd)+' Ω')
 put('#spread',sd===null?'Waiting for two pairs':fmt(100*sd/mean)+'% of mean · '+n+' pairs')
 put('#shift',baseline===null?'—':signed(baseline-ref)+' Ω')
 put('#relative',baseline===null?'Low phase settling':signed(100*(baseline-ref)/ref)+'% vs C1'+(i<499?' · partial':''))
 put('#rate',hz===null?'—':fmt(hz)+' Hz')
 put('#integrity',gaps+' timing gaps · '+invalid+' invalid')
 put('#ratio',fmt(100*s[i][2]/s[i][1])+'%')
 put('#headroom',(s[i][1]-s[i][2])+' counts across R1')
}
$('#explain').onclick=()=>{
 play(false)
 put('#diagTitle',run.name+' / Cycle '+run.cycle+' · phase review')
 $('#phaseRows').innerHTML=run.stats.map(([m,sd],k)=>{
  const data=run.s.slice(k*500+25,k*500+500)
  return '<tr><td>'+['Low','High','Return'][k]+'</td><td>'+fmt(avg(data.map(r=>r[1])))+'</td><td>'+fmt(avg(data.map(r=>r[2])))+'</td><td>'+fmt(m)+'</td><td>'+fmt(sd)+'</td></tr>'
 }).join('')
 put('#recovery','Return minus low mean  '+signed(run.stats[2][0]-run.stats[0][0])+' Ω. Full recovery was not established.')
 $('#methods').showModal()
}
$('#dismiss').onclick=()=>$('#methods').close()

