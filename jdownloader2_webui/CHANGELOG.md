# Änderungen

## 26.09.1-46

- RAIDPool OS: Der JDownloader erscheint auf dem Laptop direkt im Fenster „Downloads“, ohne eigenes Browserfenster und ohne zweite Anmeldung. Angemeldet wird mit dem Zugang von Home Assistant, den Home Assistant bei jedem Mal selbst prüft. Voraussetzung ist wie bisher eine eingetragene `start_url`.

## 26.09.1-45

- Captchas und Rückfragen haben jetzt einen festen Platz oben auf der Startseite und in den Listen, mit Anbieter, Restzeit und Knopf zum Lösen. Sie erscheinen dort zusätzlich zum Fenster der Erweiterung und ohne sie.
- Wurde ein Download wegen eines verpassten Captchas übersprungen, lässt er sich dort mit einem Tipp noch einmal versuchen.
- Kann JDownloader ein Captcha gar nicht anzeigen (z. B. Cloudflare Turnstile), bekommt der betroffene Benutzer eine verständliche Meldung mit einem Knopf zur Seite des Anbieters. Bisher sahen das nur Administratoren, auf Englisch.
- Der Hinweis „Links wurden übersprungen“ hält die Downloads nicht mehr auf.

## 26.09.1-44

- Neuer roter Hinweis: Warten die eigenen Downloads, weil vorher noch welche eines anderen Benutzers dran sind, steht das jetzt mit Anzahl, Name und geschätzter Wartezeit auf der Startseite, in den Listen und im Fenster der Erweiterung (1.7.1).

## 26.09.1-43

- Behoben: Verlangte ein Anbieter ein reCAPTCHA oder hCaptcha, übersprang JDownloader den Download sofort („Übersprungen – Captcha-Eingabe erforderlich“), ohne jemanden zu fragen. Er wartet jetzt auf die Antwort aus der Erweiterung oder von der Webseite.

## 26.09.1-42

- Entpacken: Neuer Schalter „Sample-Dateien und Internet-Links weglassen“ in der Verwaltung. Probevideos und Dateien wie `.url` oder `.lnk` werden dann gar nicht erst aus dem Archiv geholt. Eigene Regeln in JDownloader bleiben erhalten.

## 26.09.1-41

- In RAIDPool Start entfällt die eigene Anmeldung: Die Startseite meldet den Benutzer mit seinem Home-Assistant-Konto an. Das geht nur von App zu App, mit einer Karte, die einmal gilt.

## 26.09.1-40

- Behoben: Hatte der Browser unter derselben Adresse früher direkt die klassische Oberfläche geöffnet, fing deren alter Hintergrunddienst die neuen Seiten ab. In RAIDPool Start blieb das Fenster dadurch leer. Die App entfernt ihn jetzt von selbst aus dem Browser.

## 26.09.1-39

- Die Seite lässt sich in RAIDPool Start einbetten, ohne eigenen Hintergrund und im selben Design. Dafür in den App-Optionen unter `start_url` die Adresse der Startseite eintragen. Alle anderen Webseiten bleiben gesperrt.

## 26.09.1-38

- Assistent „Zuhause direkt“: Neben Home Assistant und JDownloader lassen sich weitere Adressen eintragen, z. B. für Plex oder eine Fotoverwaltung. Zertifikat, Verteiler, Prüfung und Router-Anleitung berücksichtigen sie.

## 26.09.1-37

- Assistent „Zuhause direkt“ erkennt vor dem Router-Schritt, wenn Cloudflare für die Domain ECH-Schlüssel verteilt. Damit öffnen Chrome und Edge die umgeleiteten Adressen nicht. Er nennt die möglichen Auswege.

## 26.09.1-36

- Assistent „Zuhause direkt“: Anleitung für vertrauenswürdige Proxys an Home Assistant ab 2026.8 angepasst (jetzt in der Oberfläche statt in der configuration.yaml).

## 26.09.1-35

- Assistent „Zuhause direkt“: Knöpfe öffnen direkt die richtige App in Home Assistant, und es steht deutlicher da, wohin die Einstellungen gehören.

## 26.09.1-34

- Neuer Assistent „Zuhause direkt“ (Verwaltung, nur Administratoren): führt Schritt für Schritt dahin, dass die Adressen von unterwegs im Heimnetz ohne Umweg über das Internet laufen. Er fragt den Fernzugang ab (Cloudflare Tunnel, andere eigene Domain oder DynDNS, eigener Reverse-Proxy, Nabu Casa, VPN), liefert passende Einstellungen zum Kopieren und Anleitungen für gängige Router und prüft alles, bevor der Router umgestellt wird. Wo eine Umleitung nicht möglich ist, sagt er das und nennt die Alternative.
- Zu viele falsche Kopplungscodes bremsen hinter einem Reverse-Proxy nur noch das eine Gerät, wenn der Proxy `X-Real-IP` mitschickt.

## 26.09.1-33

- Lesezeichen: Wird es auf der JDownloader-Seite selbst angeklickt, stehen deren eigene Menülinks nicht mehr im Feld. Der Kopplungscode ist dort nur noch zu sehen, wenn er fehlt oder nicht stimmt.

## 26.09.1-32

- Die gemeinsame Passwortliste für Archive können jetzt alle Benutzer ansehen, auch als Vorschlag bei Passwortfragen. Löschen dürfen weiterhin nur Administratoren.

## 26.09.1-31

- Startseite: Traffic der Accounts mit Rest, Verbrauch und Knopf zum Neuabfragen. JDownloader kennt keinen Zeitpunkt fürs Auffüllen; die App merkt sich deshalb, wann wieder mehr da ist, und nennt ab dem zweiten Mal den voraussichtlich nächsten Zeitpunkt. Leere Accounts werden alle 30 Minuten neu geprüft.
- Startseite: Passwortliste für Archive direkt erreichbar.

## 26.09.1-30

- Downloads und Linksammler: Pakete nutzen auf breiten Bildschirmen die ganze Breite.
- Browser-Erweiterung 1.7.0: Alle Fenster (Symbol, Click'n'Load-Nachfrage, Captchas und Rückfragen) sehen aus wie die Webseite und übernehmen deren Theme. Als Symbol dient jetzt das der App. Dafür die Erweiterung einmal neu herunterladen und laden.

## 26.09.1-29

- Zeilen bei Downloads und Links: Die runden Symbole haben jetzt rundum den gleichen Abstand, die Rundungen passen zusammen.

## 26.09.1-28

- Ordner lassen sich durchsuchen, statt den Pfad zu tippen: beim Zielordner, beim Entpacken und bei den Benutzern. Administratoren sehen alle Ordner, andere nur die für sie freigegebenen.
- Ordner je Benutzer freigeben (Verwaltung → Benutzer). Ist RAIDPool ab 0.56.116 installiert, kommen dessen Freigaben mit Schreibrecht automatisch dazu.
- Je Benutzer einstellbar, ob die JDownloader-Oberfläche sichtbar ist. Voreinstellung: nur für Administratoren.

## 26.09.1-27

- Auf Wunsch bekommen neue Links automatisch den Unterordner „Filmtitel (Jahr)“ oder „Serientitel (Staffel 1)“ (Verwaltung → Ordner). Selbst gewählte Ordner bleiben.

## 26.09.1-26

- Unterordner-Vorschlag aus dem Paketnamen: „Filmtitel (Jahr)“ oder „Serientitel (Staffel 1)“. Die Staffel wird auch aus den Dateinamen gelesen. Der ganze Paketname bleibt als zweite Wahl.

## 26.09.1-25

- Unterordner aus dem Paketnamen: Punkte zwischen den Wörtern werden zu Leerzeichen.
- Die Seite bleibt bedienbar, auch wenn der Downloadordner gerade nicht antwortet.

## 26.09.1-24

- Erweiterung 1.6.0: Click'n'Load erkennt mehr Prüfungen, mit denen Seiten nach JDownloader suchen, auch wenn ein Werbeblocker sie sperrt, und geht nach einem Update der Erweiterung ohne Neuladen offener Seiten.
- Neues Click'n'Load-Protokoll in den Einstellungen der Erweiterung (nur Seite, Weg und Ergebnis, keine Links).

## 26.09.1-23

- Das Ablagefeld „Links hierher ziehen“ hat jetzt in jedem Design einen gestrichelten Rand.

## 26.09.1-22

- Erweiterung 1.5.0: Das Symbol zeigt, ob du verbunden bist, dazu Tempo, laufende Pakete, offene Fragen, freien Platz und Links zur Webseite. Die Einstellungen liegen hinter dem Zahnrad.
- Fragen erscheinen auch dann als Fenster, wenn gerade die JDownloader-Oberfläche offen ist.

## 26.09.1-21

- Neue Themes für Startseite und Listen: Standard, Dunkel, Hell, OLED, Smart Mirror, Frosted Glass, Frosted Hell, Liquid Glass, Window Glow, OLED rot und Mushroom.
- „Wie im Dashboard“ folgt dem Design, das in Home Assistant für alle Dashboards gewählt ist (Rondo oder Stil-Umschalter). Ohne diese Wahl gilt hell oder dunkel wie im Gerät.

## 26.09.1-20

- Hinweis statt Häkchen beim Archivpasswort: JDownloader merkt sich passende Passwörter selbst.

## 26.09.1-19

- **Rückfragen von JDownloader** erscheinen wie Captchas auf der Webseite und mit der Erweiterung 1.4.0 als Fenster: Passwort für Links und Archive, Zugangsdaten, „Datei existiert schon“ und Ja/Nein-Fragen.
- Passwort für Links: Zuerst werden bis zu zwei Passwörter aus der gemeinsamen Liste probiert, danach wird gefragt. Eine Eingabe lässt sich gleich in die Liste aufnehmen.

## 26.09.1-18

- Übersprungene Pakete und Dateien werden wieder als übersprungen angezeigt.

## 26.09.1-17

- „Nur übernehmen“ startet den Download wirklich nicht mehr von selbst. Play startet JDownloader, falls er angehalten ist.
- Die Meldung „Download fertig“ kommt auch, wenn JDownloader fertige Einträge sofort löscht.

## 26.09.1-16

- Dateilisten zeigen intern an, ob sich ein Link einem Benutzer zuordnen lässt.

## 26.09.1-15

- **Eigene Listen je Benutzer:** Jeder Benutzer aus Home Assistant sieht nur seine Links und Downloads, mit eigenem Ordner, eigenen Favoriten und eigenem Kopplungscode. Administratoren schalten zwischen „Meine“ und „Alle“ um. Dafür die Option `only_admins` ausschalten.
- **Kompakte Zeilen:** Pakete und Dateien klappen beim Antippen aus und zeigen dann Details und Funktionen.
- **Neue Seite „Verwaltung“** (nur Administratoren): Entpacken, gemeinsame Passwortliste, Accounts, Benutzer, Tempo mit Zeitplan, Update und Neustart. Ein Passwort hinzufügen darf jeder Benutzer.
- **Mehr Funktionen:** Entpacken starten und abbrechen, Passwort je Paket, Reihenfolge, Zusammenlegen, nach Anbieter teilen, Dateien umbenennen, Fortsetzen, danach anhalten, Offline-Links entfernen, Links kopieren, Qualität und Format wählen.
- **Meldungen in Home Assistant** bei „Download fertig“ und „Captcha wartet“, je Benutzer einstellbar.
- Erweiterung 1.3.0: wird für Benutzer mit eigenem Kopplungscode an der Zuhause-Adresse gebraucht.
- Nach dem Update ist einmal eine neue Anmeldung nötig.

## 26.09.1-14

- Linksammler: Jedes Paket zeigt seinen Zielordner, der sich mit einem Klick darauf ändern lässt, und hat einen Play-Knopf, der es in die Downloads verschiebt und startet.

## 26.09.1-13

- Captchas lassen sich direkt auf der Webseite lösen. Die Erweiterung 1.2.0 meldet sie als eigenes Fenster und kann auch reCAPTCHA und hCaptcha anzeigen.

## 26.09.1-12

- „Zuletzt benutzt“ zeigt nur noch Ordner, die sich auch auswählen lassen.

## 26.09.1-11

- Zielordner wählen: Favoritenleiste, zuletzt benutzte Ordner (auch aus JDownloader) und Unterordner, vorhandene oder neue.

## 26.09.1-10

- Downloadliste und Linksammler fassen geteilte Archive (.part1.rar, .r00, .7z.001, .z01 …) zu einem Eintrag zusammen und zeigen fehlende Teile an.

## 26.09.1-9

- Neu: Downloadliste und Linksammler direkt in der Weboberfläche, nach Paketen gruppiert, mit Auswahl einzelner Dateien, Zielordner und Priorität je Paket.
- Neu: wichtigste Einstellungen (gleichzeitige Downloads, Tempolimit).
- Alle Unterseiten im selben Design mit gemeinsamer Leiste.

## 26.09.1-8

- Ein in JDownloader geänderter Downloadordner bleibt nach einem Neustart erhalten.
- Die Startseite zeigt den eingestellten Ordner und dessen freien Platz.

## 26.09.1-7

- Neue Startseite auf Port 9667: Tempo mit Verlauf, Downloads mit Fortschritt, Starten/Anhalten, Ablagefläche für Links sowie .dlc- und .txt-Dateien, schwebende Leiste. Themes Glas, Schwarz, Spiegel, Hell und Automatisch.

## 26.09.1-6

- Neu: Anmeldung mit dem Home-Assistant-Konto und JDownloader-Oberfläche über Port 9667 bzw. die eigene Internet-Adresse (Option `ha_url`).
- Der Kopplungscode wird nach der Anmeldung automatisch eingetragen.

## 26.09.1-5

- Neu: Link-Wächter. Prüft gespeicherte Ordner- und Sammellinks regelmäßig und lädt nur neu dazugekommene Dateien.

## 26.09.1-4

- Link-Brücke auch von unterwegs nutzbar (über Tunnel/Reverse-Proxy mit HTTPS), Erweiterung 1.1.0 mit zweiter Adresse.
- Click'n'Load ohne Code ist von außen gesperrt, falsche Kopplungscodes werden gebremst.

## 26.09.1-3

- Neu: Link-Brücke auf Port 9667 mit eigener Browser-Erweiterung (Rechtsklick, Click'n'Load), Lesezeichen für jeden Browser und Click'n'Load ohne Erweiterung.
