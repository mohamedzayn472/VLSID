"""Reproduce the offline preview from the immutable Stage 3A evidence. No archive code is run."""
from pathlib import Path
import csv,hashlib,json,re,statistics as st,sys,zipfile
root=Path(__file__).resolve().parent
src=Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/'Desktop/H017_Stage3A_Complete_fh1fyp7l.zip'
digest=hashlib.sha256(src.read_bytes()).hexdigest()
if digest!='01882c87bf5c2b2bad8c1f3b89cbfb2945c7fa0ae8b285c9ee1a47260f6329ab':raise ValueError('Wrong archive')
z=zipfile.ZipFile(src)
read=lambda n:z.read(n).decode('utf-8-sig')
manifest={n:h for h,n in (l.split('  ',1) for l in read('SHA256SUMS.txt').splitlines())}
assert len(manifest)==101 and all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in manifest.items())
runs=[]
for item in json.loads(read('stage3a_summary.json')):
    name,cycle=item['sensor'],item['cycle']
    stem=next(f[:-10] for f in z.namelist() if f.endswith(f'{name.lower()}_c{cycle}.serial.log'))
    bench=read(stem+'bench.txt')
    assert 'Physical sensor: '+name in bench and 'Physical cycle: '+str(cycle) in bench
    lines=read(stem+'serial.log').splitlines()
    rows=lines[lines.index('@H017_CSV_BEGIN')+1:lines.index('@H017_CSV_END')]
    assert list(csv.reader(rows))==list(csv.reader(read(stem+'csv').splitlines()))
    probe=json.loads(read(stem+'probe.json'))
    assert probe['errors']==0 and probe['starts']==6000 and probe['pairs']==1500
    hashes=lambda stage:dict(re.findall(stage+r' (\S+) SHA256=([A-F0-9]{64})',read(stem+'checkout.log')))
    assert len(hashes('BEFORE'))==11 and hashes('BEFORE')==hashes('AFTER')
    samples=[]
    for i,r in enumerate(csv.DictReader(rows)):
        a,b=int(r['adc_excitation']),int(r['adc_thermistor'])
        assert 0<b<a<=4095 and int(r['sample_index'])==i and int(r['dac_code'])==[1200,3200,1200][i//500]
        assert r['status']==('transition' if i in [500,1000] else 'ok')
        samples.append([int(r['timestamp_us']),a,b])
    assert len(samples)==1500
    stats=[]
    for j,p in enumerate(['low','high','return']):
        v=[4720*b/(a-b) for _,a,b in samples[j*500+25:j*500+500]]
        assert abs(st.mean(v)-item[p+'_mean_ohms'])<.000051
        stats.append([st.mean(v),st.stdev(v)])
    runs.append(dict(name=name,cycle=cycle,stats=stats,s=samples))
runs.sort(key=lambda r:(r['name'],r['cycle']))
assert len(runs)==9
names=sorted({r['name'] for r in runs})
with (root/'results.csv').open('w',newline='') as f:
    out=csv.writer(f);out.writerow(['Probe','Cycle','Low mean ohm','High mean ohm','Return mean ohm','Return SD ohm','Held-out prediction'])
    for r in runs:
        mean=lambda t:t['stats'][0][0]
        distances={n:abs(mean(r)-st.mean(mean(t) for t in runs if t['name']==n and t!=r)) for n in names}
        pred=min(distances,key=distances.get)
        assert pred==r['name']
        out.writerow([r['name'],r['cycle'],*[round(x[0],3) for x in r['stats']],round(r['stats'][2][1],3),pred])
print('Verified 101 hashes, 99 before/after log comparisons, 13500 pairs, 54000 starts and 9/9 held-out predictions')
(root/'runs.json').write_text(json.dumps(runs,separators=(',',':'))+'\n',encoding='utf8',newline='\n')
(root/'Preview.html').write_text((root/'instrument.template').read_text(encoding='utf8').replace('__DATA__',json.dumps(runs,separators=(',',':')))+(root/'instrument.js').read_text(encoding='utf8')+'</script></html>',encoding='utf8')
