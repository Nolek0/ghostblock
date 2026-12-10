// Ghostblock background: popunder / tab-under / forced-redirect killer + site-specific cosmetics.
// Everything here runs in the browser, outside the page: nothing a site's JS can observe.
'use strict';
importScripts('common.js');

const CLICK_WINDOW = 1500;   // ms: a new tab/navigation this close to a click is tied to it
const clicks = new Map();    // tabId -> last trusted click {t, kind, href, blank, mod, page}
const pending = new Map();   // new tabId -> {src, t} awaiting a real URL (opened as about:blank)
const opened = new Map();    // src tabId -> time a page-opened tab appeared (tab-under signal)

let lists = null;
const load = async () => {
  if (lists) return lists;
  const [d, c] = await Promise.all([
    fetch(chrome.runtime.getURL('data/domains.json')).then((r) => r.json()),
    fetch(chrome.runtime.getURL('data/cosmetic.json')).then((r) => r.json())
  ]);
  lists = { bad: new Set(d.domains), tlds: new Set(d.tlds), cosmetic: c };
  return lists;
};
load();

const hostOf = (u) => { try { return new URL(u).hostname.toLowerCase(); } catch (_) { return ''; } };
const siteOf = gbSite;
const sameSite = (a, b) => { const x = hostOf(a), y = hostOf(b); return !!x && !!y && siteOf(x) === siteOf(y); };
const isWeb = (u) => /^https?:/i.test(u || '');

const isBad = (u) => {
  const h = hostOf(u);
  if (!h || !lists) return false;
  const parts = h.split('.');
  if (lists.tlds.has(parts[parts.length - 1])) return true;
  for (let i = 0; i < parts.length - 1; i++) if (lists.bad.has(parts.slice(i).join('.'))) return true;
  return false;
};

// The URL carries the clicked link as a parameter: google.com/url?q=..., l.facebook.com/l.php?u=...
const carries = (url, href) => {
  const h = hostOf(href);
  if (!h) return false;
  let u = url;
  try { u = decodeURIComponent(url); } catch (_) {}
  return u.toLowerCase().indexOf(h) !== -1;
};

// ---------- settings (popup) ----------
let S = { ...GB_DEFAULTS };
const ready = gbSettings().then((x) => { S = x; });
const killerOn = (url) => S.enabled && S.popups && !gbPaused(S, url);
const tabUrl = async (tabId) => ((await chrome.tabs.get(tabId).catch(() => null)) || {}).url || '';

const ADFRAME = fetch(chrome.runtime.getURL('data/adframe.json')).then((r) => r.json());
const GREY = { 16: 'icons/off16.png', 32: 'icons/off32.png' };
const COLOR = { 16: 'icons/icon16.png', 32: 'icons/icon32.png' };

// Apply the settings to everything Chrome runs for us. Serialized: two overlapping runs would
// try to register the same content scripts twice.
let applying = Promise.resolve();
const apply = () => (applying = applying.then(async () => {
  S = await gbSettings();
  try {
    await chrome.declarativeNetRequest.updateEnabledRulesets(S.enabled ? { enableRulesetIds: ['net'] } : { disableRulesetIds: ['net'] });
    const old = await chrome.declarativeNetRequest.getDynamicRules();
    await chrome.declarativeNetRequest.updateDynamicRules({
      removeRuleIds: old.map((r) => r.id),
      // paused sites: everything in their pages (and their frames) is allowed
      addRules: S.paused.length ? [{ id: 1, priority: 1000, action: { type: 'allowAllRequests' },
        condition: { requestDomains: S.paused, resourceTypes: ['main_frame', 'sub_frame'] } }] : []
    });
    const reg = await chrome.scripting.getRegisteredContentScripts();
    if (reg.length) await chrome.scripting.unregisterContentScripts({ ids: reg.map((r) => r.id) });
    if (S.enabled) {
      const scripts = [{ id: 'gb-adframe', matches: await ADFRAME, css: ['adframe.css'], allFrames: true, runAt: 'document_start' }];
      if (S.youtube) {
        const yt = { id: 'gb-yt', matches: ['*://*.youtube.com/*'], js: ['yt-skip.js'], css: ['yt.css'], runAt: 'document_start' };
        const ex = S.paused.flatMap((d) => [`*://${d}/*`, `*://*.${d}/*`]);
        if (ex.length) yt.excludeMatches = ex;
        scripts.push(yt);
      }
      await chrome.scripting.registerContentScripts(scripts);
    }
    await chrome.declarativeNetRequest.setExtensionActionOptions({ displayActionCountAsBadgeText: S.enabled && S.badge });
    await chrome.action.setBadgeBackgroundColor({ color: '#6D4AFF' });
    if (chrome.action.setBadgeTextColor) await chrome.action.setBadgeTextColor({ color: '#FFFFFF' });
    await chrome.action.setIcon({ path: S.enabled ? COLOR : GREY });
    for (const t of await chrome.tabs.query({})) tabIcon(t.id, t.url || '');
  } catch (e) { console.warn('Ghostblock apply', e); }
}));

// grey icon on tabs where Ghostblock is paused
const tabIcon = (tabId, url) => {
  chrome.action.setIcon({ tabId, path: !S.enabled || gbPaused(S, url) ? GREY : COLOR }).catch(() => {});
};

chrome.runtime.onInstalled.addListener(apply);
chrome.runtime.onStartup.addListener(apply);
chrome.storage.onChanged.addListener((ch, area) => { if (area === 'local' && ch.settings) apply(); });

// counters for the popup: per tab (session) and since install
const count = async (tabId, kind) => {
  const k = 'k' + tabId;
  const cur = (await chrome.storage.session.get(k).catch(() => ({})))[k] || { popups: 0, redirects: 0 };
  cur[kind]++;
  chrome.storage.session.set({ [k]: cur }).catch(() => {});
  const tot = (await chrome.storage.local.get('stats')).stats || { popups: 0, redirects: 0 };
  tot[kind]++;
  chrome.storage.local.set({ stats: tot }).catch(() => {});
  if (S.enabled && S.badge) chrome.declarativeNetRequest.setExtensionActionOptions({ tabUpdate: { tabId, increment: 1 } }).catch(() => {});
};

const recentClick = (tabId) => {
  const c = clicks.get(tabId);
  return c && Date.now() - c.t < CLICK_WINDOW ? c : null;
};

const killTab = (tabId) => chrome.tabs.remove(tabId).catch(() => {});

chrome.runtime.onMessage.addListener((m, sender) => {
  if (m && m.k === 'c' && sender.tab) clicks.set(sender.tab.id, { ...m, t: Date.now() });
});

const sameTabOpen = new Map(); // src tabId -> {tabId, t}: link clicked in same tab but page opened it in a new one

// Decide whether a tab opened by a page is something the user asked for.
const judgeNewTab = async (tabId, src, url) => {
  await Promise.all([load(), ready]);
  const c = recentClick(src);
  // page the user was on: known from the click without waiting (a tab lookup here loses the race
  // against a tab-under's redirect of the source tab)
  if (!killerOn(c ? c.page : await tabUrl(src))) return;
  const kill = (id) => { count(src, 'popups'); return killTab(id); };
  if (isBad(url)) return kill(tabId);
  if (!c) {
    // no user gesture behind it: only same-site windows are tolerated
    const f = await chrome.webNavigation.getFrame({ tabId: src, frameId: 0 }).catch(() => null);
    if (!f || !sameSite(url, f.url)) kill(tabId);
    return;
  }
  if (c.kind === 'link') {
    if (sameSite(url, c.href)) {          // the link the user clicked: keep (watch for a tab-under on the source)
      if (!c.blank && !c.mod) sameTabOpen.set(src, { tabId, t: Date.now() });
      return;
    }
    // a new tab the user asked for (target=_blank link, Ctrl/Cmd-click) that goes through a link redirector:
    // the site's own (Gmail -> google.com/url, Facebook -> l.facebook.com) or one carrying the clicked address
    if ((c.blank || c.mod) && (sameSite(url, c.page) || carries(url, c.href))) return;
    return kill(tabId);                   // click hijacked to open something else: popunder
  }
  if (c.kind === 'other' && !sameSite(url, c.page)) return kill(tabId); // click on plain content
  // buttons/controls (downloads, sign-in popups...): allowed unless listed
};

chrome.webNavigation.onCreatedNavigationTarget.addListener((d) => {
  opened.set(d.sourceTabId, Date.now());
  if (!isWeb(d.url)) { pending.set(d.tabId, { src: d.sourceTabId, t: Date.now() }); return; }
  judgeNewTab(d.tabId, d.sourceTabId, d.url);
});

chrome.webNavigation.onBeforeNavigate.addListener(async (d) => {
  if (d.frameId !== 0 || !isWeb(d.url)) return;
  // popup opened as about:blank then pointed somewhere
  const p = pending.get(d.tabId);
  if (p) {
    pending.delete(d.tabId);
    if (Date.now() - p.t < 5000) return judgeNewTab(d.tabId, p.src, d.url);
  }
  // tab-under / click hijack: user clicked a same-tab link, the page goes elsewhere
  const c = recentClick(d.tabId);
  if (c && c.kind === 'link' && !c.blank && !c.mod && !sameSite(d.url, c.href) && !sameSite(d.url, c.page)) {
    await Promise.all([load(), ready]);
    if (!killerOn(c.page)) return;
    const tabUnder = Date.now() - (opened.get(d.tabId) || 0) < CLICK_WINDOW;
    if (tabUnder || isBad(d.url)) {
      clicks.delete(d.tabId);
      let copy = sameTabOpen.get(d.tabId);
      if (!copy) { await new Promise((r) => setTimeout(r, 300)); copy = sameTabOpen.get(d.tabId); } // copy tab not judged yet
      if (copy && Date.now() - copy.t < CLICK_WINDOW * 2) killTab(copy.tabId);
      count(d.tabId, 'popups');
      chrome.tabs.update(d.tabId, { url: c.href }).catch(() => {});
    }
  }
});

// A page-pushed navigation to an ad domain was blocked by the network rules.
const lastGood = new Map();   // tabId -> last committed top-level URL that is not an ad
const restored = new Map();   // tabId -> time of last restore (loop guard)
chrome.webNavigation.onErrorOccurred.addListener(async (d) => {
  if (d.frameId !== 0 || !/ERR_BLOCKED_BY_CLIENT/.test(d.error || '') || recentClick(d.tabId)) return;
  await Promise.all([load(), ready]);
  if (!S.enabled || !S.popups) return;
  const t = await chrome.tabs.get(d.tabId).catch(() => null);
  if (!t) return;
  // the worker may have been restarted (memory lost): the tab's committed URL is the page we left
  const key = 'g' + d.tabId;
  const stored = (await chrome.storage.session.get(key).catch(() => ({})))[key];
  const prev = isWeb(t.url) && !isBad(t.url) && t.url !== d.url ? t.url : (lastGood.get(d.tabId) || stored);
  if (!prev) { if (t.openerTabId !== undefined) { count(t.openerTabId, 'popups'); killTab(d.tabId); } return; } // popup sent to an ad domain
  if (Date.now() - (restored.get(d.tabId) || 0) < 10000) return;            // don't fight a redirect loop
  restored.set(d.tabId, Date.now());
  count(d.tabId, 'redirects');
  setTimeout(() => chrome.tabs.update(d.tabId, { url: prev }).catch(() => {}), 400); // forced redirect: put the page back
});

// Site-specific cosmetic rules (EasyList / uBO), injected as a user stylesheet:
// not in document.styleSheets, and opacity keeps layout/offset metrics intact for bait checks.
chrome.webNavigation.onCommitted.addListener(async (d) => {
  if (!isWeb(d.url)) return;
  const [{ cosmetic }] = await Promise.all([load(), ready]);
  if (d.frameId === 0) tabIcon(d.tabId, d.url);
  if (!S.enabled || gbPaused(S, d.frameId === 0 ? d.url : await tabUrl(d.tabId))) return;
  if (d.frameId === 0 && !isBad(d.url)) {
    lastGood.set(d.tabId, d.url);
    chrome.storage.session.set({ ['g' + d.tabId]: d.url }).catch(() => {}); // survives worker restarts
  }
  const parts = hostOf(d.url).split('.');
  let sels = [];
  for (let i = 0; i < parts.length - 1; i++) {
    const s = cosmetic[parts.slice(i).join('.')];
    if (s) sels = sels.concat(s);
  }
  if (!sels.length) return;
  const css = sels.map((s) => `${s}{opacity:0!important;pointer-events:none!important}`).join('\n');
  chrome.scripting.insertCSS({ target: { tabId: d.tabId, frameIds: [d.frameId] }, css, origin: 'USER' }).catch(() => {});
});

chrome.tabs.onRemoved.addListener((id) => { clicks.delete(id); pending.delete(id); opened.delete(id); sameTabOpen.delete(id); lastGood.delete(id); restored.delete(id); chrome.storage.session.remove(['g' + id, 'k' + id]).catch(() => {}); });
