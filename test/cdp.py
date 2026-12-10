"""Tiny raw-CDP helper (Playwright deadlocks with this extension's service worker)."""
import json, os, subprocess, tempfile, threading, time, urllib.request
import websocket
CH = os.path.expanduser('~/Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')

class Session:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=30)
        self.i, self.results, self.events, self.lock = 0, {}, [], threading.Condition()
        threading.Thread(target=self._loop, daemon=True).start()
    def _loop(self):
        while True:
            try: m = json.loads(self.ws.recv())
            except Exception: return
            with self.lock:
                if 'id' in m: self.results[m['id']] = m
                else: self.events.append(m)
                self.lock.notify_all()
    def call(self, method, timeout=30, **params):
        with self.lock:
            self.i += 1; i = self.i
        self.ws.send(json.dumps({'id': i, 'method': method, 'params': params}))
        end = time.time() + timeout
        with self.lock:
            while i not in self.results:
                if not self.lock.wait(max(0.01, end - time.time())) and time.time() > end: raise TimeoutError(method)
            m = self.results.pop(i)
        if 'error' in m and os.environ.get('CDP_ERRORS'): print('   CDP error', method, m['error'])
        return m.get('result', {})
    def js(self, expr, timeout=30):
        r = self.call('Runtime.evaluate', timeout=timeout, expression=expr, returnByValue=True, awaitPromise=True)
        return r.get('result', {}).get('value')
    def take_events(self):
        with self.lock:
            ev, self.events = self.events, []
        return ev

class Browser:
    def __init__(self, ext=None, port=9370, extra=()):
        args = [CH, '--headless', f'--remote-debugging-port={port}', f'--user-data-dir={tempfile.mkdtemp()}', '--no-first-run',
                '--window-size=1280,900', *extra]
        # --disable-extensions-except also switches off Chrome's built-in component extensions,
        # which by itself changes how YouTube's ad player behaves: load the extension alone.
        if ext: args += [f'--load-extension={ext}']
        self.port = port
        self.proc = subprocess.Popen(args + ['about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try: self.targets(); break
            except Exception: time.sleep(0.1)
        time.sleep(1.5)
    def targets(self):
        return json.load(urllib.request.urlopen(f'http://127.0.0.1:{self.port}/json/list'))
    def page(self):
        return Session([t for t in self.targets() if t['type'] == 'page'][0]['webSocketDebuggerUrl'])
    def close(self):
        self.proc.terminate()
        try: self.proc.wait(5)
        except Exception: self.proc.kill()
