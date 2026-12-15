from playwright.sync_api import sync_playwright
from pathlib import Path
import statistics as st
with sync_playwright() as w:
 b=w.chromium.launch(args=['--enable-unsafe-swiftshader'])
 p=b.new_page(viewport={'width':1366,'height':768},reduced_motion='reduce')
 errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.goto(Path('Cinema.html').resolve().as_uri())
 p.wait_for_timeout(650)
 assert not errors,errors
 assert not p.locator('#field').is_hidden()
 p.screenshot(path='Exterior.png',full_page=True)
 p.locator('#views button').nth(1).click()
 p.wait_for_timeout(400)
 p.screenshot(path='Service.png',full_page=True)
 p.click('#plus');p.click('#plus')
 assert p.inner_text('#scale')=='150%'
 p.click('#pan')
 m=p.mouse
 m.move(680,265);m.down();m.move(730,245);m.up()
 p.wait_for_timeout(450)
 p.screenshot(path='Inspection.png',full_page=True)
 p.click('#scale');assert p.inner_text('#scale')=='100%'
 m.move(680,265);m.wheel(0,-100);p.wait_for_timeout(300)
 assert p.inner_text('#scale')=='114%'
 p.click('#zero');p.click('#minus');assert p.inner_text('#scale')=='75%'
 p.click('#scale')
 p.locator('#views button').nth(2).click()
 p.wait_for_timeout(400);p.screenshot(path='Exploded.png',full_page=True)
 p.click('#explain');assert p.locator('#phaseRows tr').count()==3
 p.screenshot(path='Diagnostics.png');p.click('#dismiss')
 p.click('#details');p.click('#close')
 p.locator('#views button').first.click()
 p.set_viewport_size({'width':390,'height':840})
 p.wait_for_timeout(400)
 p.screenshot(path='Mobile.png',full_page=True)
 assert p.evaluate('document.body.scrollWidth')<=390
 for n in range(9):
  rows=p.evaluate('(n)=>{probe=Math.floor(n/3);cycle=n%3;choose();return run.s}',n)
  for idx in [0,25,90,499,500,640,1000,1499]:
   data=p.evaluate('(idx)=>{seek(idx);return ["rolling","noise","rate","integrity"].map(id=>document.getElementById(id).textContent)}',idx)
   window=[4720*b/(a-b) for _,a,b in rows[max(idx-49,idx//500*500+25):idx+1]]
   assert data[0]==(f'{st.mean(window):,.2f} Ω' if window else 'Settling'),data
   if len(window)>1:
    assert data[1]==f'{st.stdev(window):,.2f} Ω' and data[2]=='50.00 Hz',data
   assert data[3]=='0 timing gaps · 0 invalid'
 assert not errors,errors
 print('Passed model zoom, pan, reset, controls, layout, 72 diagnostic checks')
 b.close()
