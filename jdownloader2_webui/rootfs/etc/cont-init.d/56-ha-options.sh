#!/bin/sh
# Uebernimmt die Home-Assistant-Add-on-Optionen (/data/options.json)
# in die JDownloader-Konfiguration. Laeuft nach 55-jdownloader2.sh.
set -u
O=/data/options.json
CFG=/config/cfg
opt() { jq -r --arg k "$1" '.[$k] // empty' "$O" 2>/dev/null; }
setjson() { # datei jq-filter [args...]
    F="$CFG/$1"; shift
    [ -f "$F" ] || echo '{}' > "$F"
    jq -c -M "$@" "$F" | sponge "$F"
}

# Downloadordner
P="$(opt download_path)"; [ -n "$P" ] || P=/media/jdownloader
# Nur uebernehmen, wenn die Option neu ist oder geaendert wurde. Sonst gilt, was in JDownloader eingestellt ist.
GS=org.jdownloader.settings.GeneralSettings.json
LAST="$CFG/../downloadordner_option"
CUR="$(jq -r '.defaultdownloadfolder // empty' "$CFG/$GS" 2>/dev/null)"
if [ -z "$CUR" ] || { [ -f "$LAST" ] && [ "$(cat "$LAST")" != "$P" ]; }; then
    mkdir -p "$P"
    setjson "$GS" --arg p "$P" '.defaultdownloadfolder = $p'
    CUR="$P"
fi
printf '%s' "$P" > "$LAST"
echo "Downloadordner: $CUR"

# Link-Bruecke: Anfragen mit gueltigem Kopplungscode ohne Rueckfrage annehmen.
# JDownloader legt Listen in einer eigenen Datei je Schluessel ab.
A="$CFG/org.jdownloader.api.RemoteAPIConfig.externinterfaceauth.json"
jq -e 'type == "array"' "$A" >/dev/null 2>&1 || echo '[]' > "$A"
jq -c '. + ["jdownloader-webui.local"] | unique' "$A" | sponge "$A"

# Link-Waechter: lokale JDownloader-Schnittstelle, nur innerhalb des Containers erreichbar
setjson org.jdownloader.api.RemoteAPIConfig.json \
    '.deprecatedapienabled = true | .deprecatedapilocalhostonly = true | .deprecatedapiport = 3128'

# MyJDownloader (optional)
MJ=org.jdownloader.api.myjdownloader.MyJDownloaderSettings.json
E="$(opt myjd_email)"; PW="$(opt myjd_password)"; N="$(opt myjd_device_name)"
if [ -n "$E" ] && [ -n "$PW" ]; then
    setjson "$MJ" --arg e "$E" --arg p "$PW" '.email = $e | .password = $p'
    echo "MyJDownloader-Konto gesetzt."
fi
if [ -n "$N" ]; then
    setjson "$MJ" --arg n "$N" '.devicename = $n'
fi
exit 0
