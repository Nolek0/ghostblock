"""Functional check: with the extension, every ad frame's content must be invisible."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run
from playwright.sync_api import sync_playwright
run.serve()
AD = ('doubleclick.net', 'googlesyndication.com', 'adtrafficquality.google', 'amazon-adsystem.com')
with sync_playwright() as pw:
    for with_ext in (False, True):
        args = [f'--disable-extensions-except={run.EXT}', f'--load-extension={run.EXT}'] if with_ext else []
        ctx = pw.chromium.launch_persistent_context(tempfile.mkdtemp(), channel='chromium', headless=True, args=args)
        page = ctx.new_page()
        page.goto(f'http://127.0.0.1:{run.PORT}/detect.html')
        page.wait_for_function('window.__done === true', timeout=60000)
        print('\n== with extension ==' if with_ext else '\n== clean ==')
        for f in page.frames[1:]:
            if any(d in f.url for d in AD):
                try: op = f.evaluate('getComputedStyle(document.documentElement).opacity')
                except Exception as e: op = 'ERR'
                print(f'  opacity={op:<4} {f.url[:95]}')
        ctx.close()
