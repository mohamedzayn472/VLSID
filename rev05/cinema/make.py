from pathlib import Path
import base64,json,subprocess,os
os.chdir(Path(__file__).resolve().parent)
prev=Path('../stage3a')
subprocess.run(['node','-e',"require('esbuild').buildSync({entryPoints:['stage.js'],bundle:true,minify:true,outfile:'build/scene.js'})"],check=True)
read=lambda path:path.read_text(encoding='utf-8')
old=read(prev/'Preview.html')
data=read(prev/'runs.json').strip()
dialog='<dialog>'+old.split('<dialog>')[1].split('</dialog>')[0]+'</dialog>'
images=['data:image/png;base64,'+base64.b64encode(Path(n+'.png').read_bytes()).decode() for n in ('../../hardware/R22/Product','../../hardware/R22/Inside','r22/Exploded')]
js=read(prev/'instrument.js')
js=js[:js.index('// Orthographic')]+'function sculpture(){window.setDrive(run.s[i][1])}\n'+js[js.index('function graph()'):]
js=js.replace("else if(!reduced.matches&&!document.hidden)sculpture()","").replace("if(!reduced.matches)$('#field').animate","if(false)$('#field').animate")
js='\n'.join(line for line in js.splitlines() if 'if(false)' not in line)
js=js.replace("document.querySelector(s)","document.querySelector(s)").replace("$('tbody')","$('dialog:not(#methods) tbody')").replace("$('dialog')","$('dialog:not(#methods)')").replace('graph();sculpture()', 'graph();sculpture();updateDiagnostics()')
js+='\n'+read(Path('diagnostics.js'))
font="@font-face{font-family:'TS Inter';font-style:normal;font-weight:100 900;font-display:swap;src:url(data:font/woff2;base64,"+base64.b64encode(Path('r22/Inter.woff2').read_bytes()).decode()+") format('woff2')}"
font+='/* Copyright (c) 2016-2020 The Inter Project Authors (https://github.com/rsms/inter)\n'+read(Path('r22/OFL-1.1.txt'))+'*/'
html=read(Path('layout.html')).replace('CSS_HERE',font+read(Path('style.css'))+read(Path('monitor.css')))+dialog
html+='<script>window.frames3d='+json.dumps(images)+';</script><script>'+read(Path('build/scene.js')).replace('</script','<\\/script')+'</script><script>const runs='+data+';\n'+js+'</script><!--'+read(Path('node_modules/three/LICENSE'))+'--></html>'
# Keep the finals console embedded in the standalone Cinema viewer.
html=html.replace('<button id="motion">','<button id="cinemaLink">Monitoring ↓</button><button id="motion">',1)
html=html.replace('</style>','#cinemaLink{color:var(--cyan);border:1px solid #71edf044;background:#71edf00b;font:13px Consolas,monospace;white-space:nowrap}#finalsConsole{border-top:1px solid var(--line)}@media(max-width:1000px){header{flex-wrap:wrap;height:auto;padding-block:9px;gap:6px}#cinemaLink{font-size:12px;padding:4px 7px}.edition{display:none}}@media(max-width:650px){#cinemaLink{order:10;width:100%}}'+'</style>',1)
html=html.replace('function choose(){','function choose(){queueMicrotask(()=>window.refreshCinemaTelemetry?.());',1)
html=html.replace('</html>',read(Path('telemetry.inc'))+'</html>',1)
Path('Cinema.html').write_text(html,encoding='utf-8')
