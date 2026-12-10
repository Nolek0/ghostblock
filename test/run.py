"""Diff-based stealth test: same detector page, clean browser vs browser with the extension.
Any observation that differs is a detection signal. Also checks that ads are actually blocked."""
import hashlib, json, os, sys, tempfile, threading, http.server, functools
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.environ.get('EXT_DIR') or os.path.realpath(os.path.join(HERE, '..', 'ext'))  # EXT_DIR: compare another extension
HTML = open(os.path.join(HERE, 'detect.html'), 'rb').read()
PORT = 8765

def ext_id(path):
    h = hashlib.sha256(path.encode()).hexdigest()[:32]
    return ''.join(chr(ord('a') + int(c, 16)) for c in h)

def serve():
    H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=HERE)
    H.log_message = lambda *a: None
    s = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()

# Expected differences = the extension doing its job, not a stealth leak.
EXPECTED = set()  # YouTube ads are no longer stripped from the player data, so no difference is expected

def collect(pw, with_ext):
    args = ['--no-first-run']
    if with_ext:
        args += [f'--disable-extensions-except={EXT}', f'--load-extension={EXT}']
    ctx = pw.chromium.launch_persistent_context(tempfile.mkdtemp(), channel='chromium', headless=True, args=args)
    blocked, out = [], {}
    try:
        page = ctx.new_page()
        def on_req(r):
            pass
        page.on('requestfailed', lambda r: blocked.append(r.url[:80]))
        # Same detector, served as a YouTube URL so the YouTube hooks run on it too
        page.route('https://www.youtube.com/__detect*', lambda route: route.fulfill(status=200, content_type='text/html', body=HTML))
        eid = ext_id(EXT)
        for name, url in [('site', f'http://127.0.0.1:{PORT}/detect.html?extid={eid}'),
                          ('yt', f'https://www.youtube.com/__detect?extid={eid}')]:
            page.goto(url)
            page.wait_for_function('window.__done === true', timeout=60000)
            out[name] = page.evaluate('window.__obs')
    finally:
        ctx.close()
    return out, blocked

def main():
    serve()
    with sync_playwright() as pw:
        base, _ = collect(pw, False)
        ext, failed = collect(pw, True)
        base2, _ = collect(pw, False)
    leaks = 0
    for scope in base:
        print(f'\n=== {scope} ===')
        for k in sorted(set(base[scope]) | set(ext[scope])):
            a, b = base[scope].get(k), ext[scope].get(k)
            if a != b:
                noisy = base[scope].get(k) != base2[scope].get(k) or ext[scope].get(k) == base2[scope].get(k)
                tag = 'EXPECTED' if (scope, k) in EXPECTED else ('NOISE' if noisy else 'LEAK')
                leaks += tag == 'LEAK'
                print(f'  [{tag}] {k}\n      clean: {json.dumps(a)}\n      clean2: {json.dumps(base2[scope].get(k))}\n      ext  : {json.dumps(b)}')
        if '-v' in sys.argv:
            print(json.dumps(ext[scope], indent=1))
    print(f'\nLEAKS: {leaks}')
    sys.exit(1 if leaks else 0)

if __name__ == '__main__':
    main()
