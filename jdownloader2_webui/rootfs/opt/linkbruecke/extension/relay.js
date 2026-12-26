window.addEventListener('message', (e) => {
  if (e.source !== window || !e.data) return;
  const kind = e.data.__jdLinkBruecke;
  if (kind === 2) chrome.runtime.sendMessage({ type: 'token', token: e.data.token }).catch(() => {});
  if (kind === 3) chrome.runtime.sendMessage({ type: 'zeigen' }).then((ok) => { if (ok) window.postMessage({ __jdLinkBruecke: 4 }, location.origin); }, () => {});
  if (kind !== 1) return;
  chrome.runtime.sendMessage({ type: 'cnl', data: e.data.data }).catch(() => {});
});
