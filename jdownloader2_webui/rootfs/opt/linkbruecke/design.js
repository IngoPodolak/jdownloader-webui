// Theme der Seiten, gemerkt je Browser: auto, oled, glas, spiegel, hell
const THEMES = [['auto', 'Automatisch', 'hell am Tag, Glas im Dunkelmodus'], ['glas', 'Glas', 'Farbverlauf und Milchglas'], ['oled', 'Schwarz', 'OLED, kräftige Farben'], ['spiegel', 'Spiegel', 'sehr ruhig, dünne Schrift, Uhrzeit'], ['hell', 'Hell', 'helle Kacheln']];
const dark = matchMedia('(prefers-color-scheme: dark)');
const remember = (k, v) => { try { if (v === undefined) return localStorage.getItem(k) || ''; localStorage.setItem(k, v); } catch { return ''; } };
const theme = () => THEMES.some((t) => t[0] === remember('theme')) ? remember('theme') : 'auto';
const applyTheme = () => { const t = theme(); document.documentElement.dataset.theme = t === 'auto' ? (dark.matches ? 'glas' : 'hell') : t; };
dark.addEventListener('change', applyTheme);
applyTheme();
