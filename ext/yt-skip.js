// YouTube now makes you wait for an ad's real length whether you watch it or not: stripping ads out of
// the player data, or fast-forwarding them, only swaps the ad for a black screen and flags you as an
// ad blocker ("La lecture de votre vidéo se bloque ?"). So the ad is left to play normally, which is all
// YouTube can check, but muted here and made invisible by yt.css. YouTube ignores scripted clicks on its
// Skip button, so it stays visible for a real click.
(() => {
  'use strict';
  let touched = null; // the <video> we muted for an ad, to restore afterwards

  const tick = () => {
    const player = document.querySelector('#movie_player') || document.querySelector('.html5-video-player');
    const v = player && player.querySelector('video');
    const ad = player && (player.classList.contains('ad-showing') || player.classList.contains('ad-interrupting'));

    if (ad && v) {
      if (!touched) touched = { v, muted: v.muted };
      if (!v.muted) v.muted = true;
    } else if (touched) {
      if (touched.v.muted && !touched.muted) touched.v.muted = false;
      touched = null;
    }

    // "Ad blockers are not allowed" popup, should YouTube still show it
    const enf = document.querySelector('ytd-enforcement-message-view-model');
    if (enf) {
      const d = enf.closest('tp-yt-paper-dialog');
      if (d) d.remove();
      document.querySelectorAll('tp-yt-iron-overlay-backdrop').forEach((x) => x.remove());
      if (v && v.paused && !ad) v.play().catch(() => {});
    }
  };

  let queued = false;
  const mo = new MutationObserver(() => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; tick(); });
  });
  const start = () => {
    mo.observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });
    tick();
  };
  if (document.documentElement) start();
  else document.addEventListener('readystatechange', start, { once: true });
  setInterval(tick, 250);
})();
