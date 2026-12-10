// Isolated world: invisible to the page. Tells the background what the user actually
// clicked, so tabs/navigations the user did not ask for can be told apart.
(() => {
  'use strict';
  const send = (e) => {
    if (!e.isTrusted) return;
    const t = e.target instanceof Element ? e.target : null;
    const a = t && t.closest('a[href]');
    const ctl = t && t.closest('button,input[type=submit],input[type=button],[role=button],select,label,summary');
    let kind = 'other', href = '';
    if (a) {
      const raw = (a.getAttribute('href') || '').trim();
      if (raw && raw[0] !== '#' && !/^javascript:/i.test(raw)) { kind = 'link'; href = a.href; } else kind = 'control';
    } else if (ctl) kind = 'control';
    try {
      chrome.runtime.sendMessage({
        k: 'c', kind, href,
        blank: !!(a && /^_(blank|new)$|^[^_]/i.test(a.target || '') && a.target),
        mod: !!(e.ctrlKey || e.metaKey || e.shiftKey || e.button === 1),
        page: location.href
      });
    } catch (_) {}
  };
  addEventListener('pointerdown', send, true);
  addEventListener('auxclick', send, true);
  addEventListener('keydown', (e) => { if (e.key === 'Enter') send(e); }, true);
})();
