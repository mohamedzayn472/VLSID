from pathlib import Path
from playwright.sync_api import sync_playwright
import os
os.chdir(Path(__file__).resolve().parent)
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
 page=b.new_page(viewport={'width':1366,'height':768})
 page.on('pageerror',lambda e:print('ERROR',e))
 page.on('console',lambda e:print(e.text[:180]) if e.type in ('warning','error') else None)
 page.goto(Path('Cinema.html').resolve().as_uri())
 page.wait_for_timeout(750)
 print(page.evaluate('[document.body.scrollHeight,document.querySelector("#field").hidden]'))
 page.screenshot(path='Exterior.png',full_page=True)
 for j,name in [(1,'Service'),(2,'Exploded')]:
    page.locator('#views button').nth(j).click()
    page.wait_for_timeout(1700)
    page.screenshot(path=name+'.png',full_page=True)
 page.set_viewport_size({'width':390,'height':840})
 page.locator('#views button').first.click()
 page.wait_for_timeout(1700)
 page.screenshot(path='Mobile.png',full_page=True)
 b.close()
