"""Offline consistency check for the published measurements. No board or credentials."""
from pathlib import Path
import csv, json, statistics as stats, hashlib

root = Path(__file__).resolve().parent
def require(ok, explanation):
    if not ok:
        raise ValueError(explanation)

data = (root/'stage3a/runs.json').read_text(encoding='utf8').strip()
runs = json.loads(data)
require(len(runs)==9,'Expected nine cycles')
with (root/'stage3a/results.csv').open(encoding='utf8') as f:
    rows = list(csv.DictReader(f))
require(len(rows)==9,'Incorrect results count')
means = []
for j,(r,row) in enumerate(zip(runs,rows)):
    label = 'N0'+str(1+j//3)
    require(r['name']==row['Probe']==label and r['cycle']==int(row['Cycle'])==j%3+1,label)
    s = r['s']
    require(len(s)==1500 and all(0<b<a<=4095 for _,a,b in s),'Invalid pairs')
    require(all(y[0]-x[0]==20000 for x,y in zip(s,s[1:])),'Timing mismatch')
    for k,phase in enumerate(['Low','High','Return']):
        v = [4720*b/(a-b) for _,a,b in s[k*500+25:k*500+500]]
        m,sd = stats.mean(v),stats.stdev(v)
        require(abs(m-r['stats'][k][0])<1e-7 and abs(sd-r['stats'][k][1])<1e-7,'JSON stats')
        require(abs(m-float(row[phase+' mean ohm']))<=.000501,'CSV mismatch')
        if k==0: means.append(m)
        if k==2: require(abs(sd-float(row['Return SD ohm']))<=.000501,'Return spread')
for j,m in enumerate(means):
    labels = sorted({r['name'] for r in runs})
    nearest = min(labels,key=lambda n:abs(m-stats.mean(x for k,x in enumerate(means)
                  if k!=j and runs[k]['name']==n)))
    require(nearest==runs[j]['name']==rows[j]['Held-out prediction'],'Held-out label')
for page in ['stage3a/Preview.html','cinema/Cinema.html']:
    require('const runs='+data in (root/page).read_text(encoding='utf8'),page+' is stale')
print('Verified 13,500 pairs, 20 ms spacing, 27 phase summaries, 9/9 held-out labels and both viewer datasets.')
print('Dataset SHA256',hashlib.sha256(data.encode()).hexdigest())
