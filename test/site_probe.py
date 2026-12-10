"""Real-site probe: third-party requests by domain/type, ad-looking elements, popups on click."""
import os, sys, tempfile, json, time, collections
from urllib.parse import urlparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run
from playwright.sync_api import sync_playwright
url = sys.argv[1]; with_ext = '--ext' in sys.argv; shot = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else None
site = urlparse(url).hostname.split('.')[-2]
with sync_playwright() as pw:
    args = ['--disable-blink-features=AutomationControlled'] + ([f'--disable-extensions-except={run.EXT}', f'--load-extension={run.EXT}'] if with_ext else [])
    ctx = pw.chromium.launch_persistent_context(tempfile.mkdtemp(), channel='chromium', headless=True, args=args,
                                                 viewport={'width': 1366, 'height': 900}, locale='fr-FR', ignore_default_args=['--enable-automation'],
                                                 user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36')
    reqs = collections.defaultdict(set); failed = collections.Counter(); popups = []
    ctx.on('request', lambda r: site not in (urlparse(r.url).hostname or '') and r.url.startswith('http') and reqs[urlparse(r.url).hostname].add(r.resource_type))
    ctx.on('requestfailed', lambda r: failed.update([urlparse(r.url).hostname]))
    ctx.on('page', lambda p: popups.append(p))
    page = ctx.new_page()
    page.goto(url, wait_until='domcontentloaded', timeout=60000)
    time.sleep(10)
    if shot: page.screenshot(path=shot + '_1.png')
    ads = page.evaluate('''() => {
      const out = [];
      for (const el of document.querySelectorAll('iframe, ins, img, a[target=_blank], div[id], div[class]')) {
        const r = el.getBoundingClientRect(); if (r.width < 100 || r.height < 50) continue;
        const s = (el.src || el.href || '') + ' ' + el.id + ' ' + el.className;
        if (el.tagName === 'IFRAME' || /ad|banner|sponsor|aliexpress|native|promo/i.test(s))
          out.push([el.tagName, Math.round(r.width) + 'x' + Math.round(r.height), Math.round(r.top), (el.id || '').slice(0,30), String(el.className).slice(0,40), (el.src || el.href || '').slice(0,110)].join(' | '));
      }
      return out.slice(0, 40);
    }''')
    scripts = page.evaluate('''() => [...document.scripts].map(s => s.src ? s.src.slice(0,120) : 'INLINE:' + s.textContent.length + ':' + s.textContent.slice(0,90).replace(/\\s+/g,' '))''')
    # click like a user on a post link
    before = len(popups)
    try:
        page.mouse.click(780, 525); time.sleep(5)
    except Exception as e: print('click err', e)
    print('=== THIRD-PARTY DOMAINS'); [print(f'  {h:<45} {sorted(t)} {"FAILED x%d" % failed[h] if failed[h] else ""}') for h, t in sorted(reqs.items())]
    print('=== AD-LOOKING ELEMENTS'); [print('  ', a) for a in ads]
    print('=== SCRIPTS'); [print('  ', s) for s in scripts]
    print('=== POPUPS after click:', [p.url[:120] for p in popups[before:]], ' main now:', page.url[:100])
    if shot: page.screenshot(path=shot + '_2.png')
    ctx.close()
