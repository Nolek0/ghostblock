"""Ask Chrome itself (declarativeNetRequest.isRegexSupported) whether regexes fit its 2 KB limit.
Usage: python test/regex_check.py            -> checks every regexFilter in ext/rules.json
       python test/regex_check.py RX [RX..]  -> checks the given regexes (case-sensitive and not)"""
import hashlib, json, os, subprocess, sys, tempfile, time, urllib.request
import websocket
HERE = os.path.dirname(os.path.abspath(__file__)); EXT = os.path.join(os.path.dirname(HERE), 'ext')
CH = os.path.expanduser('~/Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
port = 9361
EID = ''.join(chr(ord('a') + int(c, 16)) for c in hashlib.sha256(EXT.encode()).hexdigest()[:32])  # unpacked extension id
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
    ws = websocket.create_connection(sw[0]['webSocketDebuggerUrl'], timeout=20)
    for i in range(50):  # wait until the worker's extension APIs are up
        ws.send(json.dumps({'id': 1000 + i, 'method': 'Runtime.evaluate', 'params': {'expression': 'typeof chrome !== "undefined" && !!chrome.declarativeNetRequest', 'returnByValue': True}}))
        while True:
            m = json.loads(ws.recv())
            if m.get('id') == 1000 + i: break
        if m['result']['result'].get('value') is True: break
        time.sleep(0.2)
    def check(rx, cs):
        ws.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate', 'params': {'expression':
            f'chrome.declarativeNetRequest.isRegexSupported({{regex: {json.dumps(rx)}, isCaseSensitive: {str(cs).lower()}}}).then(r => JSON.stringify(r))',
            'awaitPromise': True, 'returnByValue': True}}))
        while True:
            m = json.loads(ws.recv())
            if m.get('id') == 1:
                res = m['result']
                if 'value' not in res['result']: raise SystemExit('evaluate failed: ' + json.dumps(res)[:400] + ' sw=' + sw[0]['url'])
                return json.loads(res['result']['value'])
    if len(sys.argv) > 1:
        for rx in sys.argv[1:]:
            print(f'{"ok " if check(rx, True)["isSupported"] else "NO "} cs   {"ok " if check(rx, False)["isSupported"] else "NO "} ci   {rx}')
    else:
        bad = 0
        for r in json.load(open(os.path.join(EXT, 'rules.json'))):
            c = r['condition']
            if 'regexFilter' in c:
                res = check(c['regexFilter'], c.get('isUrlFilterCaseSensitive', False))
                bad += not res['isSupported']
                print(f'  rule {r["id"]:>3}: {"OK" if res["isSupported"] else "REJECTED " + res.get("reason", "")}  {c["regexFilter"]}')
        print('REJECTED REGEX RULES:', bad)
        sys.exit(1 if bad else 0)
finally:
    proc.terminate()
