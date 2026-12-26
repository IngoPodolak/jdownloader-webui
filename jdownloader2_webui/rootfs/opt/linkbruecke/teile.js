// Erkennt am Dateinamen, welche Dateien Teile desselben geteilten Archivs sind.
const partOf = (name) => {
  let m;
  if ((m = name.match(/^(.+)\.part(\d{1,5})\.(rar|exe)$/i))) return [m[1] + '.rar', +m[2], 1];
  if ((m = name.match(/^(.+\.(?:7z|zip|rar|tar|gz|bz2|xz|iso|mkv|mp4|avi|bin))\.(\d{3,4})$/i))) return [m[1], +m[2], 1];
  if ((m = name.match(/^(.+)\.r(\d{2,3})$/i))) return [m[1] + '.rar', +m[2] + 2, 1]; // .rar ist Teil 1, .r00 Teil 2
  if ((m = name.match(/^(.+)\.z(\d{2,3})$/i))) return [m[1] + '.zip', +m[2], 1];
  if ((m = name.match(/^(.+)\.(\d{3})$/))) return [m[1], +m[2], 1];
  if (/\.(rar|zip)$/i.test(name)) return [name, null, 0]; // gehört nur dazu, wenn es weitere Teile gibt
  return null;
};
// Liefert Einträge in Listenreihenfolge: {datei} oder {name, dateien, fehlt}
function groupParts(files) {
  const groups = new Map(), rows = [];
  for (const f of files) {
    const p = partOf(f.name);
    if (!p) { rows.push({ datei: f }); continue; }
    const key = p[0].toLowerCase();
    let g = groups.get(key);
    if (!g) { g = { key, name: p[0], teile: [] }; groups.set(key, g); rows.push(g); }
    g.teile.push({ f, nr: p[1], sicher: p[2] });
  }
  return rows.flatMap((g) => {
    if (g.datei) return [g];
    if (g.teile.length < 2 || !g.teile.some((t) => t.sicher)) return g.teile.map((t) => ({ datei: t.f }));
    const zip = /\.zip$/i.test(g.name) && g.teile.some((t) => /\.z\d+$/i.test(t.f.name));
    for (const t of g.teile) if (t.nr === null) t.nr = zip ? Infinity : 1; // .zip kommt nach .z01, .z02 …
    g.teile.sort((a, b) => a.nr - b.nr || a.f.name.localeCompare(b.f.name));
    const nr = new Set(g.teile.map((t) => t.nr).filter(isFinite)), max = Math.max(...nr), fehlt = [];
    for (let i = nr.has(0) ? 0 : 1; i < max && max < 5000; i++) if (!nr.has(i)) fehlt.push(i);
    return [{ key: g.key, name: g.name, dateien: g.teile.map((t) => t.f), fehlt }];
  });
}

// Punkte als Worttrenner durch Leerzeichen ersetzen; Zahlen wie 5.1 bleiben
const spaced = (name) => /\s/.test(name.trim()) || (name.match(/\./g) || []).length < 2 ? name : name.replace(/\./g, (dot, i) => /(^|\D)\d$/.test(name.slice(0, i)) && /^\d(?![\dA-Za-z])/.test(name.slice(i + 1)) ? dot : ' ').replace(/\s+/g, ' ').trim();

// Ordnername aus einem Paketnamen: „Filmtitel (Jahr)“ oder „Serientitel (Staffel 1)“, sonst leer.
// Die Staffel steht oft nur in den Dateinamen (S01E05), deshalb werden sie mit angesehen.
const TECH = /^(\d{3,4}[pi]|[48]k|uhd|fhd|hdtv(rip)?|sdr|hdr(10)?(\+|plus)?|dv|dovi|blu-?ray|bdrip|brrip|bdremux|remux|web(-?(dl|rip|hd))?|dvd(rip|\d)?|[xh]-?26[45]|hevc|avc|av1|xvid|divx|dts(-?(hd|x|ma))?|truehd|atmos|e?ac3d?|ddp?\d?|aac|flac|l?pcm|dl|ml|remastered|uncut|unrated|extended|repack|proper|internal|10bit)$/i;
const SPOKEN = /^(german|deutsch|english|multi|dual|dubbed|subbed|synced|complete|komplett)$/i;
const SEASON = /(?:^|[^a-z0-9])(?:s(\d{1,2})(?:[ ._-]*e\d{1,4})*(?:[ ._]*-[ ._]*s?(\d{1,2})(?![\dp]))?|(?:staffel|season)[ ._-]*(\d{1,2})|(\d{1,2})x\d{2,3})(?![a-z0-9])/i;
const seasonOf = (name) => { const m = name.match(SEASON); return m && { at: m.index, von: +(m[1] ?? m[3] ?? m[4]), bis: +(m[2] ?? m[1] ?? m[3] ?? m[4]) }; };
function folderTitle(name, files = []) {
  const own = seasonOf(name), found = own ? [own] : files.map(seasonOf).filter(Boolean);
  const words = (own ? name.slice(0, own.at) : name).replace(/[()[\]{}]/g, ' ').split(/[\s._]+/).filter((w) => w && w !== '-');
  const year = (w) => /^(19|20)\d{2}$/.test(w), tech = words.findIndex((w, i) => i && TECH.test(w)), head = tech < 0 ? words : words.slice(0, tech);
  // Das letzte Jahr vor den technischen Angaben zählt, das erste Wort kann selbst der Titel sein („2012“, „1984“)
  let cut = head.findLastIndex((w, i) => i && year(w)), when = cut > 0 ? head[cut] : '';
  if (!when) { when = (tech < 0 ? [] : words.slice(tech)).find(year) || ''; cut = head.findIndex((w, i) => i && SPOKEN.test(w)); }
  const title = (cut > 0 ? head.slice(0, cut) : head).join(' ').replace(/[\s-]+$/, '');
  if (!title) return '';
  if (found.length) {
    const a = Math.min(...found.map((f) => f.von)), b = Math.max(...found.map((f) => f.bis));
    return `${title} (Staffel ${a}${b > a ? '-' + b : ''})`;
  }
  return when ? `${title} (${when})` : tech > 0 ? title : '';
}
