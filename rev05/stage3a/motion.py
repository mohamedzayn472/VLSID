from pathlib import Path
from playwright.sync_api import sync_playwright
p=Path(__file__).resolve().parent
with sync_playwright() as pw:
 b=pw.chromium.launch()
 c=b.new_context(viewport={'width':1366,'height':980},record_video_dir=str(p/'build'),record_video_size={'width':1366,'height':980})
 page=c.new_page()
 page.goto((p/'Preview.html').as_uri())
 page.select_option('select','4')
 page.click('#restart')
 page.wait_for_timeout(3200)
 page.click('#res')
 page.wait_for_timeout(2600)
 page.locator('#cycles button').first.click()
 page.wait_for_timeout(2200)
 page.click('#details')
 page.wait_for_timeout(1700)
 c.close()
 page.video.save_as(p/'media/Walkthrough.webm')
 b.close()
