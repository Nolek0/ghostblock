"""Real YouTube: how long until the actual video plays, does YouTube show its anti-adblock
"playback interrupted" notice, and which requests does the extension block there.
Usage: python test/yt_play.py [clean|ext|both] [video ids...]   (EXT_DIR env = other extension folder,
       INJECT env = scripts to inject into a 'clean' run instead of loading the extension)"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import Browser
EXT = os.environ.get('EXT_DIR') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ext')
mode = sys.argv[1] if len(sys.argv) > 1 else 'both'
VIDEOS = sys.argv[2:] or ['65nfbW-27ps', 'kJQP7kiw5Fk', 'JGwWNGJdvx8']
PROBE = r'''(() => {
  const p = document.querySelector('#movie_player'); const v = p && p.querySelector('video');
  const txt = (document.querySelector('ytd-app') || document.body || {}).innerText || '';
  return { ad: !!(p && (p.classList.contains('ad-showing') || p.classList.contains('ad-interrupting'))),
           t: v ? v.currentTime : -1, paused: v ? v.paused : null, rs: v ? v.readyState : -1,
           st: p && p.getPlayerState ? p.getPlayerState() : null,
           dur: v ? v.duration : -1, rate: v ? v.playbackRate : -1, muted: v ? v.muted : null,
           skip: !!document.querySelector('.ytp-skip-ad-button,.ytp-ad-skip-button,.ytp-ad-skip-button-modern'),
           cls: p ? [...p.classList].filter(c => /ad-|playing|paused|buffering|unstarted|ended/.test(c)).join(' ') : '',
           notice: (txt.match(/[^\n]*(se bloque|Experiencing interruptions|lecture.{0,20}interrompue)[^\n]*/i) || [''])[0],
           banner: /Tout refuser|Reject all/i.test(txt),
           enforcement: !!document.querySelector('ytd-enforcement-message-view-model'),
           consent: location.host.startsWith('consent.') };
})()'''
REJECT = r'''(() => { const b = [...document.querySelectorAll('button')].find(b => /Tout refuser|Reject all/i.test(b.innerText)); if (b) { b.click(); return true; } return false; })()'''
# FRESH=1: a new browser (empty profile) per video. YouTube caps ads per session, so after the first
# video of a session it usually shows none, which would hide what happens to ads.
GROUPS = [[v] for v in VIDEOS] if os.environ.get('FRESH') else [VIDEOS]
for with_ext in {'clean': (False,), 'ext': (True,)}.get(mode, (False, True)):
  print('\n######## WITH EXTENSION' if with_ext else '\n######## CLEAN', flush=True)
  for group in GROUPS:
    br = Browser(EXT if with_ext else None, port=9371 + with_ext, extra=['--autoplay-policy=no-user-gesture-required', '--mute-audio', '--lang=fr'])
    try:
        s = br.page(); s.call('Network.enable'); s.call('Page.enable')
        # INJECT="main:path.js,iso:path.js": run scripts like the extension would (MAIN world / isolated world)
        # without loading an extension: in headless Chrome any loaded extension makes YouTube's bot check
        # reject the video streams (403), which hides what the scripts themselves do.
        for item in filter(None, os.environ.get('INJECT', '').split(',')):
            world, path = item.split(':', 1)
            kw = {} if world == 'main' else {'worldName': 'ghostblock'}
            s.call('Page.addScriptToEvaluateOnNewDocument', source=open(path).read(), **kw)
        for dom in ('.youtube.com', '.google.com'):   # "reject all" consent answer, so no cookie banner
            s.call('Network.setCookie', name='SOCS', value='CAI', domain=dom, path='/', secure=True)
        for vid in group:
            s.take_events()
            t0 = time.time(); s.call('Page.navigate', url=f'https://www.youtube.com/watch?v={vid}')
            first_ad = content = ad_end = skip_seen = None; notices = set(); stall_max = 0; last_t = -1; last_move = time.time(); ads = 0
            while time.time() - t0 < 75:
                time.sleep(0.5)
                try: p = s.js(PROBE, timeout=5)
                except Exception: continue
                if not p: continue
                if p['consent'] or p['banner']: s.js(REJECT); continue
                now = time.time() - t0
                if os.environ.get('TRACE'): print(f'   {now:5.1f}s ad={int(p["ad"])} t={p["t"]:.1f}/{p["dur"] if p["dur"] == p["dur"] else 0:.0f} st={p["st"]} rate={p["rate"]} muted={p["muted"]} skip={int(p["skip"])} rs={p["rs"]} [{p["cls"]}]', flush=True)
                if p['ad'] and first_ad is None: first_ad = now
                if p['ad']: ad_end = now
                if p['ad'] and p['skip']: skip_seen = skip_seen or now
                ads += p['ad']
                if p['notice']: notices.add(p['notice'][:80])
                if p['t'] != last_t: last_t, last_move = p['t'], time.time()
                if content is None and not p['ad'] and p['t'] > 1.0: content = now
                if content is not None and now > content + 6: break
            blocked = []; urls = {}
            for e in s.take_events():
                m, pr = e.get('method'), e.get('params', {})
                if m == 'Network.requestWillBeSent': urls[pr.get('requestId')] = pr['request']['url']
                if m == 'Network.loadingFailed' and ('BLOCKED_BY_CLIENT' in pr.get('errorText', '') or pr.get('blockedReason')):
                    blocked.append(('blocked', urls.get(pr.get('requestId'), '?')[:110]))
                if m == 'Network.requestWillBeSent' and pr.get('redirectResponse') and pr['request']['url'].startswith('chrome-extension://'):
                    blocked.append(('redirected', pr['redirectResponse']['url'][:110]))
            # map blocked request ids to URLs
            gap = round(content - ad_end, 1) if content and ad_end else None
            print(f'{vid}: content plays after {content and round(content, 1)} s | ad on screen: {first_ad is not None} '
                  f'({ads * 0.5:.0f} s, skip button at {skip_seen and round(skip_seen, 1)}, wait after ad {gap} s) | notice: {sorted(notices) or "none"} | enforcement popup: {p and p["enforcement"]}', flush=True)
            for b in blocked[:15]: print('     ', *b)
    finally:
        br.close()
