"""Builds ext/rules.json (network), ext/data/domains.json (for the popup killer),
ext/data/cosmetic.json (site-specific hides) and ext/data/adframe.json (frames hidden by adframe.css).
Sources: lists/easylist.txt, lists/ubo_filters.txt (refresh them to update)."""
import json, re

# ---------- stealth tier: mainstream ad stack. Libraries run normally, creatives hidden from inside ----------
CREATIVE = """doubleclick.net googlesyndication.com googleadservices.com 2mdn.net
amazon-adsystem.com adnxs.com criteo.com criteo.net rubiconproject.com pubmatic.com openx.net
adsrvr.org casalemedia.com smartadserver.com 33across.com sharethrough.com teads.tv yieldmo.com
moatads.com adform.net media.net bidswitch.net indexww.com lijit.com sovrn.com contextweb.com
gumgum.com triplelift.com 3lift.com yieldlab.net smaato.net adroll.com serving-sys.com
adsafeprotected.com doubleverify.com admixer.net adhese.com""".split()
NATIVE_DATA = """trc.taboola.com images.taboola.com odb.outbrain.com images.outbrainimg.com
servicer.mgid.com s-img.mgid.com trends.revcontent.com img.revcontent.com""".split()
# never touch these (core services / handled elsewhere)
KEEP = set(CREATIVE) | set("""google.com googleapis.com gstatic.com youtube.com ytimg.com googlevideo.com
adtrafficquality.google taboola.com outbrain.com mgid.com revcontent.com cloudflare.com jsdelivr.net
unpkg.com jquery.com bootstrapcdn.com fontawesome.com gravatar.com wp.com wordpress.com""".split())
# throwaway TLDs used by rotating ad/popunder domains
BAD_TLDS = "cfd sbs cyou qpon autos beauty boats hair makeup skin quest bond icu motorcycles yachts homes mom rest".split()

def under(h, s): return any(h == d or h.endswith('.' + d) for d in s)

# ---------- parse filter lists ----------
TYPE_OK = set('third-party 3p script image subdocument frame xmlhttprequest xhr popup document doc all important ping media object websocket other'.split())
generic, popup, allowed = set(), set(), set()
cosm, cosm_ex = {}, {}
PROC = re.compile(r':(has-text|matches-css|matches-css-before|matches-css-after|upward|xpath|remove|style|min-text-length|watch-attr|others|matches-path|matches-attr|matches-prop|-abp-|contains|nth-ancestor|if|if-not|properties|remove-attr|remove-class)\b|\+js\(|^\^')
for path in ['lists/easylist.txt', 'lists/ubo_filters.txt']:
    for line in open(path, encoding='utf-8', errors='replace'):
        line = line.strip()
        if not line or line[0] in '![': continue
        m = re.match(r'^(@@)?\|\|([a-z0-9.-]+\.[a-z0-9-]+)\^(?:\$(.*))?$', line)
        if m:
            ex, host, opts = m.group(1), m.group(2), m.group(3) or ''
            if ex: allowed.add(host); continue
            o = [x for x in opts.split(',') if x]
            if any(x not in TYPE_OK for x in o): continue
            if o and all(x in ('popup', 'document', 'doc', 'third-party', '3p', 'important') for x in o) and ('popup' in o or 'document' in o or 'doc' in o):
                popup.add(host)
            else:
                generic.add(host)
            continue
        m = re.match(r'^([^#]+)#(@?)#(.+)$', line)  # site-specific cosmetic only
        if m and '#' not in m.group(1)[-1:]:
            doms, ex, sel = m.group(1), m.group(2), m.group(3)
            if sel.startswith(('?', '$', '%', '+', '^')) or PROC.search(sel): continue
            for d in doms.split(','):
                d = d.strip().lower()
                if not d or d.startswith('~') or d.endswith('.*') or '/' in d: continue
                (cosm_ex if ex else cosm).setdefault(d, set()).add(sel)

generic = {h for h in generic if not under(h, KEEP) and h not in allowed}
popup = {h for h in popup if not under(h, KEEP) and h not in allowed} - generic
cosmetic = {}
for d, sels in cosm.items():
    s = sels - cosm_ex.get(d, set())
    if s: cosmetic[d] = sorted(s)
print(f'generic ad domains: {len(generic)}  popup domains: {len(popup)}  cosmetic sites: {len(cosmetic)}')

# ---------- DNR rules ----------
rules = []
def add(prio, action, cond):
    rules.append({"id": len(rules) + 1, "priority": prio, "action": action, "condition": cond})
def redir(p): return {"type": "redirect", "redirect": {"extensionPath": "/surrogates/" + p}}
# third-party requests only, and never from YouTube pages (see the note at the end)
tp = {"domainType": "thirdParty", "excludedInitiatorDomains": ["youtube.com", "youtube-nocookie.com", "youtubekids.com"]}
G = sorted(generic)

# Ad networks from the lists. Stealth first: their SCRIPTS always run (a site checks that its ad library
# and its anti-adblock vendor loaded and defined their globals: Aternos -> Snigel `adngin`, Ad-Shield on
# html-load.com...). Only what they show is neutralised: frames (cross-origin, the page can't look inside),
# images, video. Popups/redirects they open are handled by background.js. Requests a page can observe
# failing (script, fetch/XHR, websocket) are never blocked.
add(1, redir("blank.html"), {**tp, "requestDomains": G, "resourceTypes": ["sub_frame"]})
add(1, redir("1x1.gif"),    {**tp, "requestDomains": G, "resourceTypes": ["image"]})
add(1, {"type": "block"},   {**tp, "requestDomains": G, "resourceTypes": ["media", "object", "ping", "other"]})
# navigations pushed by a page (popups, redirects) to ad domains. Typed URLs have no initiator -> not blocked.
add(1, {"type": "block"},   {**tp, "requestDomains": G + sorted(popup), "resourceTypes": ["main_frame"]})
# throwaway TLDs: same treatment, third-party only
add(1, redir("blank.html"), {**tp, "requestDomains": BAD_TLDS, "resourceTypes": ["sub_frame"]})
add(1, redir("1x1.gif"),    {**tp, "requestDomains": BAD_TLDS, "resourceTypes": ["image"]})
add(1, {"type": "block"},   {**tp, "requestDomains": BAD_TLDS, "resourceTypes": ["main_frame", "media", "ping", "other"]})
# rotating-domain networks recognised by URL shape (third-party frames; their scripts run, see above)
# Chrome caps each compiled regex at 2 KB and silently skips bigger ones: a counted repeat like [0-9a-f]{32}
# is expanded 32 times, so the hashes are matched as "at least N hex chars" instead. Check: test/regex_check.py
SHAPES = [
    r"^https?://[^/]+/[0-9]{1,3}/[0-9a-f]{28}[0-9a-f]*$",                         # Adsterra banner (/NN/<32 hex>)
    r"^https?://[^/]+/[0-9a-f]{28}[0-9a-f]*/invoke\.js",                          # Adsterra iframe/native
    r"^https?://[^/]+/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{24}[0-9a-f]*\.js",  # Adsterra popunder / social bar
    r"^https?://[a-z]{2}\.[a-z0-9-]+\.[a-z]{2,10}/[A-Za-z0-9]{12,14}/[0-9]{3,7}$",  # in-page push / popunder loader
]
for rx in SHAPES:
    add(2, redir("blank.html"), {**tp, "regexFilter": rx, "resourceTypes": ["sub_frame"]})
# link-shortener ad gateways rewriting every outbound link
add(2, redir("noop.js"), {**tp, "urlFilter": "||cdn.ouo.io/js/full-page-script.js", "resourceTypes": ["script"]})

# stealth tier (unchanged): creatives only
add(1, redir("1x1.gif"),  {**tp, "requestDomains": CREATIVE, "resourceTypes": ["image"]})
add(1, {"type": "block"}, {**tp, "requestDomains": CREATIVE, "resourceTypes": ["media", "object"]})
add(2, {"type": "block"}, {**tp, "requestDomains": NATIVE_DATA, "resourceTypes": ["script", "xmlhttprequest", "sub_frame", "media", "ping", "other"]})
add(2, redir("1x1.gif"),  {**tp, "requestDomains": NATIVE_DATA, "resourceTypes": ["image"]})
for f in ["||googleads.g.doubleclick.net/pagead/html/", "||tpc.googlesyndication.com/sodar/", "||googlesyndication.com/sodar/"]:
    add(4, {"type": "allow"}, {"urlFilter": f, "resourceTypes": ["sub_frame", "image"]})
# Nothing is blocked for YouTube pages: its ads play (muted, hidden) because YouTube enforces their length
# anyway, and an ad that plays while its own pings/pixels fail is exactly how YouTube spots an ad blocker.

json.dump(rules, open("ext/rules.json", "w"))
json.dump({"domains": sorted(generic | popup), "tlds": BAD_TLDS}, open("ext/data/domains.json", "w"))
json.dump(cosmetic, open("ext/data/cosmetic.json", "w"), separators=(',', ':'))

# frames where adframe.css hides the creative: registered by background.js (so the popup can switch it off)
json.dump([p for d in CREATIVE for p in (f"*://{d}/*", f"*://*.{d}/*")], open("ext/data/adframe.json", "w"))
# allow-rule ids, so the popup counts only what was actually blocked
json.dump({"allow": [r["id"] for r in rules if r["action"]["type"] == "allow"]}, open("ext/data/meta.json", "w"))
print(len(rules), "rules")
