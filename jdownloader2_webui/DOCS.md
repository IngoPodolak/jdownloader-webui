# JDownloader 2 (Web-Oberfläche)

Dieses Add-on startet JDownloader 2 auf Basis des Docker-Images
[`jlesage/jdownloader-2`](https://hub.docker.com/r/jlesage/jdownloader-2) –
dasselbe Image, das auch ZimaOS verwendet. Die komplette JDownloader-Oberfläche
läuft im Browser und ist direkt in Home Assistant eingebunden
(Seitenleiste → **JDownloader**). MyJDownloader ist optional.

## Optionen

| Option | Bedeutung |
|---|---|
| `download_path` | Gilt beim ersten Start und wenn du den Wert hier änderst; sonst bleibt der in JDownloader eingestellte Ordner. Zielordner für Downloads, z. B. `/media/jdownloader` oder `/share/downloads` |
| `dark_mode` | Dunkles Design der Oberfläche |
| `click_n_load` | Klassisches Click'n'Load ohne Kopplungscode annehmen (JDownloader fragt je Webseite nach) |
| `ha_url` | Adresse von Home Assistant, wie du sie im Browser aufrufst, z. B. `https://ha.example.com`. Schaltet auf Port 9667 die Anmeldung mit dem Home-Assistant-Konto und die JDownloader-Oberfläche unter `/jd/` ein |
| `only_admins` | Nur Administratoren von Home Assistant dürfen sich dort anmelden. Ausschalten, damit jeder Benutzer seine eigene Liste bekommt |
| `myjd_email` / `myjd_password` | MyJDownloader-Konto (leer lassen, wenn nicht genutzt) |
| `myjd_device_name` | Gerätename in MyJDownloader |

## Links vom Browser senden (Link-Brücke)

Ersatz für die eingestellte MyJDownloader-Erweiterung, ohne Cloud-Konto. Im Heimnetz
`http://<ip-von-home-assistant>:9667` öffnen; dort gibt es:

1. eine **Erweiterung** für Chrome, Edge, Brave, Vivaldi und Opera (Rechtsklick und Click'n'Load),
2. ein **Lesezeichen** für jeden Browser,
3. **Click'n'Load ohne Erweiterung** über einen Windows-Befehl.

Der nötige **Kopplungscode** steht im Protokoll der App. Für einen neuen Code die Datei
`linkbruecke_code` im Konfigurationsordner löschen und die App neu starten, oder unter
**Verwaltung → Benutzer** einen neuen Code erstellen.

### Von unterwegs

Port 9667 nicht direkt am Router freigeben, sondern einen Tunnel oder Reverse-Proxy mit HTTPS
davor setzen, z. B. Cloudflare Tunnel: Hostname `links.example.com`, Ziel
`http://<ip-von-home-assistant>:9667`. In der Erweiterung diese Adresse als
„Adresse unterwegs“ eintragen; zuhause wird weiter der direkte Weg genutzt.

### Zuhause direkt statt über das Internet

**Verwaltung → Zuhause direkt** führt durch die Einrichtung, damit dieselben Adressen im Heimnetz direkt bei
Home Assistant landen. Die App ändert dabei weder den Router noch andere Apps; sie zeigt, was einzutragen ist, legt
auf Wunsch (auch für weitere Dienste mit eigener Adresse) `/share/nginx_proxy/jdownloader.conf` für die App „NGINX Home Assistant SSL proxy“ an und prüft das Ergebnis.

| Fernzugang | Umleitung |
|---|---|
| Cloudflare Tunnel mit eigener Domain | ja, mit eigenem Zertifikat (Let's Encrypt) |
| andere eigene Domain, DynDNS | ja, wenn die App Let's Encrypt den DNS-Anbieter unterstützt |
| eigener Reverse-Proxy im Heimnetz | ja, nur DNS-Einträge nötig |
| Nabu Casa (`ui.nabu.casa`) | nein; die Home-Assistant-App kann zuhause auf die Heimnetz-Adresse wechseln |
| VPN | nicht nötig |

Der Router muss eigene DNS-Einträge können. Die FRITZ!Box kann das nicht, dort hilft z. B. AdGuard Home.

Ist `ha_url` gesetzt, verlangen Startseite und JDownloader-Oberfläche die Anmeldung mit dem
Home-Assistant-Konto (gilt 14 Tage je Browser). Um alle Anmeldungen zu beenden, die Datei
`linkbruecke_sitzung` im Konfigurationsordner löschen und die App neu starten.

Links senden geht von außen nur mit Kopplungscode. Click'n'Load ohne Erweiterung (Weg 3) ist dort
gesperrt. Nach 10 falschen Codes wird der Absender 10 Minuten gebremst.

## Mehrere Benutzer

Mit `ha_url` und ausgeschaltetem `only_admins` kann sich jeder Benutzer von Home Assistant anmelden.
JDownloader selbst kennt nur eine Liste; die App merkt sich je Link, wer ihn hinzugefügt hat.

- **Benutzer** sehen nur ihre eigenen Links, Downloads und Captchas und laden in ihren Ordner
  (Standard: `<Downloadordner>/<Name>`) oder in Ordner, die für sie freigegeben sind. Die gemeinsame Passwortliste dürfen sie ansehen und ergänzen, aber nichts daraus löschen.
- **Warteschlange:** Alle Benutzer teilen sich eine Downloadliste. Sind vor den eigenen Downloads noch welche von anderen
  dran, zeigt ein rotes Feld, wie viele es sind, von wem und wie lange es etwa dauert.
- **Administratoren** schalten zwischen „Meine“ und „Alle“ um. „Meine“ enthält auch alles ohne
  bekannten Besitzer, z. B. Links aus der JDownloader-Oberfläche. Nur sie sehen Verwaltung
  und Link-Wächter.
- **Ordner freigeben:** unter **Verwaltung → Benutzer**. Mit RAIDPool ab 0.56.116 kommen die Freigaben, in die
  der Benutzer dort schreiben darf, automatisch dazu. Voraussetzung: Die Freigabe (oder der ganze Pool) ist in Home
  Assistant als Netzwerkspeicher eingebunden. Home Assistant selbst kennt keine Ordnerrechte je Benutzer.
- **JDownloader-Oberfläche:** je Benutzer ein- und ausschaltbar, sonst nur für Administratoren sichtbar. Wer sie
  sieht, kann dort alles: fremde Downloads, Accounts, Einstellungen und jeden Ordner.
- Jeder Benutzer hat einen **eigenen Kopplungscode**. Der erste Administrator, der sich anmeldet,
  übernimmt den bisherigen Code aus dem Protokoll.
- Geänderte Rechte in Home Assistant gelten nach der nächsten Anmeldung. Wer keinen Zugang mehr
  haben soll, wird zusätzlich unter **Verwaltung → Benutzer** entfernt.

Die Trennung gilt für die Webseite und die Erweiterung. Accounts, Tempo und Einstellungen sind gemeinsam,
und wer die Ordner anders erreicht (z. B. über Samba), sieht dort alle Dateien.

## Captchas und Rückfragen

Wartet JDownloader auf ein Captcha, ein Passwort oder eine andere Antwort, erscheint die Frage auf der
Webseite und mit der Erweiterung als Fenster. Auf der Startseite und in den Listen steht sie zusätzlich oben, bis sie
beantwortet ist. reCAPTCHA und hCaptcha brauchen die Erweiterung, einfache Bild-Captchas gehen auch ohne. Jeder Benutzer sieht die Fragen zu seinen Links, alles
Übrige sehen die Administratoren.

Bei passwortgeschützten Links werden vorher die zwei neuesten Passwörter aus der gemeinsamen Liste
probiert. Mehr nicht, weil viele Anbieter nach wenigen Fehlversuchen abbrechen.

## Link-Wächter

`http://<ip-von-home-assistant>:9667/waechter` prüft Ordner- und Sammellinks regelmäßig
(stündlich bis wöchentlich) und lädt nur Dateien, die neu dazugekommen sind.

- Links von Hand eintragen oder mit **Aus der Downloadliste wählen** übernehmen.
- Beim ersten Mal werden vorhandene Dateien nur gemerkt. Alternativ wird geladen, was im
  Zielordner noch fehlt.
- Bereits geladene Dateien bleiben gemerkt, auch wenn sie verschoben, umbenannt oder aus der
  Downloadliste entfernt wurden.
- Alle Dateien eines Links landen in einem Zielordner, Unterordner werden nicht nachgebildet.
- Eine Datei mit gleichem Namen und gleicher Adresse, aber neuem Inhalt gilt nicht als neu.

Die Liste liegt in `linkwaechter.json` im Konfigurationsordner. Der Wächter nutzt die lokale
JDownloader-Schnittstelle (Port 3128), die nur innerhalb der App erreichbar ist.

## Daten

- Einstellungen von JDownloader liegen im Add-on-Konfigurationsordner
  (`/addon_configs/<slug>/`) und bleiben bei Updates erhalten.
- Downloads unter `/media/...` sind in Home Assistant unter **Medien** sichtbar,
  unter `/share/...` z. B. über Samba.

## Optional: direkter Zugriff

Port 5800 kann in der Netzwerk-Konfiguration freigegeben werden, um die
Oberfläche ohne Home Assistant unter `http://<ip>:5800` zu öffnen.
Port 3129 wird nur für die MyJDownloader-Direktverbindung benötigt.
