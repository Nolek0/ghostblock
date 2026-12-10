"""Ask Chrome's own rule matcher (declarativeNetRequest.testMatchOutcome, unpacked extensions only)
which loaded rule would fire for typical ad URLs and for normal URLs that must stay untouched."""
import hashlib, json, os, subprocess, sys, tempfile, time, urllib.request
import websocket
HERE = os.path.dirname(os.path.abspath(__file__)); EXT = os.path.join(os.path.dirname(HERE), 'ext')
CH = os.path.expanduser('~/Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
EID = ''.join(chr(ord('a') + int(c, 16)) for c in hashlib.sha256(EXT.encode()).hexdigest()[:32])
SITE = 'https://nxbrew.net'
H = '0123456789abcdef0123456789abcdef'
CASES = [  # url, resource type, should a rule fire?
    (f'https://pl24999848.profitablecpmrate.com/22/{H}', 'script', True),   # listed domain
    (f'https://adhost-test.org/22/{H}', 'script', True),                   # Adsterra banner shape, unknown domain
    (f'https://adhost-test.org/{H}/invoke.js', 'script', True),            # Adsterra native shape
    (f'https://adhost-test.org/{H}/invoke.js', 'sub_frame', True),
    (f'https://adhost-test.org/a1/b2/c3/{H}.js', 'script', True),          # Adsterra popunder shape
    ('https://pn.randomad-test.com/twgoq8TDpez91/87978', 'script', True),  # push/popunder loader shape
    ('https://zqxjkv.cfd/land?x=1', 'main_frame', True),                   # throwaway TLD, pushed by the page
    ('https://cdn.rtmark.net/x.js', 'script', True),
    ('https://code.jquery.com/jquery-3.7.1.min.js', 'script', False),
    ('https://cdnjs.cloudflare.com/ajax/libs/lodash.js/4.17.21/lodash.min.js', 'script', False),
    ('https://www.google.com/recaptcha/api.js', 'script', False),
    ('https://challenges.cloudflare.com/turnstile/v0/api.js', 'script', False),
    (f'https://cdn.example-site.com/assets/{H}.js', 'script', False),       # hashed bundle name, no /xx/xx/xx/
    ('https://www.youtube.com/embed/dQw4w9WgXcQ', 'sub_frame', False),
    ('https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js', 'script', False),  # left alone on purpose (stealth)
    # YouTube pages: nothing blocked (its ads play muted/hidden; failed ad pings are how it spots blockers)
    ('https://googleads.g.doubleclick.net/pagead/viewthroughconversion/1/', 'image', False, 'https://www.youtube.com'),
    ('https://www.youtube.com/api/stats/ads?ver=2', 'ping', False, 'https://www.youtube.com'),
    ('https://www.youtube.com/pagead/adview?ai=x', 'image', False, 'https://www.youtube.com'),
    ('https://googleads.g.doubleclick.net/pagead/viewthroughconversion/1/', 'image', True),  # same pixel elsewhere
]
port = 9362
proc = subprocess.Popen([CH, '--headless', f'--remote-debugging-port={port}', f'--user-data-dir={tempfile.mkdtemp()}', '--no-first-run',
                         f'--disable-extensions-except={EXT}', f'--load-extension={EXT}', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    sw = None
    for _ in range(50):
        time.sleep(0.2)
        try:
            sw = [t for t in json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list')) if t['type'] == 'service_worker' and EID in t['url']]
            if sw: break
        except Exception: pass
    ws = websocket.create_connection(sw[0]['webSocketDebuggerUrl'], timeout=20); n = [0]
    def ev(expr):
        n[0] += 1; ws.send(json.dumps({'id': n[0], 'method': 'Runtime.evaluate', 'params': {'expression': expr, 'awaitPromise': True, 'returnByValue': True}}))
        while True:
            m = json.loads(ws.recv())
            if m.get('id') == n[0]: return m['result']
    for _ in range(50):
        if ev('typeof chrome !== "undefined" && !!chrome.declarativeNetRequest')['result'].get('value') is True: break
        time.sleep(0.2)
    bad = 0
    for url, typ, want, *ini in CASES:
        r = ev(f'chrome.declarativeNetRequest.testMatchOutcome({json.dumps({"url": url, "type": typ, "initiator": ini[0] if ini else SITE, "tabId": -1})})'
               '.then(o => JSON.stringify(o.matchedRules.map(m => m.ruleId)), e => "ERR " + e.message)')
        got = r['result'].get('value')
        fired = got not in (None, '[]') and not str(got).startswith('ERR')
        ok = fired == want and not str(got).startswith('ERR'); bad += not ok
        print(f'  {"OK " if ok else "BAD"} {"block" if want else "pass "} {typ:<10} rules={got}  {url}')
    print('MISMATCHES:', bad)
    sys.exit(1 if bad else 0)
finally:
    proc.terminate()
