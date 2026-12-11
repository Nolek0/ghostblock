"""Popup: screenshots + every switch really changes what the extension does.
Saves screenshots to the folder given as first argument (default: test/shots)."""
import base64, hashlib, json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run
from cdp import Browser, Session
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shots')
os.makedirs(OUT, exist_ok=True)
run.serve()
EID = run.ext_id(run.EXT)
br = Browser(run.EXT, port=9395, extra=['--host-resolver-rules=MAP *.test 127.0.0.1, MAP werefilledwit.org 127.0.0.1', '--enable-unsafe-extension-debugging'])
fails = 0
def check(name, ok, detail=''):
    global fails
    fails += not ok
    print(f'  {"OK  " if ok else "FAIL"} {name} {detail}', flush=True)
try:
    sw = Session([t for t in br.targets() if t['type'] == 'service_worker' and EID in t['url']][0]['webSocketDebuggerUrl'])
    for _ in range(50):
        if sw.js('typeof chrome !== "undefined" && !!chrome.scripting') is True: break
        time.sleep(0.2)
    time.sleep(1)
    state = lambda: sw.js('''(async () => ({
        rulesets: await chrome.declarativeNetRequest.getEnabledRulesets(),
        scripts: (await chrome.scripting.getRegisteredContentScripts()).map(s => s.id + (s.excludeMatches ? '(-' + s.excludeMatches.length + ')' : '')),
        dynamic: (await chrome.declarativeNetRequest.getDynamicRules()).map(r => r.action.type + ':' + (r.condition.requestDomains || []).join('|') + (r.condition.initiatorDomains ? '<' + r.condition.initiatorDomains.join('|') : '')),
        settings: (await chrome.storage.local.get('settings')).settings || null }))()''')
    st = state(); print('at install:', st)
    check('rules on, scripts registered after install', st['rulesets'] == ['net'] and sorted(st['scripts']) == ['gb-adframe', 'gb-yt'])

    page = br.page(); page.call('Page.enable'); page.call('Network.enable')
    def ad_redirect():
        # the page sends itself to a listed ad domain (werefilledwit.org, mapped to the test server)
        page.call('Page.navigate', url='http://news.test:8765/pop.html?s=none'); time.sleep(1.5)
        page.js("location.href = 'http://werefilledwit.org:8765/ad.html?nav'"); time.sleep(2)
        return page.js('location.host')   # ad host: the ad page opened / news.test: blocked and put back
    def neutralized_on_reload():
        page.take_events(); page.call('Page.navigate', url='http://news.test:8765/pop.html?s=none'); time.sleep(2.5)
        return sum(1 for e in page.take_events() if e.get('method') == 'Network.requestWillBeSent'
                   and e['params'].get('redirectResponse') and e['params']['request']['url'].startswith('chrome-extension://')
                   and e['params']['redirectResponse']['url'].startswith('http'))  # the ad URL itself, not the 2nd hop
    page.call('Page.navigate', url='http://news.test:8765/pop.html?s=popunder'); time.sleep(2)
    # a popunder on plain text, to have something to count
    r = page.js('(() => { const r = document.querySelector("#txt").getBoundingClientRect(); return [r.x, r.y, r.height]; })()')
    for typ in ('mousePressed', 'mouseReleased'):
        page.call('Input.dispatchMouseEvent', type=typ, x=r[0] + 10, y=r[1] + r[2] / 2, button='left', clickCount=1)
    time.sleep(3)
    tab_id = sw.js('chrome.tabs.query({}).then(ts => ts.find(t => (t.url || "").includes("news.test")).id)')

    def open_popup(scheme='dark'):
        req = urllib.request.Request(f'http://127.0.0.1:{br.port}/json/new?chrome-extension://{EID}/popup.html?tab={tab_id}', method='PUT')
        t = json.load(urllib.request.urlopen(req))
        p = Session(t['webSocketDebuggerUrl'])
        p.call('Emulation.setDeviceMetricsOverride', width=320, height=640, deviceScaleFactor=2, mobile=False)
        p.call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-color-scheme', 'value': scheme}])
        p.call('Page.reload'); time.sleep(1.5)
        return p, t['id']
    def shot(p, name):
        h = p.js('document.documentElement.scrollHeight')
        png = p.call('Page.captureScreenshot', format='png', clip={'x': 0, 'y': 0, 'width': 320, 'height': h, 'scale': 1}, captureBeyondViewport=True)
        open(os.path.join(OUT, name), 'wb').write(base64.b64decode(png['data']))
    def close(tid): urllib.request.urlopen(f'http://127.0.0.1:{br.port}/json/close/{tid}')
    txt = lambda p, i: p.js(f'document.getElementById("{i}").textContent')

    p, tid = open_popup('dark'); shot(p, '1_dark_on.png')
    check('popup shows the site', txt(p, 'host') == 'news.test', repr(txt(p, 'host')))
    check('counts the popunder it closed', txt(p, 'sPopups') == '1', repr(txt(p, 'sPopups')))
    print('    blocked on page shown as', repr(txt(p, 'sBlocked')))
    close(tid)
    p, tid = open_popup('light'); shot(p, '2_light_on.png'); close(tid)

    # the real thing: click the toolbar icon (grants activeTab, so the per-page count can be read)
    b = Session(json.load(urllib.request.urlopen(f'http://127.0.0.1:{br.port}/json/version'))['webSocketDebuggerUrl'])
    tt = [t for t in b.call('Target.getTargets', filter=[{'type': 'tab', 'exclude': False}])['targetInfos'] if 'news.test' in t['url']][0]
    b.call('Extensions.triggerAction', id=EID, targetId=tt['targetId']); time.sleep(2)
    pops = [t for t in br.targets() if t['url'].endswith('popup.html')]
    if pops:
        rp = Session(pops[0]['webSocketDebuggerUrl']); time.sleep(0.5)
        check('icon click opens popup, counts the 3 ad scripts on the page', txt(rp, 'sBlocked') == '3', repr(txt(rp, 'sBlocked')))
        rp.js('window.close()')
    else:
        check('icon click opens popup', False)

    p, tid = open_popup('dark')
    p.js('document.getElementById("site").click()'); time.sleep(1.5)
    st = state(); shot(p, '3_site_paused.png')
    check('pause on this site -> allow rules for news.test', st['dynamic'] == ['allowAllRequests:news.test', 'allow:<news.test'], str(st['dynamic']))
    check('pause on this site -> YouTube script excludes it', 'gb-yt(-2)' in st['scripts'], str(st['scripts']))
    check('reload banner shown', p.js('!document.getElementById("reload").hidden') is True)
    n = neutralized_on_reload()
    check('paused site: page reloads with its ad scripts untouched', n == 0, f'{n} neutralized')
    h = ad_redirect()
    check('paused site: its ad redirect opens normally (no blocked page)', h == 'werefilledwit.org:8765', h)
    p.js('document.getElementById("site").click()'); time.sleep(1.5)
    st = state()
    check('resume on this site -> no dynamic rule', st['dynamic'] == [], str(st['dynamic']))
    n = neutralized_on_reload()
    check('resumed site: the 3 ad scripts are neutralized again', n == 3, f'{n} neutralized')
    h = ad_redirect()
    check('resumed site: ad redirect blocked, page put back', h == 'news.test:8765', h)

    p.js('document.getElementById("master").click()'); time.sleep(1.5)
    st = state(); shot(p, '4_master_off.png')
    check('master off -> network rules off', st['rulesets'] == [], str(st['rulesets']))
    check('master off -> no page scripts registered', st['scripts'] == [], str(st['scripts']))
    n = neutralized_on_reload()
    check('master off: page reloads with its ad scripts untouched', n == 0, f'{n} neutralized')
    p.js('document.getElementById("master").click()'); time.sleep(1.5)
    st = state()
    check('master on again -> all back', st['rulesets'] == ['net'] and sorted(st['scripts']) == ['gb-adframe', 'gb-yt'], str(st))

    p.js('document.getElementById("opt-youtube").click()'); time.sleep(1.5)
    st = state()
    check('YouTube option off -> only ad-frame script', st['scripts'] == ['gb-adframe'], str(st['scripts']))
    p.js('document.getElementById("opt-youtube").click()'); time.sleep(1.5)
    p.js('document.getElementById("opt-popups").click()'); time.sleep(1.0)
    st = state()
    check('popups option saved', st['settings']['popups'] is False)
    check('popups off -> ad pages allowed (no blocked page)', st['dynamic'] == ['allow:'], str(st['dynamic']))
    h = ad_redirect()
    check('popups off: ad redirect opens normally', h == 'werefilledwit.org:8765', h)
    p.js('document.getElementById("opt-popups").click()'); time.sleep(1.0)
    st = state()
    check('popups option restored', st['settings']['popups'] is True and st['dynamic'] == [], str(st['dynamic']))
    close(tid)
finally:
    br.close()
print('FAILURES:', fails)
sys.exit(1 if fails else 0)
