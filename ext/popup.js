// Ghostblock popup: settings live in chrome.storage.local ('settings'); background.js applies them.
(async () => {
  const $ = (id) => document.getElementById(id);
  const fmt = (n) => (typeof n === 'number' ? n.toLocaleString('fr-FR') : n);
  $('ver').textContent = 'v' + chrome.runtime.getManifest().version;

  // the page the popup is about (?tab= lets tests open the popup as a normal tab)
  const q = new URLSearchParams(location.search).get('tab');
  const tab = q ? await chrome.tabs.get(+q).catch(() => null) : (await chrome.tabs.query({ active: true, currentWindow: true }))[0];
  const url = (tab && tab.url) || '';
  const isWeb = /^https?:/i.test(url);
  const host = gbHost(url);
  const site = gbSite(host);

  let s = await gbSettings();
  const initial = JSON.stringify(s);
  const meta = await fetch(chrome.runtime.getURL('data/meta.json')).then((r) => r.json()).catch(() => ({ allow: [] }));

  const sw = (el, on, disabled) => { el.setAttribute('aria-checked', String(!!on)); el.disabled = !!disabled; };

  const render = () => {
    const paused = isWeb && gbPaused(s, url);
    $('masterCard').classList.toggle('off', !s.enabled);
    $('masterTitle').textContent = s.enabled ? 'Protection active' : 'Protection en pause';
    $('masterSub').textContent = s.enabled ? 'Partout, sans que les sites le voient' : 'Plus rien n’est bloqué nulle part';
    sw($('master'), s.enabled);

    $('host').textContent = isWeb ? host.replace(/^www\./, '') : 'Page du navigateur';
    $('siteLabel').textContent = !isWeb ? 'Rien à bloquer ici' : paused ? 'En pause sur ce site' : 'Actif sur ce site';
    sw($('site'), isWeb && !paused, !isWeb || !s.enabled);
    $('siteCard').classList.toggle('dim', !s.enabled || !isWeb);
    $('stats').classList.toggle('dim', !s.enabled || paused || !isWeb);

    sw($('opt-popups'), s.popups, !s.enabled);
    sw($('opt-youtube'), s.youtube, !s.enabled);
    sw($('opt-badge'), s.badge, !s.enabled);
    $('reload').hidden = !isWeb || JSON.stringify(s) === initial;
  };

  const save = async (patch) => {
    s = { ...s, ...patch };
    await chrome.storage.local.set({ settings: s });
    render();
  };

  $('master').onclick = () => save({ enabled: !s.enabled });
  $('site').onclick = () => {
    if (!isWeb) return;
    const paused = gbPaused(s, url)
      ? s.paused.filter((p) => !(host === p || host.endsWith('.' + p)))
      : [...new Set([...s.paused, site])];
    save({ paused });
  };
  $('opt-popups').onclick = () => save({ popups: !s.popups });
  $('opt-youtube').onclick = () => save({ youtube: !s.youtube });
  $('opt-badge').onclick = () => save({ badge: !s.badge });
  $('reloadBtn').onclick = () => { if (tab) chrome.tabs.reload(tab.id); window.close(); };

  render();

  // counters
  const per = tab ? ((await chrome.storage.session.get('k' + tab.id).catch(() => ({})))['k' + tab.id] || { popups: 0, redirects: 0 }) : { popups: 0, redirects: 0 };
  const tot = (await chrome.storage.local.get('stats')).stats || { popups: 0, redirects: 0 };
  let blocked = '–';
  if (isWeb && tab) {
    // allowed for the current tab because clicking the toolbar icon grants activeTab
    try {
      const r = await chrome.declarativeNetRequest.getMatchedRules({ tabId: tab.id });
      blocked = r.rulesMatchedInfo.filter((m) => m.rule.rulesetId === 'net' && !meta.allow.includes(m.rule.ruleId)).length;
    } catch (_) {}
  }
  $('sBlocked').textContent = fmt(blocked);
  $('sPopups').textContent = isWeb ? fmt(per.popups + per.redirects) : '–';
  const parts = [];
  if (tot.popups) parts.push(`${fmt(tot.popups)} onglet${tot.popups > 1 ? 's' : ''} pub fermé${tot.popups > 1 ? 's' : ''}`);
  if (tot.redirects) parts.push(`${fmt(tot.redirects)} redirection${tot.redirects > 1 ? 's' : ''} annulée${tot.redirects > 1 ? 's' : ''}`);
  $('total').textContent = parts.length ? 'Depuis l’installation : ' + parts.join(' · ') : '';
})();
