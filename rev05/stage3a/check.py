from playwright.sync_api import sync_playwright
from pathlib import Path
from PIL import Image
p=Path(__file__).resolve().parent
(p/'build').mkdir(exist_ok=True)
with sync_playwright() as w:
 b=w.chromium.launch()
 page=b.new_page(viewport={'width':1440,'height':900})
 errors=[]
 page.on('pageerror',lambda err:errors.append(err))
 page.goto((p/'Preview.html').as_uri())
 page.wait_for_timeout(200)
 page.screenshot(path=str(p/'build/desk.png'),full_page=True)
 im=Image.open(p/'build/desk.png');im.thumbnail((940,700));im.save(p/'build/small.png')
 for width in [375,550,660,861,1024,1440]:
    page.set_viewport_size({'width':width,'height':850})
    assert page.evaluate('document.documentElement.scrollWidth')<=width,width
    if width==375:page.screenshot(path=str(p/'build/mobile.png'),full_page=True)
 page.set_viewport_size(dict(width=1366,height=768))
 page.wait_for_timeout(120)
 assert page.locator('#play').bounding_box()['y']<720
 page.screenshot(path=str(p/'build/laptop.png'))
 page.click('#res')
 for n in range(3):
    page.locator('.specimen').nth(n).click()
    for j in range(3):
        page.locator('#cycles button').nth(j).click()
        assert page.evaluate('run.cycle')==j+1
        assert page.evaluate('run.name')=='N0'+str(n+1)
 page.click('#restart');page.wait_for_timeout(250);page.click('#play')
 assert page.evaluate('i')>1
 page.click('#details');page.click('#close')
 with page.expect_download() as d:page.click('#csv')
 assert len(Path(d.value.path()).read_text().splitlines())==1501
 assert not errors,errors
 b.close()
print('Passed responsive, interaction and export checks')
