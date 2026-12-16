// Empty stand-in for an ad frame. Take the site's color scheme, or Chrome draws a white (or black)
// box behind the frame when the site's theme differs from ours.
chrome.runtime.sendMessage({ k: 'scheme' }, (s) => {
  void chrome.runtime.lastError;
  if (s) document.documentElement.style.colorScheme = 'only ' + s;
});
