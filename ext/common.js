// Shared by background.js and popup.js: settings and site helpers.
const GB_DEFAULTS = {
  enabled: true,   // master switch
  popups: true,    // close popunders / tab-unders, undo forced redirects
  youtube: true,   // YouTube: mute and hide ads while they play
  badge: true,     // show the per-page count on the toolbar icon
  paused: []       // sites where Ghostblock steps aside entirely
};
const gbHost = (u) => { try { return new URL(u).hostname.toLowerCase(); } catch (_) { return ''; } };
const gbIsIP = (h) => /^[\d.]+$|:/.test(h);
// registrable domain, good enough without the full public suffix list (handles bbc.co.uk, x.com.au...)
const GB_SECOND = new Set(['co', 'com', 'net', 'org', 'gov', 'edu', 'ac', 'gouv', 'ne', 'or', 'go']);
const gbSite = (h) => {
  if (!h || gbIsIP(h)) return h;
  const p = h.split('.');
  if (p.length > 2 && p[p.length - 1].length === 2 && GB_SECOND.has(p[p.length - 2])) return p.slice(-3).join('.');
  return p.slice(-2).join('.');
};
const gbSettings = async () => ({ ...GB_DEFAULTS, ...((await chrome.storage.local.get('settings')).settings || {}) });
const gbPaused = (s, url) => {
  const h = gbHost(url);
  return !!h && s.paused.some((p) => h === p || h.endsWith('.' + p));
};
