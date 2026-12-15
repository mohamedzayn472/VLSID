"""Rebuild the offline inspection viewer with Node and the locked npm packages."""
from pathlib import Path
import base64, json, os, subprocess

os.chdir(Path(__file__).resolve().parent)
prev = Path('../stage3a')
def read(path):
    return Path(path).read_text(encoding='utf-8')

subprocess.run(['node','-e',"""require('esbuild').buildSync({
  entryPoints:['stage.js'],bundle:true,minify:true,outfile:'build/scene.js'
})"""],check=True)
template = read(prev/'instrument.template')
dialog = '<dialog>'+template.split('<dialog>')[1].split('</dialog>')[0]+'</dialog>'
images = ['data:image/png;base64,'+base64.b64encode(
    (prev/f'media/assembly-{n}.png').read_bytes()).decode() for n in (1,100,180)]
js = read(prev/'instrument.js')
js = js[:js.index('// Orthographic')]+'function sculpture(){window.setDrive(run.s[i][1])}\n'+js[js.index('function graph()'):]
js = js.replace('else if(!reduced.matches&&!document.hidden)sculpture()', '')
js = '\n'.join(line for line in js.splitlines() if "$('#field').animate" not in line)
js = js.replace("$('tbody')","$('dialog:not(#methods) tbody')").replace("$('dialog')","$('dialog:not(#methods)')")
js = js.replace('graph();sculpture()', 'graph();sculpture();updateDiagnostics()')
js += '\n'+read('diagnostics.js')
html = read('layout.html').replace('CSS_HERE',read('style.css')+read('monitor.css'))+dialog
html += '<script>window.frames3d='+json.dumps(images)+';</script><script>'
html += read('build/scene.js').replace('</script','<\\/script')+'</script><script>const runs='
html += read(prev/'runs.json').strip()+';\n'+js+'</script><!--'+read('node_modules/three/LICENSE')+'--></html>'
Path('Cinema.html').write_text(html,encoding='utf-8',newline='\n')
