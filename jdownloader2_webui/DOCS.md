# JDownloader 2 (Web-Oberfläche)

Dieses Add-on startet JDownloader 2 auf Basis des Docker-Images
[`jlesage/jdownloader-2`](https://hub.docker.com/r/jlesage/jdownloader-2) –
dasselbe Image, das auch ZimaOS verwendet. Die komplette JDownloader-Oberfläche
läuft im Browser und ist direkt in Home Assistant eingebunden
(Seitenleiste → **JDownloader**). MyJDownloader ist optional.

## Optionen

| Option | Bedeutung |
|---|---|
| `download_path` | Zielordner für Downloads, z. B. `/media/jdownloader` oder `/share/downloads` |
| `dark_mode` | Dunkles Design der Oberfläche |
| `click_n_load` | Klassisches Click'n'Load ohne Kopplungscode annehmen (JDownloader fragt je Webseite nach) |
| `myjd_email` / `myjd_password` | MyJDownloader-Konto (leer lassen, wenn nicht genutzt) |
| `myjd_device_name` | Gerätename in MyJDownloader |

## Links vom Browser senden (Link-Brücke)

Ersatz für die eingestellte MyJDownloader-Erweiterung, ohne Cloud-Konto. Im Heimnetz
`http://<ip-von-home-assistant>:9667` öffnen; dort gibt es:

1. eine **Erweiterung** für Chrome, Edge, Brave, Vivaldi und Opera (Rechtsklick und Click'n'Load),
2. ein **Lesezeichen** für jeden Browser,
3. **Click'n'Load ohne Erweiterung** über einen Windows-Befehl.

Der nötige **Kopplungscode** steht im Protokoll der App. Für einen neuen Code die Datei
`linkbruecke_code` im Konfigurationsordner löschen und die App neu starten.

### Von unterwegs

Port 9667 nicht direkt am Router freigeben, sondern einen Tunnel oder Reverse-Proxy mit HTTPS
davor setzen, z. B. Cloudflare Tunnel: Hostname `links.example.com`, Ziel
`http://<ip-von-home-assistant>:9667`. In der Erweiterung diese Adresse als
„Adresse unterwegs“ eintragen; zuhause wird weiter der direkte Weg genutzt.

Von außen geht alles nur mit Kopplungscode. Click'n'Load ohne Erweiterung (Weg 3) ist dort
gesperrt. Nach 10 falschen Codes wird der Absender 10 Minuten gebremst.

## Daten

- Einstellungen von JDownloader liegen im Add-on-Konfigurationsordner
  (`/addon_configs/<slug>/`) und bleiben bei Updates erhalten.
- Downloads unter `/media/...` sind in Home Assistant unter **Medien** sichtbar,
  unter `/share/...` z. B. über Samba.

## Optional: direkter Zugriff

Port 5800 kann in der Netzwerk-Konfiguration freigegeben werden, um die
Oberfläche ohne Home Assistant unter `http://<ip>:5800` zu öffnen.
Port 3129 wird nur für die MyJDownloader-Direktverbindung benötigt.
