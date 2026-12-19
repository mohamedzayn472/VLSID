from pathlib import Path
from playwright.sync_api import sync_playwright
import os
os.chdir(Path(__file__).resolve().parent)
with sync_playwright() as pw:
 for disabled in (True,False):
    b=pw.chromium.launch(args=['--disable-webgl'] if disabled else ['--enable-unsafe-swiftshader'])
    page=b.new_page(viewport={'width':1366,'height':768},reduced_motion="reduce")
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(Path('Cinema.html').resolve().as_uri())
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(1800)
    assert page.evaluate('document.querySelector("#field").hidden')==disabled
    assert page.inner_text('#motion')=='Motion off'
    hash1=page.evaluate("document.querySelector('#atmos').toDataURL()")
    page.wait_for_timeout(150)
    assert page.evaluate("document.querySelector('#atmos').toDataURL()")==hash1
    for j in (1,2,0):
        page.locator('#views button').nth(j).click()
        assert page.locator('#views button').nth(j).get_attribute('aria-pressed')=='true'
        if disabled: assert page.evaluate("document.querySelector('#still').naturalWidth")>0
    page.click('#details');page.click('#close');page.click('#res')
    page.locator('.specimen').nth(0).click()
    page.locator('#cycles button').nth(0).click()
    assert page.evaluate('run.name')=='N01'
    with page.expect_download() as d: page.click('#csv')
    assert len(Path(d.value.path()).read_text().splitlines())==1501
    for width in [360,390,550,768,980,1440]:
        page.set_viewport_size({'width':width,'height':820})
        assert page.evaluate('document.body.scrollWidth')<=width,width
    assert not errors,errors
    b.close()
    print('Passed', 'fallback' if disabled else '3D',flush=True)
