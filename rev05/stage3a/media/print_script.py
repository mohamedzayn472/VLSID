from html import escape
from pathlib import Path
from playwright.sync_api import sync_playwright
p=Path(__file__).resolve().parent
parts=(p/'Script.md').read_text(encoding='utf8').split('## ')[1:]
html="""<!doctype html><meta charset="utf-8"><style>@page{size:A4;margin:17mm 19mm}body{font:11pt/1.42 'Segoe UI';color:#19354a;margin:0}header{display:flex;justify-content:space-between;background:#132a40;color:white;padding:12px 18px;letter-spacing:.12em;font-weight:bold}section{break-before:page}section:first-of-type{break-before:auto}h2{font-size:15pt;margin:22px 0 7px;color:#13485b}p{margin:8px 0}aside{border-left:3px solid #ff9349;background:#fff3e8;padding:9px;font-size:10pt}small{font-size:10pt;color:#425c74}</style>"""
for i,group in enumerate(([0,1],[2,3],[4,5],[6,7],[8,9,10],[11,12,13],[14,15])):
    html+=f'<section><header>THERMOSEAL　/　SHOOTING SCRIPT<span>0{i+1}　/　07</span></header>'
    if i==0:html+='<p>Read the large text. Use one fallback only when needed. Keep the source visible. Allow pauses for each action. End credits by 09:50 for a strict ten-minute limit.</p>'
    for index in group:
        lines=parts[index].strip().splitlines()
        html+='<h2>'+escape(lines[0])+'</h2>'
        for l in lines[1:]:
            if not l:continue
            tag='aside' if l.startswith('Fallback') else 'p' if l.startswith('>') else 'small'
            html+=f'<{tag}>'+escape(l.removeprefix('> '))+f'</{tag}>'
    html+='</section>'
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page()
    page.set_content(html)
    page.pdf(path=str(p/'Script.pdf'),prefer_css_page_size=True,print_background=True)
    browser.close()
