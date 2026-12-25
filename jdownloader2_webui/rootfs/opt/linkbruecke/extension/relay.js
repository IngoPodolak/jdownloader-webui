window.addEventListener('message', (e) => {
  if (e.source !== window || !e.data || e.data.__jdLinkBruecke !== 1) return;
  chrome.runtime.sendMessage({ type: 'cnl', data: e.data.data }).catch(() => {});
});
