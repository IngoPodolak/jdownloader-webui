const id = new URLSearchParams(location.search).get('id');
const $ = (i) => document.getElementById(i);
async function show(tries = 20) {
  const { pending = {} } = await chrome.storage.session.get('pending');
  if (pending[id]) $('host').textContent = pending[id].host;
  else if (tries) setTimeout(() => show(tries - 1), 100);
}
show();
const decide = async (allow) => {
  await chrome.runtime.sendMessage({ type: 'decide', id, allow, always: $('always').checked });
  window.close();
};
$('yes').onclick = () => decide(true);
$('no').onclick = () => decide(false);
