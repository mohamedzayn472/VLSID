from pathlib import Path
import os,subprocess,base64,time
from playwright.sync_api import sync_playwright
from imageio_ffmpeg import get_ffmpeg_exe
os.chdir(Path(__file__).resolve().parent)
fps=20
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
 p=b.new_page(viewport={'width':1366,'height':768})
 p.on("pageerror",lambda err: print("ERROR",err))
 p.add_init_script("""window.callbacks=[];window.requestAnimationFrame=f=>callbacks.push(f);window.step=t=>callbacks.splice(0).forEach(f=>f(t))""")
 p.goto(Path('Cinema.html').resolve().as_uri())
 c=p.context.new_cdp_session(p)
 p.evaluate("""()=>{step(10);document.querySelector('#tour').click();document.querySelector('select').value='2';document.querySelector('#restart').click()}""")
 pipe=subprocess.Popen([get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-y','-f','image2pipe','-framerate',str(fps),'-vcodec','mjpeg','-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','16','-movflags','+faststart','Tour.mp4'],stdin=subprocess.PIPE)
 start=time.time()
 for n in range(16*fps):
    if n==243: p.evaluate('document.querySelectorAll("#views button")[1].click()')
    if n in (258,262,266): p.evaluate('document.querySelector("#plus").click()')
    if n==290: p.evaluate('document.querySelector("#explain").click()')
    p.evaluate('t=>step(t)',60+n*1000/fps)
    data=c.send("Page.captureScreenshot",{'format':'jpeg','quality':94,'optimizeForSpeed':True})
    pipe.stdin.write(base64.b64decode(data['data']))
    if n%40==0:print(n,round(time.time()-start,1),flush=True)
 pipe.stdin.close();assert pipe.wait()==0
 b.close()
