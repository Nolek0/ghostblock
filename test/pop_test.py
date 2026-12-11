"""Popunder / tab-under / forced-redirect scenarios, clean vs extension.
Raw CDP (no Playwright: it deadlocks with extension service workers)."""
import json, os, subprocess, sys, tempfile, time, urllib.request
import websocket
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run
run.serve()
CH = os.path.expanduser('~/Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
B = 'http://127.0.0.1:8765'
CASES = [  # name, query, element to click, tabs expected WITH the extension
    ('popunder on same-tab link', 'popunder', '#same',  ['target']),
    ('popunder on plain text',    'popunder', '#txt',   ['pop']),
    ('tab-under',                 'tabunder', '#same',  ['target']),
    ('forced redirect to .cfd',   'redirect', None,     ['pop']),
    ('legit target=_blank link',  'none',     '#blank', ['legit', 'pop']),
    ('legit sign-in popup button','none',     '#btn',   ['oauth', 'pop']),
    ('Gmail-style redirect link', 'none',     '#gm',    ['legit', 'pop']),
    ('third-party redirect link', 'none',     '#rd',    ['legit', 'pop']),
    # ad pages blocked by the network rules: never leave Chrome's "blocked" page behind
    ('fake download, new tab',    'none',     '#adb',   ['pop']),
    ('fake download, same tab',   'none',     '#ads',   ['pop']),
    ('fake download, 2 clicks',   'none',     '#ads*2', ['pop']),
    ('popup straight to ad site', 'adpop',    '#txt',   ['pop']),
    ('popup via relay page',      'adrelay',  '#txt',   ['pop']),
    ('opened site bounces to ad', 'none',     '#bl',    ['bounce', 'pop']),
]
def name_of(u):
    if 'pop.html' in u: return 'pop'
    if '127.0.0.1' in u or 'localhost' in u: return u.split('/')[-1].split('.')[0].split('?')[0]
    return u[:30]
class Tab:
    def __init__(self, ws_url): self.ws = websocket.create_connection(ws_url, timeout=15); self.i = 0
    def call(self, method, **params):
        self.i += 1; self.ws.send(json.dumps({'id': self.i, 'method': method, 'params': params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('id') == self.i: return m.get('result', {})
    def js(self, expr): return self.call('Runtime.evaluate', expression=expr, returnByValue=True).get('result', {}).get('value')
def targets(port):
    return [t for t in json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list')) if t['type'] == 'page']
mode = os.environ.get('MODE', 'both')
for with_ext in {'ext': (True,), 'clean': (False,)}.get(mode, (False, True)):
    port = 9333 + with_ext
    args = [CH, '--headless', f'--remote-debugging-port={port}', f'--user-data-dir={tempfile.mkdtemp()}', '--no-first-run', '--window-size=1280,900', '--host-resolver-rules=MAP *.test 127.0.0.1, MAP werefilledwit.org 127.0.0.1', 'about:blank']
    if with_ext: args += [f'--disable-extensions-except={run.EXT}', f'--load-extension={run.EXT}']
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try: targets(port); break
        except Exception: time.sleep(0.2)
    time.sleep(1.5)
    print('\n== WITH EXTENSION' if with_ext else '\n== CLEAN', flush=True)
    ok = 0
    for name, q, sel, exp in [c for c in CASES if any(o in c[0] for o in os.environ.get('ONLY', '').split('|'))]:
        try:
            ts = targets(port)
            for t in ts[1:]: urllib.request.urlopen(f'http://127.0.0.1:{port}/json/close/{t["id"]}')
            tab = Tab(ts[0]['webSocketDebuggerUrl'])
            tab.call('Page.navigate', url=B + '/target.html'); time.sleep(0.8)
            tab.js("document.cookie = 'r=; max-age=0; path=/'")
            tab.call('Page.navigate', url=B + '/pop.html?s=' + q); time.sleep(1.2)
            sel, _, times = (sel or '').partition('*')
            for n in range(int(times or 1) if sel else 0):
                if n: time.sleep(2.5)
                r = tab.js(f'(() => {{ const r = document.querySelector("{sel}").getBoundingClientRect(); return [r.x, r.y, r.height]; }})()')
                x, y = r[0] + 10, r[1] + r[2] / 2
                if os.environ.get('TRACE'): print('      click', sel, (round(x), round(y)), 'viewport', tab.js('[innerWidth, innerHeight]'), 'hits', tab.js(f'(document.elementFromPoint({x}, {y}) || {{}}).id'), flush=True)
                for typ in ('mousePressed', 'mouseReleased'):
                    tab.call('Input.dispatchMouseEvent', type=typ, x=x, y=y, button='left', clickCount=1)
            if os.environ.get('TRACE'):   # TRACE=1: which tabs exist, every half second
                step = float(os.environ.get('TRACE')) if os.environ.get('TRACE') not in ('', '1') else 0.5
                for k in range(int(3.5 / step)):
                    time.sleep(step); print(f'      {step * (k + 1):.1f}s', [t['url'].replace('http://', '')[:45] for t in targets(port)], flush=True)
            else:
                time.sleep(3.5)
            tab.ws.close()
            tabs = sorted(name_of(t['url']) for t in targets(port))
            good = tabs == sorted(exp); ok += good
            print(f'  {"OK  " if good else "--  "} {name:<28} tabs={tabs}', flush=True)
        except Exception as e:
            print('  ERR ', name, repr(e)[:160], flush=True)
    print(f'  {ok}/{len(CASES)} match the "with extension" expectation', flush=True)
    proc.terminate(); proc.wait()
