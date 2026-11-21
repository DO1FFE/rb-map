# Umstellung auf ZÄPP-Fahrzeugdaten

Am 25.10.2026 (Europe/Berlin) auf `https://rb.do1ffe.de` übernommen.

Die Fahrzeuganzeige verwendet den ZÄPP-/ivanto-MQTT-Strom. Linie, Ziel und
Fahrzeugkennung stammen aus dessen Meldungen. Es gibt keinen Rückfall auf
GTFS-Fahrplanschätzungen. GTFS bleibt ausschließlich für die Haltestellenebene
in Verwendung. Kursnummer und GPS-Messzeit bleiben unbekannt.

Geprüft wurden:

- 30 erfolgreiche Python-Tests: Nutzlastprüfung, Stadtfilter, Ablauf nach
  60 Sekunden, Offline-/Retained-Verhalten, Wiederverbindung, Flask-API und
  bestehende Fahrplan-Hilfsfunktionen.
- Acht erfolgreiche JavaScript-Verhaltenstests: Marker- und Popup-Erhalt,
  Filter, Ausgabe fremder Texte, Verbindungsfehler, Uhrabweichung und Tab-Rückkehr.
- Echter MQTT-Empfang zunächst in einer separaten Prüfkopie, anschließend über
  die öffentliche Website: Verbindung und Abonnement bestätigt, neue
  Fahrzeugmeldungen verarbeitet, keine ungültigen Meldungen im Prüffenster.
- Chromium-Prüfung mit Desktop- und Mobilansicht: keine JavaScript-Fehler,
  sichtbare Fahrzeuge, funktionierender Linienfilter, bleibende Popups,
  korrektes mobiles Layout und Copyright-Footer.
- Python-Abhängigkeiten ohne Konflikte sowie Prüfung der übernommenen Dateien
  gegen ihre SHA-256-Werte. Andere vorhandene Projektdateien blieben erhalten.

Die Testprotokolle, API-Prüfung, Screenshots, Paketversionen und Übernahmebelege
liegen lokal unter `pruefbelege/`. Die Zeitangaben in den JSON-Belegen sind UTC.
Die Fahrzeuganzahl ist eine Momentaufnahme, keine Vollständigkeitszusage.

Der bisherige Dateistand und die ursprüngliche Dienstdefinition wurden unter
`/home/do1ffe/rb-map-sicherungen/2026-10-25_00-21-53` gesichert.
Der Dienst `rb-map.service` verwendet jetzt die Projektumgebung `.venv` über
`/etc/systemd/system/rb-map.service.d/zaepp-venv.conf`.

Die separate Prüfserverinstanz wurde nach der erfolgreichen Übernahme beendet.

## Vereinfachte Fahrzeugdetails am 25.10.2026

Karten-Popups und Fahrzeugliste zeigen ausschließlich Linie, Ziel und Auslastung.
Das neue API-Feld `auslastungen` übernimmt die Stufen aus `fillLevels`.
Fehlende oder ungültige Angaben werden als „Unbekannt“ dargestellt; mehrere
Werte bleiben in ihrer ursprünglichen Reihenfolge erhalten.

32 Python-Tests und neun JavaScript-Tests bestanden. Desktop und Mobilansicht
wurden zunächst in der Prüfkopie und danach auf der öffentlichen Website mit
echten ZÄPP-Meldungen geprüft: jeweils genau drei Detailangaben, keine
JavaScript-Fehler, kein horizontaler Überlauf und vorhandener Copyright-Footer.
Die API-Prüfung bestätigte das Auslastungsfeld für alle 13 Fahrzeuge im Prüffenster.
Belege: `pruefbelege/details-*`.

Sicherung vor dieser Änderung:
`/home/do1ffe/rb-map-sicherungen/2026-10-25_00-32-57-fahrzeugdetails`.

## Auslastungsbalken am 25.10.2026

Jeder Fahrzeugmarker zeigt rechts neben der Liniennummer einen senkrechten
Balken mit drei Segmenten: EMPTY unten grün, HALF zusätzlich Mitte orange,
FULL zusätzlich oben rot. Inaktive Segmente und UNKNOWN bleiben grau.
Bei mehreren Werten wird die höchste bekannte Stufe dargestellt; die Details
und die Textbeschriftung am Balken behalten sämtliche Angaben.
Auslastungsänderungen aktualisieren das Icon am vorhandenen Marker.

Neun JavaScript-Verhaltenstests bestanden, einschließlich eines isolierten
Auslastungswechsels mit unverändertem Marker und offenem Popup. Ein unabhängiger
Code-Review ergab keine Befunde. In Chromium wurden alle vier Stufen mit lokalen
Beispieldaten auf Desktop und Mobilgerät geprüft: Segmentfarben und Reihenfolge,
senkrechte Anordnung, Beschriftung, Popup per Balkenklick und Layout.
Anschließend wurde die öffentliche Website mit echten ZÄPP-Meldungen geprüft
(zehn bzw. elf Marker in den beiden Ansichten, EMPTY und UNKNOWN); keine
JavaScript-Fehler und weiterhin genau drei Angaben in den Fahrzeugdetails.

Belege: `pruefbelege/balken-*` und `pruefbelege/auslastungsbalken-browser.cjs`.
Sicherung: `/home/do1ffe/rb-map-sicherungen/2026-10-25_00-41-02-auslastungsbalken`.

## Anzeigezeitraum und längere Liniennamen am 25.10.2026

Der Schieberegler bietet 60, 120 und 300 Sekunden sowie 30 Minuten, eine Stunde
und sechs Stunden. Neu geöffnete Karten starten mit 60 Sekunden; die Auswahl
betrifft nur die jeweilige Ansicht. Die erste Umsetzung bewahrte je Fahrzeug die
letzte empfangene Position bis zu sechs Stunden im Arbeitsspeicher auf; kurze
Abfragen löschten den Bestand nicht. Die später ergänzte dauerhafte Speicherung
und Offline-Archivierung sind im Abschnitt „Dauerhafter Sechs-Stunden-Speicher“
dokumentiert und ersetzen das damalige Verhalten bei Neustarts und Offline-Meldungen.

Positionen ab 60 Sekunden oder ohne bestätigte aktuelle Verbindung werden bei
längeren Zeiträumen blasser und gestrichelt angezeigt. Versionsprüfungen verhindern,
dass verspätete Antworten eine neue Auswahl überschreiben. Ein Bereichswechsel
startet sofort eine neue Abfrage, auch wenn eine ältere Anfrage noch läuft.
NE11, NE12 und andere längere Liniennamen erhalten einen größeren Kreis ohne
Zeilenumbruch; Anker und Popupversatz folgen dessen Durchmesser.

40 Python-Tests und 15 JavaScript-Verhaltenstests bestanden. Geprüft sind unter
anderem alle Zeitraumgrenzen, Standardwerte, nicht destruktive Cacheabfragen,
ungültige API-Parameter, Offline/Retained-Verhalten, schnelle Bereichswechsel,
verspätete Fahrzeug-/Status-/Linienantworten und Altersänderungen ohne neuen Abruf.

Chromium-Prüfung auf Desktop und Mobilgerät: alle sechs Reglerstufen mit lokalen
Beispieldaten und anschließend echten ZÄPP-Daten auf der öffentlichen Website,
Tastaturbedienung, Rückkehr auf 60 Sekunden, Neuladen mit Standardwert, weiterhin
drei Detailangaben, keine JavaScript-Fehler oder horizontaler Überlauf. Die
Textabmessungen von NE11, NE12 und NE 13 wurden gegen die 40-Pixel-Kreise geprüft;
auch die öffentliche Website zeigte NE11 und NE12 vollständig in beiden Ansichten.

Belege: `pruefbelege/zeitraum-*`.
Sicherung: `/home/do1ffe/rb-map-sicherungen/2026-10-25_00-52-33-zeitraumregler`.

## Empfangsalter im Fahrzeug-Popup am 25.10.2026

Jedes Fahrzeug-Popup zeigt zusätzlich „Letzter Empfang: vor …“. Bis 59 Sekunden
werden ganze Sekunden angezeigt, danach ganze Minuten, ab einer Stunde Stunden
und verbleibende Minuten. Die Zeit basiert auf der korrigierten Serverzeit.
Beim Öffnen und jede Sekunde aktualisiert sich nur die Zeitangabe im sichtbaren
Popup; neue Fahrzeugmeldungen setzen das Empfangsalter entsprechend zurück.
Die Fahrzeugliste behält ihre drei bisherigen Angaben.

17 JavaScript-Tests bestanden, einschließlich Formatgrenzen, Singular/Plural,
serverbasierter Uhr, Aktualisierungstakt und Popupöffnung. Desktop und Mobil
wurden in Chromium geprüft: Übergänge 59 Sekunden zu einer Minute und 59 Minuten
zu einer Stunde bei geöffnetem Popup, Rücksetzen durch eine neue Meldung,
Stunden mit Restminuten, stabiler Marker und keine JavaScript-Fehler. Anschließend
zeigte die öffentliche Website das Empfangsalter mit echten ZÄPP-Daten in beiden
Ansichten korrekt an. Der Server wurde nicht neu gestartet; sein Cache blieb erhalten.

Belege: `pruefbelege/empfangsalter-*`.
Sicherung: `/home/do1ffe/rb-map-sicherungen/2026-10-25_00-58-02-empfangsalter`.

## Rücknehmbare Modernisierung am 25.10.2026

Die Karte hat eine kompakte Filterleiste, ein aufklappbares Zeitraummenü und
ein Informationsfenster für Quelle und Legenden. Fahrzeugkarten zeigen Linie,
Ziel und Auslastung; ihre Auswahl zentriert das betreffende Fahrzeug und öffnet
sein Popup mit Empfangsalter. Die mobile Fahrzeugliste lässt sich über ihren
Kopf öffnen, schließen oder ziehen. Farben, Abstände, Schrift und Popups wurden
vereinheitlicht. ZÄPP-Anbindung, Auslastungsstufen und Anzeigezeiträume bleiben
erhalten; neue Ansichten beginnen weiterhin mit 60 Sekunden.

21 JavaScript-Verhaltenstests bestanden, darunter die Auswahl anhand der neuesten
Position, der Erhalt des Tastaturfokus bei automatischen Aktualisierungen und das
Einklappen der mobilen Liste beim direkten Anklicken eines Kartenmarkers.
Zwei Flask-Integrationstests bestätigen die Startseite mit Copyright und den
Kartenaufruf ohne GTFS-Download. Chromium-Prüfungen mit gezielten Beispieldaten
bestanden bei 1440 × 1000, 390 × 844, 320 × 568 und 844 × 390 Pixeln: Filter,
alle Zeitraumstufen, Informationstaste, Tastaturbedienung, mobile Ziehgeste,
sichtbare Popups und kein horizontaler Überlauf oder JavaScript-Fehler.

Die Rücknahmehilfe prüft Dateihashes, sichert vor dem Wiederherstellen erneut
und bricht bei späteren eigenen Änderungen ab. Elf isolierte Tests bestanden,
einschließlich Pfadschutz, wiederholter Rücknahme und unterbrochenem Austausch.
Die Rücknahme betrifft ausschließlich die sieben Dateien dieser Modernisierung.
Ein Dienstneustart lädt die HTML-Vorlage neu. Die inzwischen ergänzte SQLite-
Speicherung erhält dabei die noch gültigen Positionen; siehe den Abschnitt
„Dauerhafter Sechs-Stunden-Speicher“.

Belege: `pruefbelege/modernisierung-*` und `pruefbelege/ruecknahme-*`.
Sicherung und Anleitung:
`/home/do1ffe/rb-map-sicherungen/2026-10-25_07-34-21-vor-modernisierung/ANLEITUNG.txt`.

Die vollständige Rücknahme wurde zusätzlich an einer separaten Kopie des fertigen
Dateistands durchgeführt: fünf Dateien bytegenau wiederhergestellt, zwei neue
Gestaltungsdateien entfernt und eine unbeteiligte Datei erhalten. Alle 17 Tests
der wiederhergestellten vorherigen Gestaltung bestanden.

Nach der Bereitstellung bestanden dieselben vier Chromium-Ansichten auch auf
https://rb.do1ffe.de mit echten ZÄPP-Meldungen, ohne JavaScript-Fehler. Der Dienst
ist aktiv, MQTT-Verbindung und Abonnement sind bestätigt. Die abschließende
Rücknahmeprüfung am Originalprojekt war erfolgreich und blieb rein lesend.

## Abhängige Fahrzeugart- und Linienauswahl am 25.10.2026

Der Verkehrsmittelfilter steht auf Desktop und Handy vor der Linie, auch in der
Tastaturreihenfolge. „Bus“ begrenzt die Linienauswahl auf Buslinien und Karte
sowie Fahrzeugliste auf Busse. Beim Wechsel der Fahrzeugart wird eine unpassende
Linie auf „Alle Linien“ zurückgesetzt; eine passende bleibt erhalten. „Alle“
stellt die vollständige Linienauswahl wieder her. Kurzzeitig fehlende ausgewählte
Linien bleiben bei regulären Aktualisierungen als solche gekennzeichnet erhalten.
Verspätete Linienantworten berücksichtigen die inzwischen ausgewählte Fahrzeugart.

26 JavaScript-Verhaltenstests bestanden, darunter fünf neue Fälle für die
Filterabhängigkeit und automatische Aktualisierungen. Der Flask-Startseitentest
bestand. Chromium prüfte die Filterreihenfolge, Tabulatorbedienung,
Fahrzeuglisten und Kartenmarker bei 1440 × 1000, 390 × 844, 320 × 568 und
844 × 390 Pixeln mit gezielten Beispieldaten. „Straßenbahn“ bleibt auch auf dem
kleinen Bildschirm vollständig lesbar. Keine JavaScript-Fehler oder horizontaler
Überlauf festgestellt.

Belege: `pruefbelege/verkehrsmittelfilter-*`.
Separate Sicherung und Rücknahme-Anleitung:
`/home/do1ffe/rb-map-sicherungen/2026-10-25_08-06-19-verkehrsmittelfilter/ANLEITUNG.txt`.
Für die Rücknahme des damaligen Gesamtstands wurde zuerst diese Filteränderung
zurückgenommen. Die vollständige heutige Reihenfolge steht im Abschnitt
„Dauerhafter Sechs-Stunden-Speicher“ und in der README.

Nach der Veröffentlichung bestanden dieselben Browserprüfungen in allen vier
Ansichten mit echten ZÄPP-Daten auf rb.do1ffe.de. Je nach Prüfzeit waren 18 bis
24 Busse sichtbar; die Linienauswahl enthielt ausschließlich Buslinien. Keine
JavaScript-Fehler. Zusätzlich wurde die Lesbarkeit bei 361 Pixeln geprüft.
Die vollständige Rücknahme an einer Kopie stellte alle sechs Originaldateien
bytegenau wieder her; die 21 Tests des vorherigen Stands bestanden. Die rein
lesende Rücknahmeprüfung am Originalprojekt war ebenfalls erfolgreich.

## Fahrzeugnachführung bei offenem Popup am 25.10.2026

Wenn das ausgewählte Fahrzeug ein geöffnetes Popup hat und neue Koordinaten
eintreffen, wird die Karte bei unveränderter Zoomstufe nachgeführt. Mobil bleibt
der bisherige Versatz für das Popup erhalten. Die Kamera wird vor dem Versetzen
des Markers angepasst, damit das Popup nicht zuerst an der alten Kartengrenze
eine zusätzliche Verschiebung auslöst. Unveränderte Positionen lösen keine
Nachführung aus. Ein geschlossenes Popup, Filterausschluss, Ablauf oder Entfernen
des Fahrzeugs beendet die Nachführung; eine erneute Auswahl kann sie aktivieren.

31 JavaScript-Verhaltenstests bestanden. Fünf neue Fälle prüfen Desktop und Mobil,
getrennte Änderungen von Breiten- und Längengrad, Zoomerhalt, unveränderte Positionen
und reine Zeit-/Auslastungsänderungen, Popup-Schließen und Wiederöffnen,
Auswahlwechsel sowie gefilterte, abgelaufene und entfernte Fahrzeuge.

Belege: `pruefbelege/nachführung-*`.
Sicherung und Rücknahme-Anleitung:
`/home/do1ffe/rb-map-sicherungen/2026-10-25_08-14-43-fahrzeugnachführung/ANLEITUNG.txt`.

Chromium-Prüfungen mit ausschließlich browserseitigen Beispieldaten bestanden
lokal und auf rb.do1ffe.de bei 1440 × 1000, 390 × 844, 320 × 568 und 844 × 390
Pixeln. Nachführung, Zoomerhalt, gleiche Marker-/Popupobjekte, unveränderte Position,
Popup-Schließen und Auswahlwechsel sind bestätigt. Auf schmalen Ansichten bis
360 Pixeln steht die Statusleiste bei offenem Popup links unten, damit sie den
Zieltitel nicht überdeckt. Popup, Status und Zoomsteuerung bleiben zugänglich.
Keine JavaScript- oder Konsolenfehler.

Zusätzlich mit unveränderten echten ZÄPP-Daten geprüft: Ein fahrender Bus der
Linie 170 erhielt eine neue Position; Karte und geöffnetes Popup folgten ihm
bei gleichbleibendem Zoom 15 und unveränderten Marker-/Popupobjekten.
Der Flask-Startseitentest bestand. Die vollständige Rücknahme stellte an einer
Kopie alle sechs vorherigen Dateien bytegenau wieder her; deren 26 Verhaltenstests
bestanden. Die abschließende Rücknahmeprüfung am Originalprojekt war rein lesend
und erfolgreich. Die vorherigen Sicherungen bleiben nach Rücknahme nutzbar.

## Dauerhafter Sechs-Stunden-Speicher am 25.10.2026

Die Ursachenprüfung zeigte: Der gewählte Anzeigezeitraum wurde bereits korrekt
an die API übertragen. Eine Position ohne weitere Meldung blieb nach 61 Sekunden
bei `zeitraum=300` und `zeitraum=21600` enthalten. Eine zusätzliche Offline-Meldung
löschte sie jedoch auch aus diesen längeren Zeiträumen. Der neue Speicher trennt
deshalb die Anzeige von der Aufbewahrung der letzten gültigen Stadtposition.

Eine unabhängige MQTT-Beobachtung am 25.10.2026 von 07:43:20 bis 07:44:50 UTC
bestätigte den Fehler mit echten Daten: 685 Live-Meldungen enthielten 17
Offline-Ereignisse. Bei allen 16 innerhalb des Beobachtungsfensters nachgeprüften
Offline-Ereignissen fehlte das Fahrzeug anschließend in der öffentlichen 6h-API;
das letzte Ereignis wurde nicht mehr nachgeprüft. Zuvor im API-Bestand vorhandene
Beispiele waren 494 / U18 nach 13,56 Sekunden, 282 / 103 nach 74,52 Sekunden,
219 / 104 nach 98,79 Sekunden und 1219 / 105 nach 95,54 Sekunden seit ihrem
letzten Positionsempfang. Dies belegt den Löschpfad, keine feste 60-Sekunden-Frist
des Anbieters. Die Beobachtung veröffentlichte keine MQTT-Nachrichten und
beendete den eigenen Client anschließend regulär.

Je Fahrzeug wird nun die letzte gültige Position innerhalb Essens zusätzlich
in SQLite gespeichert. Standard ist `data/zaepp_positionen.sqlite3`, ein anderer
Pfad kann über `ZAEPP_CACHE_DB` gesetzt werden. Offline- und Stadtaustrittsmeldungen
setzen `archiviert: true`, ohne die Position oder ihre ursprüngliche Empfangszeit
zu ändern. Die Standardansicht blendet solche Fahrzeuge aus; längere Zeiträume
zeigen die letzte Stadtposition bis zur ausgewählten Altersgrenze. Eine neue
gültige Stadtposition ersetzt den Eintrag und hebt die Archivierung auf.

Beim Neustart wird das Alter aus der ursprünglichen UTC-Empfangszeit berechnet.
Die bereits vergangene Zeit zählt weiter, und wiederhergestellte Positionen
gelten zunächst als unbestätigt. Retained-Meldungen und wiederholte Offline-
Meldungen erneuern die Empfangszeit nicht. Die sechs Stunden beginnen daher
nur mit einer neuen gültigen Position. Abgelaufene Einträge werden entfernt;
gespeicherte Daten werden vor der Wiederherstellung auf Schema, Kennung, Quelle,
Stadtgrenze und gültige Empfangszeit geprüft.

SQLite-Zugriffe sind durch eine Sperre geschützt und werden atomar ausgeführt.
Ein Datenbankfehler unterbricht den Liveempfang im Arbeitsspeicher nicht. Er wird
in `/api/status` als `speicherfehler` gemeldet und bleibt auch nach einem einzelnen
später erfolgreichen Zugriff sichtbar, weil fehlgeschlagene Schreibvorgänge
dadurch nicht automatisch nachgeholt wurden.

31 gezielte Python-Tests bestanden. Sie prüfen insbesondere Offline-Archivierung,
Stadtaustritt, unveränderte Empfangszeiten, Wiederherstellung nach Neustart,
Grenzen bei 60 und 300 Sekunden sowie exakt sechs Stunden, Retained-Meldungen,
neue gültige Positionen nach Archivierung, Übernahme vorhandener echter API-Daten,
ungültige gespeicherte Felder, Datenbankfehler und parallele Zugriffe.

Anschließend bestanden alle 54 Python-Tests und 33 JavaScript-Verhaltenstests.
Die unabhängige Codeprüfung fand zusätzlich einen Grenzfall: Durch normalisierte
Zusatzfelder kann eine gültige MQTT-Nutzlast im Dateispeicher größer als 64 KiB
werden. Dafür gilt jetzt eine eigene Grenze von 512 KiB für gespeicherte
Positionen; die MQTT-Eingangsgrenze bleibt bei 64 KiB. Ein Regressionstest
bestätigt die Wiederherstellung solcher Positionen nach einem Neustart.

Chromium-Prüfungen bestanden auf Desktop und Handy mit einer echten lokalen
Flask-API und einer temporären SQLite-Datei. Kontrollierte Dienst- und Browserzeit
prüften Sichtbarkeit nach 59 und 61 Sekunden, Offline-Archivierung, Wechsel
zwischen 60, 300 und 21.600 Sekunden, Wiederherstellung nach Dienstneustart,
Neuladen der Seite sowie den Ablauf genau bei 300 Sekunden. Nach dem Wechsel
auf sechs Stunden erschien die dann 300 Sekunden alte Position wieder.
Es gab keine JavaScript-Fehler; der Prüfserver wurde anschließend beendet.
Diese gezielten Prüfungen nutzten Testpositionen und änderten keine Produktivdaten.
Beleg: `pruefbelege/speicherung-browser-final/ergebnis.json`.

Beleg der ursprünglichen Ursache:
`pruefbelege/speicher-mqtt-beobachtung.json`.
Separate Sicherung und Rücknahme-Anleitung:
`/home/do1ffe/rb-map-sicherungen/2026-10-25_08-41-58-sechs-stunden-speicher/ANLEITUNG.txt`.
Für die Rückkehr zum Stand vor dieser Speicheränderung zuerst spätere Änderungen
zurücknehmen, danach die Speicheränderung und bei Bedarf die Fahrzeugnachführung,
die Filteränderung und zuletzt die Modernisierung. Die jeweils vollständige
Rücknahmekette steht in der README. Die bisherigen Abschnitte halten die Prüfungen
der jeweiligen damaligen Änderungen fest.


### Bereitstellung und Prüfung mit echten Daten

Am 25.10.2026 um 07:52 UTC wurden die 13 geänderten Dateien bereitgestellt.
Unmittelbar vor dem Dienstwechsel wurden alle 89 damals vorhandenen echten
Positionen aus der Sechs-Stunden-API übernommen. Die ursprünglichen Empfangszeiten
blieben erhalten. Es wurden keine Testpositionen in den Produktivspeicher geschrieben.

Ein anschließender tatsächlicher Dienstneustart stellte sämtliche inzwischen
vorhandenen 92 Positionen mit identischen Koordinaten und Empfangszeiten wieder her.
Die Positionen waren dabei zunächst unbestätigt; neue MQTT-Meldungen bestätigten
sie wieder. Der Empfänger verband sich erfolgreich, und die Status-API meldete
keine Speicher- oder Verbindungsfehler. SQLite meldete bei `PRAGMA quick_check` den
Zustand `ok`.

Die öffentliche API bestätigte die Behebung auch für echte Offline-Ereignisse:
Bei 300 Sekunden waren unter anderem die archivierten Fahrzeuge 461 / 101 mit
79 Sekunden Alter, 646 / 109 mit 106 Sekunden und 1161 / 170 mit 67 Sekunden
weiter enthalten. Die 60-Sekunden-Abfrage blendete sie aus. Bei sechs Stunden
erschienen zusätzlich Positionen mit 329 und 1.634 Sekunden Alter.

Die vollständige Rücknahme wurde an einer isolierten Projektkopie durchgeführt.
Alle 13 Dateien entsprachen danach ihren Originalprüfsummen; die gespeicherte
Datendatei blieb unberührt. Anschließend bestanden die vorherigen 40 Python- und
31 JavaScript-Tests, und die Prüfsummenprüfung der unmittelbar vorangegangenen
Sicherung zur Fahrzeugnachführung war wieder erfolgreich.

Belege: `pruefbelege/speicher-bereitstellung.json`,
`pruefbelege/speicherung-neustart-live.json`,
`pruefbelege/speicherung-api-öffentlich.json` und
`pruefbelege/speicher-rücknahme-ergebnis.json`.

Die öffentliche Chromium-Prüfung auf Desktop und Handy bestätigte 88 Fahrzeuge
bei 60 Sekunden, 95 bei 300 Sekunden und 96 bei sechs Stunden. Die erweiterten
Zeiträume zeigten sieben beziehungsweise acht blasse ältere Positionen, darunter
sechs archivierte Fahrzeuge. Zurück bei 60 Sekunden verschwanden diese Marker.
Das Popup zeigte das Empfangsalter korrekt, unter anderem „vor 28 Minuten“.
Echte Positionsänderungen der Busse 155 / 139 und ShuttleB / 1119 führten die Karte
bei geöffnetem Popup und unverändertem Zoom 15 weiter nach. Es gab keine
JavaScript-Fehler oder Layoutüberläufe. Ein HTTP-404 betraf ausschließlich das
bereits fehlende `favicon.ico`; API, Skripte und Kartenfunktion waren fehlerfrei.
Belege und Screenshots: `pruefbelege/speicherung-öffentlich/`.

## Umschaltbarer Dunkelmodus am 25.10.2026

Ein Schalter im Seitenkopf wählt die helle oder dunkle Darstellung. Ohne
gespeicherte Auswahl gilt die Systempräferenz; eine bewusste Auswahl bleibt
lokal im Browser gespeichert. Bei blockiertem Browserspeicher funktioniert der
Wechsel weiterhin für die geöffnete Seite. Das Farbschema wird vor dem Aufbau
der Oberfläche gesetzt und steuert auch die nativen Formularelemente.

Die dunkle Darstellung umfasst die gesamte Oberfläche einschließlich Filter,
Fahrzeugliste, Informationen, Statusanzeige, Fahrzeug-Popups, Kartensteuerung
und Footer. Ein Farbfilter betrifft ausschließlich die Leaflet-Kartenkacheln.
Die OpenStreetMap-Quelle und Quellenangaben bleiben erhalten; Fahrzeugmarker,
Linienfarben und Auslastungssegmente werden nicht mitgefiltert. Der Wechsel
verändert weder Kartenausschnitt und Zoomstufe noch Filter oder Fahrzeugauswahl.

Separate Sicherung und Rücknahme-Anleitung:
`/home/do1ffe/rb-map-sicherungen/2026-10-25_15-35-55-darkmode/ANLEITUNG.txt`.
Für eine Rückkehr zu früheren Ständen zuerst den Dunkelmodus zurücknehmen,
danach bei Bedarf den dauerhaften Speicher, die Fahrzeugnachführung,
den Verkehrsmittelfilter und die Modernisierung. Die SQLite-Datei mit den
Fahrzeugpositionen bleibt bei der Darkmode-Rücknahme unberührt.

Die 41 JavaScript-Tests für Karte und Farbschema sowie die zwei gezielten
Flask-Startseitentests bestanden. Geprüft wurden unter anderem die frühe
Initialisierung vor den Styles, Systempräferenz und deren Änderung, ausdrückliche
Auswahl, Wiederherstellung nach Neuladen, blockierter oder voller Browserspeicher
und die Synchronisierung zwischen Tabs. Eine unabhängige CSS-Prüfung fand keine
relevanten Fehler. Browserprüfungen und Bereitstellung werden nach Abschluss
weiter unten dokumentiert.


Die lokale Chromium-Prüfung bestand mit 111 Prüfungen auf Desktop (1.440 Pixel),
Handy (390 Pixel), schmalem Handy (320 Pixel) und im Querformat (800 × 390 Pixel).
Geprüft wurden beide Farbschemata, Tastaturbedienung, gespeicherte Auswahl,
Systemwechsel, gesperrter Browserspeicher, Popup, Zeitraum, Informationen,
Fahrzeugliste, Zoomsteuerung, Quellenangaben und unveränderte Fahrzeug- sowie
Auslastungsfarben. Es gab keine JavaScript-Laufzeitfehler oder horizontalen
Seitenüberläufe. Der Schalter bleibt auch auf dem Handy vollständig bedienbar.
Der kompakte Querformat-Header behält seine bisherige Höhe von 44 Pixeln.
Screenshots wurden nach Abschluss des Kachelladens auf Lesbarkeit geprüft.
Die Vorschau nutzte ausschließlich lesenden Zugriff auf echte Fahrzeugdaten;
MQTT-Empfang und Datenimport waren in der lokalen Vorschau deaktiviert.
Belege: `pruefbelege/darkmode-browser-ergebnis.json` und
`pruefbelege/darkmode-*.png`.


Die ergänzende Querformatprüfung bestätigte 44 Pixel Headerhöhe, einen vollständig
sichtbaren Popup-Schließenknopf und 273 Pixel Kartenhöhe. Die gemessenen
Textkontraste für Überschrift, Filter, Status, Liste, Footer und Zoomknopf lagen
im Dunkelmodus zwischen 7,3:1 und 14,67:1. Die Synchronisierung zwischen zwei
Browser-Tabs und die Rückkehr zur Systempräferenz nach Löschen der gespeicherten
Wahl wurden zusätzlich im Browser bestätigt.

Die vollständige Rücknahme aller sieben Dateien wurde in einer isolierten
Projektkopie geprüft. Die vorherigen 54 Python- und 33 JavaScript-Tests bestanden;
die SQLite-Datei blieb unverändert. Anschließend war auch die vorangegangene
Rücknahmeprüfung für den Sechs-Stunden-Speicher wieder erfolgreich.

Am 25.10.2026 wurde der Darkmode auf rb.do1ffe.de bereitgestellt. Beide neuen
Asset-Versionen lieferten HTTP 200 und identische Prüfsummen zur geprüften
Vorbereitung. Nach dem Dienstneustart war das MQTT-Abonnement bestätigt; der
Sechs-Stunden-Speicher enthielt 188 Fahrzeuge und meldete keinen Fehler.
Die öffentliche Endprüfung bestand auf Desktop und Handy mit echten API-Daten:
Hell → Dunkel → Neuladen behielt Dunkel bei, anschließend funktionierte Hell
wieder. Die Karte wurde dunkel, Fahrzeugfarben blieben unverändert und Popups
blieben offen und gut lesbar. Es gab keine JavaScript-Laufzeitfehler oder
Seitenüberläufe. Die lokale Vorschau wurde anschließend beendet.

Weitere Belege: `pruefbelege/darkmode-nachprüfung-ergebnis.json`,
`pruefbelege/darkmode-rücknahme-ergebnis.json`,
`pruefbelege/darkmode-bereitstellung.json` und
`pruefbelege/darkmode-öffentlich/ergebnis.json`.

## Erweiterung auf Mülheim an der Ruhr am 25.10.2026

Die Karte umfasst jetzt die Stadtgebiete von Essen und Mülheim an der Ruhr.
Die Fahrzeugdatenquelle bleibt unverändert: Die öffentlich abgerufenen
App-Konfigurationen für `tenant=rbe&bundleIdentifier=de.ivanto.evag` und
`tenant=rbm&bundleIdentifier=de.ivanto.muelheim` lieferten beide HTTP 200 sowie
`tcp://mqtt.ivanto.de:2883` und `ivanto/prod/evag/vehiclelivedata/+`.
Ein zweites MQTT-Abonnement ist für die Gebietserweiterung nicht erforderlich.

Bei einer echten 90-sekündigen MQTT-Beobachtung wurden innerhalb der präzisen
Mülheimer Stadtgrenze 145 neue Positionsmeldungen von 27 Fahrzeugen festgestellt.
Vertreten waren die Linien 102, 104, 125, 129, 130, 131, 134, 135, 139, 151 und
U18. Dies bestätigt Mülheimer Fahrzeugdaten im gemeinsamen Feed. Die Stichprobe
belegt keine vollständige Erfassung des Fuhrparks; die Karte zeigt die vom
Anbieter gelieferten Positionen innerhalb des Gebiets und des Anzeigezeitraums.

Die neue Datei `data/ruhrbahn_gebiet.geojson` verbindet das unveränderte
Essen-Feature aus OpenStreetMap-Relation 62713 mit der Mülheimer Verwaltungsgrenze
aus Relation 62385. Die Mülheimer Geometrie stammt aus genau einer identifizierten
Nominatim-Anfrage, wurde lokal gespeichert und enthält 1380 Stützpunkte. Der
laufende Dienst benötigt keinen Nominatim-Zugriff. Quellen und ODbL-Lizenz stehen
in `data/GEBIET-QUELLEN.txt`; die sichtbare OpenStreetMap-Attribution bleibt bestehen.

Die Polygonprüfung bestätigte Mülheim Hbf, Stadtmitte, Saarn Dorf und Speldorf
innerhalb Mülheims, Duisburg Hbf und Oberhausen Hbf außerhalb beider Stadtgebiete
sowie Essen Hbf weiterhin innerhalb des Gesamtgebiets. Alle Ringe sind geschlossen;
der unabhängige Segmenttest fand keine echten Selbstkreuzungen. Die angenäherte
Mülheimer Fläche von 90,91 km² ist plausibel. Die gemeinsame Boundingbox beträgt
Süd 51.3475714, West 6.8066678, Nord 51.5342269, Ost 7.1376473; maßgeblich bleiben
die präzisen Polygone beider Städte.

Standard ist `data/ruhrbahn_gebiet.geojson`. `RUHRBAHN_GRENZE_GEOJSON` erlaubt eine
abweichende Datei. Eine ausdrücklich gesetzte alte Einstellung
`ESSEN_GRENZE_GEOJSON` bleibt mit ihrer bisherigen Essen-Semantik unterstützt.
Konfiguration der App hat Vorrang vor Umgebungsvariablen; innerhalb derselben
Quelle hat die neue Einstellung Vorrang. Fehlen lesbare Polygone, verwendet die
neue Einstellung als Ersatz zwei einzelne Boundingboxen, die alte Einstellung
weiterhin nur die Essen-Boundingbox. Die Statusantwort nennt das Anzeigegebiet
und die verwendete Filterart.

Der vorhandene GTFS-Cache wurde ausschließlich lesend geprüft. Er enthält bereits
785 Mülheimer Haltestellen-Rohdatensätze einschließlich Steigen und Elternstationen.
Nach der bestehenden Zusammenfassung bleiben 254 Kartenhaltestellen in Mülheim;
für beide Städte ergeben sich 2836 Rohdatensätze und 873 Kartenhaltestellen.
Der frühere Essen-Zuschnitt betraf die importierten Fahrten, nicht die vollständige
Haltestellentabelle. Die Anwendung erkennt diesen nutzbaren Bestand jetzt anhand
der lesbaren Haltestellentabelle. Für die Erweiterung wurde kein GTFS-Download
ausgeführt und die Datenbank nicht neu erstellt.

Die 64 Python-Tests und 42 JavaScript-Tests bestanden. Die zusätzlichen Prüfungen
decken das gemeinsame Stadtgebiet, die Gebietskonfiguration samt Essen-Kompatibilität,
die Wiederverwendung bestehender Haltestellen und den erweiterten Kartenbereich ab.
Die vorhandenen Prüfungen für Fahrzeugfilter, Nachführung, Speicherung und
Farbschema blieben erfolgreich.

Belege: `pruefbelege/mülheim-brokerkonfigurationen.json`,
`pruefbelege/mülheim-live-stadtgebiet.json`,
`pruefbelege/muelheim-nominatim-original.json`,
`pruefbelege/muelheim-grenze-prüfung.json`,
`pruefbelege/muelheim-grenze-quellen.txt` und
`pruefbelege/muelheim-haltestellen.json`.

Die separate Sicherung liegt unter
`/home/do1ffe/rb-map-sicherungen/2026-10-25_20-41-33-mülheim/`.
Für eine Rückkehr zu früheren Ständen zuerst die Mülheim-Erweiterung zurücknehmen,
danach bei Bedarf Dunkelmodus, dauerhaften Speicher, Fahrzeugnachführung,
Verkehrsmittelfilter und Modernisierung. Die Rücknahmehilfe sichert die normale
Positionsdatenbank vor dem Neustart der alten Anwendung konsistent mit SQLite.
Das ist nötig, weil der wiederhergestellte Essen-Filter gespeicherte Mülheimer
Positionen beim Laden entfernt. Details und der abweichende Fall einer eigenen
`ZAEPP_CACHE_DB` stehen in der zugehörigen `ANLEITUNG.txt`.


Die lokale Browserprüfung bestand mit neun von neun Prüfungen und echten
Live-Daten: 98 aktuelle Fahrzeuge in Essen und 23 in Mülheim, passende Bus- und
Straßenbahnfilter, vollständige Mülheimer Popups und Nachführung des fahrenden
Busses 1000 / 125 bei unverändertem Zoom 15. Die Haltestellen-API lieferte
873 zusammengefasste Einträge einschließlich Mülheim Hauptbahnhof und Speldorf.
Desktop mit 1.440 Pixeln sowie Handyansichten mit 320 und 390 Pixeln wurden im
Hell- und Dunkelmodus ohne Seitenüberläufe oder JavaScript-Fehler geprüft.
Die isolierte Vorschau nutzte eine temporäre Positionsdatenbank und einen
eigenen lesenden MQTT-Empfänger; beide wurden anschließend sauber beendet.
Beleg: `pruefbelege/mülheim-browser/browser-bericht.json`.

Die vor der Rücknahme ergänzte SQLite-Sicherung wurde unabhängig geprüft:
Die konsistente Kopie behielt Fahrzeugkennung und Empfangszeit, bestand
`PRAGMA quick_check` und veränderte die Quelldatei nicht.
Beleg: `pruefbelege/mülheim-snapshot-prüfung.json`.


Die vollständige Rücknahme aller zwölf Dateien wurde in einer isolierten Kopie
geprüft. Die vorherigen 55 Python- und 41 JavaScript-Tests bestanden anschließend.
Die Prüfsummen der vorherigen Darkmode-Sicherung passten wieder; die lokale
Positionsdatei blieb durch die Dateirücknahme unverändert. Vor einer tatsächlichen
Rücknahme auf den engeren Essen-Filter wird automatisch eine konsistente Kopie
der Standard-Positionsdatenbank erstellt, weil der alte Dienst Mülheimer
Positionen beim nächsten Laden wieder aus seinem Bestand entfernt.
Beleg: `pruefbelege/mülheim-rücknahme-ergebnis.json`.

Am 25.10.2026 wurde die Gebietserweiterung mit zwölf Dateien bereitgestellt.
Vor dem Dateiaustausch wurde der echte Positionsbestand konsistent gesichert.
Nach dem Neustart waren alle 175 noch gültigen vorherigen Positionen weiterhin
vorhanden oder durch neuere echte Meldungen ersetzt. Beim Abruf waren 94 aktuelle
Fahrzeuge innerhalb Essens und 21 innerhalb Mülheims vorhanden, insgesamt
186 Positionen im Sechs-Stunden-Speicher. MQTT-Verbindung und Abonnement waren
bestätigt; Speicher- und Verbindungsfehler waren leer.

Die öffentliche Haltestellen-API lieferte 873 zusammengefasste Haltestellen,
darunter genau 254 innerhalb der Mülheimer Stadtgrenze. Ein Fahrplanimport oder
Download wurde dabei nicht gestartet. Die öffentliche Browserprüfung bestand
auf Desktop und Handy einschließlich 320 Pixeln Breite: Mülheimer Bus 125 mit
Ziel OB-Wehrstr. im passenden Filter und Popup, Haltestellen Hauptbahnhof und
Speldorf, neue Gebietsangabe, dunkle Karte und helle Ansicht. Es gab keine
JavaScript-Fehler oder Seitenüberläufe. Die Zahlen sind Prüfzeitpunkt-Stichproben;
angezeigt werden weiterhin ausschließlich die tatsächlich gelieferten Positionen.
Belege: `pruefbelege/mülheim-live-bereitstellung.json` und
`pruefbelege/mülheim-öffentlich/bericht.json`.


## Sortierbare Fahrzeugliste am 26.10.2026

Die neue Auswahl bietet Linie, Ziel, Verkehrsmittel, Auslastung und letzten
Empfang, jeweils in beiden Richtungen. Als Standard gilt Linie
aufsteigend. Das Merkmal und die Richtung werden gemeinsam lokal gespeichert;
bei gesperrtem Speicher bleibt die aktuelle Seitenauswahl verwendbar. Die
Sortierung ordnet die bereits gefilterten Fahrzeuge vor der Begrenzung auf
80 Listeneinträge. Unbekannte Werte stehen zuletzt; für Auslastung gilt die
höchste bekannte Stufe. Kartenposition, Fahrzeugauswahl und Popup bleiben beim Ändern der Sortierung
erhalten.

Der vorherige Stand der sechs betroffenen Dateien wurde unter
`/home/do1ffe/rb-map-sicherungen/2026-10-26_00-09-08-fahrzeugsortierung/vorher/`
gesichert. Die zugehörige Rücknahmehilfe prüft Originale und Ziel anhand des
Bereitstellungsmanifests, sichert vor einem Austausch den aktuellen Stand und
verwaltet den Dienst nur am Originalprojekt. Sie verändert keine Fahrzeug-
oder Haltestellendatenbanken. Diese Sicherung ist in der README als erste
Rücknahmestufe vor der Mülheim-Erweiterung eingeordnet.

Die 64 bestehenden Python-Tests bestanden im Vorbereitungsverzeichnis mit
abgeschaltetem MQTT-Start, leerem `ZAEPP_CACHE_DB` und deaktiviertem GTFS-Import.
Der Backend-Code ist für diese Erweiterung unverändert.

Die 52 JavaScript-Tests bestanden: 44 Kartenprüfungen einschließlich zehn neuer
Sortierprüfungen und acht Prüfungen des Farbschemas. Die Ergänzungen prüfen
natürliche Linienreihenfolge, Richtungswechsel, weitere Merkmale, unbekannte
Werte, Speicherverhalten und das Zusammenspiel mit der bestehenden Anzeige.

Die lokale Chromium-Prüfung bestand mit 170 Prüfungen auf Desktop (1440 Pixel),
Handy (390 Pixel), schmalem Handy (320 Pixel) und im Querformat (800 × 390 Pixel).
Alle fünf Merkmale wurden in beiden Richtungen geprüft. Dazu kamen gespeicherte
Auswahl, gesperrter Browserspeicher, Karte und Popup beim Umsortieren sowie
Bedienung und Lesbarkeit im hellen und dunklen Farbschema. Die acht Screenshots
zeigen beide Farbschemata in den vier Ansichtsgrößen. Es gab keine JavaScript-
Laufzeitfehler oder horizontalen Seitenüberläufe. Die fachliche Browserprüfung
verwendete synthetische Fahrzeuge ausschließlich im lokalen Browserkontext;
diese Prüfdaten wurden nicht in den Fahrzeugbestand geschrieben.
Beleg: `pruefbelege/sortierung-browser-ergebnis.json`.

Die vollständige Rücknahme aller sechs Dateien wurde in einer isolierten
Projektkopie geprüft. Die vorherigen 64 Python- und 42 JavaScript-Tests bestanden
anschließend. Alle Originalhashes stimmten überein, ein wiederholter Aufruf war
unschädlich, und die isolierte Positionsdatenbank blieb bytegenau unverändert.
Eine nachträglich geänderte Datei verhinderte erwartungsgemäß den gesamten
Austausch. Nach der Rücknahme passten auch die Prüfsummen der vorherigen
Mülheim-Sicherung wieder. Die Produktionsdateien und der Dienst wurden bei
dieser Prüfung nicht verändert.
Beleg:
`/home/do1ffe/rb-map-sicherungen/2026-10-26_00-09-08-fahrzeugsortierung/prüfung-2026-10-26_00-14-00-56kn6945/ergebnis.json`.

Am 26.10.2026 wurden alle sechs Dateien nach Prüfsummenvergleich bereitgestellt.
Der Dienst ist aktiv; die öffentlichen JavaScript- und CSS-Dateien stimmen
bytegenau mit dem geprüften Stand überein. Die Verbindung und das Abonnement
waren bestätigt, ohne Speicherfehler. Alle 188 zum Vergleichszeitpunkt noch
gültigen vorherigen Positionen waren nach dem Neustart erhalten oder durch
neuere Meldungen ersetzt. Das Anzeigegebiet bleibt Essen und Mülheim an der Ruhr.
Beleg: `pruefbelege/sortierung-live-bereitstellung.json`.

Die öffentliche Browserprüfung bestand mit 19 Prüfungen und vier Screenshots
auf Desktop und einem schmalen Handy mit 320 Pixeln. Beide Ansichten luden bei
dieser Stichprobe 35 echte ZÄPP-Fahrzeuge. Geprüft wurden die ausgelieferten
Assets, die Reihenfolge anhand tatsächlicher Empfangszeiten, Richtungswechsel,
vollständige Beschriftungen, Hell-/Dunkelmodus, Popup und unveränderter
Kartenausschnitt beim Sortieren sowie die gespeicherte Auswahl nach Neuladen.
Es gab keine JavaScript-Fehler oder Seitenüberläufe. Diese Prüfung verwendete
keine API-Umleitungen oder synthetischen Fahrzeuge. Die isolierte lokale
Vorschau wurde anschließend beendet.
Beleg: `pruefbelege/sortierung-live-browser-ergebnis.json`.


## Direkte Übertragung neuer Fahrzeugmeldungen am 30.10.2026

Die Vorbereitung ersetzt die regelmäßigen Fünf-Sekunden-Browserabrufe durch
eine dauerhafte Verbindung zur eigenen API (Server-Sent Events, SSE). Neue
Fahrzeugmeldungen werden darüber unmittelbar übertragen. Bei unterbrochener
oder nicht unterstützter Verbindung dienen sekündliche Abrufe als Ersatz.
Bei unsichtbarer Seite pausiert die Live-Übertragung; bei Rückkehr wird der
aktuelle Bestand sofort geladen. Der Schutz gegen überlappende Fahrzeugabrufe
bleibt erhalten. Die Quelle, Empfangszeiten und gespeicherten Fahrzeugpositionen
werden dafür nicht geändert.
„Vor 0 Sekunden“ oder „vor 1 Sekunde“ ist nach einer tatsächlich neu empfangenen
Meldung möglich, beschreibt jedoch nicht den unbekannten GPS-Messzeitpunkt.
Der Ereignisstrom hält auch die Linienauswahl passend zum Bestand aktuell. Im
Ersatzbetrieb läuft die Linienabfrage getrennt vom Fahrzeugabruf. Auch eine
gültige leere Linienliste gilt für 60 Sekunden als aktuell; bei einem Fehler
erfolgt ein erneuter Versuch nach fünf Sekunden. Antworten auf frühere
Anzeigezeiträume werden verworfen, damit sie die aktuelle Linienauswahl nicht
überschreiben.

Die vorhandenen betroffenen Dateien wurden vor den Änderungen unter
`/home/do1ffe/rb-map-sicherungen/2026-10-30_19-35-06-sekundentakt/vorher/`
gesichert. Die vorbereitete Rücknahmehilfe beschränkt sich auf acht Dateipfade:
`app.py`, `zaepp_daten.py`, `static/map.js`, `templates/index.html`,
`tests/test_karte.js`, die neue Datei `tests/test_zaepp_stream.py`, `README.md`
und diesen Prüfbericht. Sie prüft Prüfsummen und sichert den aktuellen Dateistand
vor dem Austausch; die neue Testdatei wird bei der Rücknahme wieder entfernt.
Fahrzeug- und Haltestellendatenbanken werden von ihr nicht verändert. Der neue
Rücknahmeschritt liegt vor der bisherigen Sicherung der Fahrzeugsortierung.

Der vorangehende Zwischenstand mit ausschließlich sekündlichen Browserabrufen
wurde durch die direkte Übertragung abgelöst. Seine separaten Browserbelege
mit Präfix `sekundentakt-` belegen ausschließlich diesen Zwischenstand.

Im Vorbereitungsverzeichnis bestanden 76 Python-Tests, darunter zwölf neue
Streamprüfungen. Sie prüfen die lückenlose Übergabe vom Anfangsbestand zu
Einzelereignissen, Offline- und Stadtaustrittsmeldungen, unveränderte
Empfangszeiten, Retained- und ungültige Nachrichten, Verbindungswechsel,
mehrere Browser am gemeinsamen MQTT-Empfänger, begrenzte Warteschlangen,
Abmeldung sowie die SSE-Antwort einschließlich Zeitraumprüfung und Headern.
Die Prüfungen verwenden isolierte Daten und keinen MQTT-Netzwerkzugriff.

Die 70 JavaScript-Tests bestanden: die 52 bisherigen Prüfungen, sechs Prüfungen
für den sekündlichen Ersatzbetrieb und zwölf neue Pushprüfungen. Geprüft wurden
sofortige Einzelereignisse ohne laufende Fahrzeugabfragen, Popup und Nachführung,
neue Linien und entfernte Fahrzeuge, Hintergrundpause, Zeitraumwechsel,
verspätete HTTP-Antworten, Wiederverbindung und fehlerhafte Ereignisse.
Gepufferte Ereignisse dürfen die Uhr oder das angezeigte Empfangsalter nicht
künstlich zurücksetzen. Ein langsamer Linienabruf blockiert die Fahrzeuganzeige
nicht. Weitere Prüfungen sichern ab, dass verspätete Linienantworten keine
neueren Pushlinien überschreiben, Änderungen an der Geräteuhr das Empfangsalter
nicht verfälschen, ein verspäteter erster Pushbestand seine Verbindungsaufbauzeit
mitzählt und eine nach Ruhepause angehaltene monotone Uhr einen neuen
HTTP-Zeitabgleich auslöst. Beleg: `pruefbelege/livepush-tests.txt`.

Die lokale Chromium-Prüfung bestand mit 34 Prüfungen auf Desktop und Handy.
Sie verwendete eine echte EventSource-Verbindung zum isolierten Flask-Prüfserver;
synthetische Nachrichten wurden ausschließlich dort eingespeist, ohne MQTT oder
Positionsdatenbank. Neue Meldungen erschienen in dieser lokalen Messung nach
42 Millisekunden auf dem Desktop und 26 Millisekunden auf dem Handy. Die
Wiederaufnahme nach Rückkehr zum Tab dauerte in der Stichprobe 26 Millisekunden.
Diese Werte messen die lokale Prüfumgebung und sind keine Zusage für Internet-
oder Fahrzeugnetz-Latenzen.

Beide Ansichten zeigten „vor 0 Sekunden“ und danach „vor 1 Sekunde“ bei
unverändertem Empfangszeitpunkt. Popup, Nachführung, Zoom, Sortierung und Filter
blieben erhalten. Geprüft wurden auch Hintergrundpause, Zeitraumwechsel,
Offline-Archivierung, verworfene HTTP-Altantworten, sekündliche Ersatzabrufe bei
blockiertem SSE und der Überlappungsschutz bei 2,3 Sekunden langsamen Antworten.
Es gab keine JavaScript-Laufzeitfehler oder horizontalen Seitenüberläufe.
Beleg: `pruefbelege/push-browser-ergebnis.json`; fünf zugehörige Screenshots
zeigen die Desktop- und Handyansicht sowie den Dunkelmodus.

Ein zusätzlicher echter HTTP-Stream zum isolierten Server lieferte den
Anfangsbestand und genau 15,000 Sekunden später das Statussignal bei Ruhe.
`text/event-stream`, `Cache-Control: no-store, no-transform` und
`X-Accel-Buffering: no` waren in der Antwort vorhanden.
Beleg: `pruefbelege/push-herzschlag-ergebnis.json`.

Die vollständige Rücknahme wurde in einer temporären Projektkopie geprüft.
Alle acht Dateipfade entsprachen anschließend dem Ausgangsstand; die neue
Streamtestdatei wurde entfernt. Die bisherigen 64 Python- und 52 JavaScript-
Tests bestanden danach. Ein wiederholter Aufruf war unschädlich, die isolierte
Positionsdatenbank blieb bytegenau unverändert, und eine zwischenzeitlich
geänderte Datei verhinderte den gesamten Austausch. Die vorherige Sicherung
der Fahrzeugsortierung bestand ihre Prüfsummenkontrolle im zurückgenommenen
Stand. Produktionsdateien und Dienst wurden dabei nicht verändert.
Beleg:
`/home/do1ffe/rb-map-sicherungen/2026-10-30_19-35-06-sekundentakt/prüfung-2026-10-30_19-47-50-14zgfcy7/ergebnis.json`.

Am 30.10.2026 wurden alle acht Dateien nach Prüfsummenvergleich bereitgestellt.
Der Dienst ist aktiv und das öffentlich ausgelieferte JavaScript stimmt mit
dem geprüften Stand überein. MQTT-Verbindung und Abonnement waren bestätigt,
ohne Speicherfehler. Alle 282 zum Vergleichszeitpunkt noch gültigen vorherigen
Positionen blieben nach dem Neustart erhalten oder wurden durch neuere echte
Meldungen ersetzt. Das gemeinsame Anzeigegebiet bleibt Essen und Mülheim.
Beleg: `pruefbelege/push-live-bereitstellung.json`.

Der öffentliche, ungepufferte HTTP-Leser empfing in 40,05 Sekunden einen
Anfangsbestand und 386 einzelne Fahrzeugereignisse. Der Anfangsbestand kam
nach 514 Millisekunden an; der Abstand vom Serverzeitstempel zum Leser betrug
im Median 3,7 Millisekunden, maximal 1.247,4 Millisekunden. Die vorhandene
OpenResty/Nginx-Proxy-Konfiguration benötigte keine Änderung. Der Proxy
verarbeitet den Backend-Hinweis `X-Accel-Buffering: no` selbst und reicht ihn
nicht als öffentlichen Antwortheader weiter. Der Ereignisfluss bestätigte,
dass Nachrichten fortlaufend ohne festen Browser-Abfragetakt ankamen.
Beleg: `pruefbelege/push-öffentlich-stream-ergebnis.json`.

Ein separater öffentlicher Browserlauf beobachtete in 40 Sekunden einen
anfänglichen HTTP-Fahrzeugabruf und danach genau eine dauerhafte SSE-Verbindung
mit einem Bestand und 390 Fahrzeugereignissen. Die mit dem Browserprotokoll
ermittelte Zustellzeit lag im Median bei 70 Millisekunden und maximal bei
1,508 Sekunden. Die Werte sind Stichproben dieses Testzugangs, keine zugesicherte
Latenz für andere Netze. Beim echten Fahrzeug 309, Linie 177 nach Kupferdreh,
waren im Popup sowohl „vor 0 Sekunden“ als auch „vor 1 Sekunde“ sichtbar.
Die Fahrzeugauswahl blieb erhalten; JavaScript-Fehler traten nicht auf.
Belege: `pruefbelege/push-live-browser-ergebnis.json` sowie
`pruefbelege/push-live-0-sekunden.png` und `pruefbelege/push-live-1-sekunde.png`.
Die isolierte Testvorschau wurde beendet. Die tatsächliche GPS-Messzeit bleibt
weiterhin unbekannt; der Pushbetrieb verkürzt die Weiterleitung nach dem
Serverempfang und verändert keine gelieferten Empfangszeiten oder Positionen.


## Weiche Fahrzeugbewegung am 30.10.2026

Die Darstellung neuer Fahrzeugpositionen wird um einen 800 Millisekunden langen
Übergang zwischen der bisherigen Anzeige und der neu empfangenen Koordinate
ergänzt. Popup und Nachführung bewegen sich mit dem ausgewählten Fahrzeug.
Weitere Meldungen beginnen an der gerade gezeichneten Position und ersetzen
den laufenden Übergang. Empfangszeiten und fachliche Fahrzeugdaten werden
sofort übernommen; die Animation verändert weder die API-Daten noch die
Positionsdatenbank. Zwischenpositionen sind ausschließlich eine Darstellung
zwischen empfangenen Koordinaten, keine Messungen oder Vorhersagen.
Die Bewegung verwendet sanftes Anfahren und Abbremsen und ist auf frische
Positionen mit einem vorherigen Empfangsalter unter 60 Sekunden sowie eine
Strecke bis zu zwei Kilometern begrenzt. Ältere Positionen und größere Sprünge
werden direkt übernommen. Bei ausgeblendeter Seite oder reduzierter Bewegung
wird die Animation beendet und die empfangene Zielposition angezeigt. Entfernte
oder herausgefilterte Fahrzeuge verlieren ihre Animation; identische Ziele
starten keinen neuen Übergang. Ein gemeinsamer Animationszyklus führt die
Marker. Die ausgewählte Fahrzeugposition und ihr geöffnetes Popup werden bei
gleicher Zoomstufe nachgeführt; auf dem Handy bleibt der 64-Pixel-Versatz.
Die Vorlage lädt das JavaScript mit der Version `20261030-bewegung1`.

Die fünf betroffenen vorhandenen Dateien wurden vor der Änderung unter
`/home/do1ffe/rb-map-sicherungen/2026-10-30_19-52-50-weiche-fahrzeugbewegung/vorher/`
gesichert: `static/map.js`, `templates/index.html`, `tests/test_karte.js`,
`README.md` und dieser Prüfbericht. Die Rücknahmehilfe ist auf genau diese
Dateien begrenzt. Sie prüft den aktuellen Dateistand und die Originale vor
einem Austausch, sichert den aktuellen Stand zusätzlich und verändert keine
Fahrzeug- oder Haltestellendatenbank. Diese Rücknahmestufe liegt vor der
Sicherung zur direkten Übertragung neuer Fahrzeugmeldungen.

Im Vorbereitungsverzeichnis bestanden die 76 Python-Tests sowie 84 JavaScript-
Tests: 76 Kartenprüfungen und acht Prüfungen des Farbschemas. Die 14 neuen
Kartenprüfungen kontrollieren Zwischenpositionen und das exakte Ende nach
800 Millisekunden, mehrere Fahrzeuge in einem Animationszyklus, neue Ziele
während einer Bewegung, unveränderte Ziele, Popup und Nachführung bei gleicher
Zoomstufe, Schließen des Popups, Filtern, Ablauf von Datensätzen, Hintergrund-
wechsel, reduzierte Bewegung sowie direkte Übernahme älterer oder weit
entfernter Positionen. Die Haltestellen werden während der Nachführung nicht
bei jedem Animationsbild neu aufgebaut, sondern abschließend aktualisiert.
Ein zusätzlicher Fall prüft ein SSE-Fahrzeugereignis im
Browsermodell während einer Bewegung und das Beenden beim Verlassen der Seite.
Ein weiterer Fall sichert ab, dass eine beim Tabwechsel unterbrochene
Nachführung beim Zurückkehren einmal zur tatsächlichen Fahrzeugposition
aufschließt, auch wenn sich die Zielkoordinate inzwischen nicht geändert hat.
Beleg für die JavaScript-Prüfungen: `pruefbelege/bewegung-javascript.log`.

Der lokale Chromium-Lauf bestand mit 44 Prüfungen auf Desktop und Handy.
Er verwendete eine echte EventSource-Verbindung zum isolierten, flüchtigen
Flaskdienst und synthetische Fahrzeuge und Haltestellen; MQTT und eine
Positionsdatenbank wurden dort nicht verwendet. Die Produktionsdaten wurden
dabei nicht verändert. Zwischenpositionen waren nach 200 und 400 Millisekunden
sichtbar; beide Ansichten erreichten die gelieferte Zielposition. Popupdaten
wurden sofort aktualisiert. Beim ausgewählten Fahrzeug blieb die Abweichung
von der nachgeführten Kartenposition höchstens ein Pixel; mobil blieb der
vorgesehene Versatz von 64 Pixeln erhalten. Haltestellen wurden pro Bewegung
nur zweimal aktualisiert. Neue Meldungen, identische Ziele, parallele Marker,
Filter, Tabwechsel, Veralterung und reduzierte Bewegung wurden geprüft. Auch
das Schließen und Wiederöffnen des Popups während der Bewegung funktionierte.
Nach Rückkehr zum Tab schloss die zuvor unterbrochene Nachführung mit geöffnetem
Popup auch bei identischem Bestand auf Desktop und Handy korrekt auf; der
Versatz betrug dabei höchstens ein Pixel beziehungsweise mobil 64 Pixel.
Die Zoomstufe blieb erhalten.
Der Lauf meldete keine JavaScript-Fehler. Die Screenshots von Desktop und
Handy wurden zusätzlich visuell geprüft.
Beleg: `pruefbelege/bewegung-browser-ergebnis.json`.

Die vollständige Rücknahme wurde in einer temporären Projektkopie geprüft.
Alle fünf Dateien entsprachen anschließend ihrem gesicherten Original. Die
76 Python- und 70 JavaScript-Tests des vorherigen Stands bestanden danach.
Ein wiederholter Aufruf war unschädlich, die isolierte Positionsdatenbank
blieb bytegenau unverändert, und eine nachträglich geänderte Datei verhinderte
den gesamten Austausch. Auch die Prüfsummen der vorherigen Push-Sicherung
passten im wiederhergestellten Stand. Produktionsdateien und Dienst wurden
dabei nicht verändert.
Beleg:
`/home/do1ffe/rb-map-sicherungen/2026-10-30_19-52-50-weiche-fahrzeugbewegung/prüfung-2026-10-30_20-01-53-bclodt77/ergebnis.json`.


Die fünf geprüften Dateien wurden am 30.10.2026 gegen 20:02 Uhr (Europe/Berlin)
auf rb.do1ffe.de bereitgestellt. Der Dienst ist aktiv, der MQTT-Empfänger
bestätigt verbunden und abonniert; der Positionsspeicher meldet keinen Fehler.
Das öffentlich ausgelieferte JavaScript stimmt bytegenau mit der geprüften
Datei überein, die Seite lädt Version `20261030-bewegung1`. Von 282 zuvor
gespeicherten Fahrzeugen waren nach der Bereitstellung 281 noch innerhalb
der sechs Stunden gültig. Alle 281 blieben erhalten; ein Datensatz war
inzwischen regulär aus dem Zeitfenster gefallen.
Beleg: `pruefbelege/bewegung-bereitstellung-ergebnis.json`.

Der öffentliche Chromium-Test bestätigte die Bewegung mit einer echten
ZÄPP-Meldung für Fahrzeug 316 auf der Linie U11: 46 Zwischenpositionen innerhalb
von rund 801 Millisekunden, anschließend exakt die empfangene Zielkoordinate.
Es wurden keine Fahrzeugdaten eingespeist. Der Browser meldete keine
JavaScript-Fehler. Beleg: `pruefbelege/bewegung-live-browser-ergebnis.json`.
Die eigene isolierte Vorschau auf Port 38225 wurde anschließend beendet.


## Behutsame Echtzeitgestaltung am 30.10.2026

Die Oberfläche wird mit klarer gegliederten Flächen, Abständen und petrolfarbenen
Akzenten aktualisiert. Die Überschrift „ÖPNV in Echtzeit“, die Quellenangabe
„Echtzeitdaten aus ZÄPP“ und die Statusüberschrift „Echtzeitdaten“ machen die
Herkunft der laufenden Fahrzeugmeldungen sichtbar. Die Erläuterungen unterscheiden
frische Meldungen von letzten gespeicherten Positionen in längeren Anzeigezeiträumen.
Die Bezeichnung Echtzeit bezieht sich auf die laufend eingehenden Meldungen;
der tatsächliche GPS-Messzeitpunkt ist weiterhin nicht bekannt. Die gelieferte
Empfangszeit bleibt unverändert.

Die Änderung betrifft ausschließlich fünf vorhandene Dateien:
`static/gestaltung.css`, `templates/index.html`, `static/map.js`, `README.md`
und diesen Prüfbericht. Ihre Originale sind unter
`/home/do1ffe/rb-map-sicherungen/2026-10-30_20-35-52-echtzeitgestaltung/vorher/`
gesichert. Die Rücknahmehilfe prüft erlaubte Pfade und Prüfsummen vor dem
Austausch und überschreibt keine später veränderten Dateien. Sie verändert
keine Fahrzeug- oder Haltestellendatenbank. Diese neue Rücknahmestufe liegt
vor der Sicherung zur weichen Fahrzeugbewegung.

Im Vorbereitungsverzeichnis bestanden die unveränderten 84 JavaScript-Tests
(76 Kartenprüfungen und acht Prüfungen des Farbschemas) sowie alle 76 Python-
Tests. Die bisherigen Prüfungen decken unter anderem Filter und Sortierung,
Empfangsalter, direkte Übertragung, weiche Markerbewegung, Nachführung,
Speicherung und Farbschemawahl ab.
Belege: `pruefbelege/echtzeit-javascript.log` und
`pruefbelege/echtzeit-python.log`.

Die isolierte Chromium-Prüfung bestand mit 201 Prüfungen in zehn Ansichten:
heller und dunkler Modus bei 1440 × 1000, 390 × 844, 320 × 700, 901 × 700
und 844 × 390 Pixeln. Es gab keine JavaScript-Laufzeitfehler. Geprüft wurden
unter anderem die Echtzeitbeschriftungen, Filter, mobile Bedienung, unterbrochene
SSE-Verbindung und eine 90 Sekunden alte gespeicherte Position. Der Prüfserver
verwendete ausschließlich flüchtige synthetische Daten, ohne MQTT-Verbindung
oder Positionsdatenbank. Desktop, Handy, Popup bei 320 Pixeln Breite und
Querformat wurden zusätzlich visuell kontrolliert. Die Quellenplaketten
erhielten abschließend einen Textkontrast von 6,29:1 im hellen und 6,69:1 im
dunklen Modus.
Beleg: `pruefbelege/echtzeit-browser-ergebnis.json`.

Die vollständige Rücknahme bestand in einer temporären Projektkopie. Alle fünf
Dateien entsprachen danach ihrem gesicherten Original. Die 76 Python- und
84 JavaScript-Tests bestanden auch im wiederhergestellten Stand. Ein erneuter
Rücknahmeaufruf war unschädlich, die isolierte Positionsdatenbank blieb
bytegenau unverändert. Eine nachträgliche Dateiveränderung verhinderte den
gesamten Austausch. Die vorherige Sicherung der weichen Fahrzeugbewegung
bestand anschließend ihre Prüfsummenkontrolle. Produktionsdateien und Dienst
wurden bei diesen Prüfungen nicht verändert.
Beleg:
`/home/do1ffe/rb-map-sicherungen/2026-10-30_20-35-52-echtzeitgestaltung/prüfung-2026-10-30_20-39-31-k_wtpi2d/ergebnis.json`.


Nach der abschließenden Farbkorrektur wurden die zehn Ansichten gezielt erneut
kontrolliert. Die Quellenplaketten erreichen einen Kontrast von 6,29:1 in der
hellen und 6,69:1 in der dunklen Darstellung. Popupinhalt und Schließen bleiben
auch auf dem schmalen Handy und im Querformat innerhalb der Karte erreichbar.
Beleg: `pruefbelege/echtzeit-farben-ergebnis.json`.

Die fünf geprüften Dateien wurden am 30.10.2026 gegen 20:40 Uhr (Europe/Berlin)
auf rb.do1ffe.de bereitgestellt. Der Dienst ist aktiv, MQTT bestätigt verbunden
und abonniert. JavaScript und CSS werden öffentlich bytegenau wie im geprüften
Stand mit Version `20261030-echtzeit1` ausgeliefert. Alle 281 zuvor gespeicherten,
weiterhin gültigen Fahrzeugpositionen blieben erhalten; der Positionsspeicher
meldet keinen Fehler. Beleg: `pruefbelege/echtzeit-bereitstellung-ergebnis.json`.

Die öffentliche Browserprüfung bestand auf Desktop mit 1440 Pixeln Breite,
Handy mit 390 Pixeln im Darkmode und schmalem Handy mit 320 Pixeln in heller
Darstellung. Sichtbare Echtzeitkennzeichnung, echte ZÄPP-Fahrzeuge, laufender
SSE-Empfang, Fahrzeug-Popup und Seitengeometrie wurden bestätigt. Es gab keine
JavaScript-Fehler oder Seitenüberläufe. Beleg:
`pruefbelege/echtzeit-live-browser-ergebnis.json`. Die eigene isolierte Vorschau
auf Port 40725 wurde anschließend beendet.


## Dauerhafte eindeutige Fahrtziele unter /liste am 11.11.2026

Die zusätzliche Seite `/liste` führt die bekannten Fahrtziele alphabetisch und
ohne doppelte Einträge auf. Die Zielsammlung wird bei neuen ZÄPP-Meldungen
automatisch ergänzt und dauerhaft gespeichert. Ein späterer Zielwechsel
desselben Fahrzeugs oder das Ablaufen seiner Position aus dem Sechs-Stunden-
Cache entfernt bereits bekannte Ziele nicht. Ein Link im Informationsbereich
der Karte öffnet die Liste. Sie zeigt ihren Stand und erlaubt das erneute
Anzeigen der aktuellen Sammlung per „Aktualisieren“.

Die Liste beschreibt die bekannten, tatsächlich empfangenen Zieltexte und ist
kein vollständiges Fahrplanverzeichnis. Leerzeichen, Groß-/Kleinschreibung und
gleichwertige Unicode-Schreibweisen werden bei der Zusammenfassung
berücksichtigt. Leere beziehungsweise unbekannte Zielangaben entfallen.
Die Listenseite verwendet den bestehenden Dunkelmodus und enthält einen Link
zurück zur Karte sowie den Copyright-Footer. Ihre HTML-Antwort wird mit
`Cache-Control: no-store` ausgeliefert.

Die Änderung erhält eine eigene Rücknahmestufe unter
`/home/do1ffe/rb-map-sicherungen/2026-11-11_21-01-21-fahrtziele/`.
Die Rücknahme wird auf die abschließend festgelegten Programm- und
Dokumentationsdateien begrenzt. Die dauerhaft gespeicherte Zielsammlung bleibt
bei der Rücknahme erhalten; der vorherige Programmstand ignoriert sie.
Auch Fahrzeug- und Haltestellendatenbanken bleiben unberührt.


Die dauerhaften Ziele liegen in einer zusätzlichen Tabelle `fahrtziele` der
vorhandenen, über `ZAEPP_CACHE_DB` konfigurierten Positionsdatenbank. Die
Sechs-Stunden-Bereinigung entfernt ausschließlich Fahrzeugpositionen. Beim
Start wird die Sammlung aus schon vorhandenen gültigen Fahrzeugmeldungen
ergänzt. Neue Ziele werden zusammen mit Positionsmeldungen gespeichert;
noch nicht gesicherte Einträge können nach einer Speicherstörung nachgeholt
werden. Eine deaktivierte beziehungsweise gestörte Speicherung wird auf der
Listenseite angezeigt.

Der zusätzliche Endpunkt `/api/fahrtziele` liefert den Sammlungsstand. Die
sichtbare Seite fragt ihn alle 30 Sekunden ab; beim Wiederanzeigen nach einem
Tabwechsel erfolgt ein sofortiger Abruf. Ein fehlgeschlagener Abruf lässt die
bisherige Liste sichtbar. Über „Liste aktualisieren“ bleibt die Ansicht auch
ohne JavaScript nutzbar. Die Sammlung selbst wächst unabhängig davon, ob ein
Browser die Listenseite geöffnet hat.

Der vorbereitete Rücknahmeumfang umfasst elf Pfade. Sechs vorhandene Dateien
werden gesichert: `app.py`, `positionsspeicher.py`, `zaepp_daten.py`,
`templates/index.html`, `README.md` und dieser Prüfbericht. Fünf neue Dateien
werden bei Rücknahme entfernt: `fahrtziele.py`, `templates/liste.html`,
`static/liste.css`, `static/liste.js` und `tests/test_fahrtziele.py`.
Die zusätzliche Datenbanktabelle wird ausdrücklich nicht entfernt.


Der Empfänger startet mit der Anwendung im Hintergrund; ein erster Seitenbesuch
ist für das Sammeln nicht erforderlich. Eine neue Fahrzeugposition und ihr
normalisiertes Ziel werden gemeinsam in einer SQLite-Transaktion gespeichert.
Der Startbestand wird ausschließlich aus bereits geprüften gespeicherten
Positionen übernommen, während die dauerhafte Zieltabelle separat gelesen
wird. Ziele ohne aktuelle Fahrzeugposition bleiben dadurch verfügbar.

Im Vorbereitungsverzeichnis bestanden 91 Python-Tests sowie die unveränderten
84 JavaScript-Tests der bestehenden Karte und Farbschemawahl. Die neuen
Python-Prüfungen kontrollieren die Zielnormalisierung, Duplikate, alphabetische
Sortierung, HTML-Maskierung, API, Speicherung, Positionsablauf und das
Weiterbestehen gesammelter Ziele.
Belege: `pruefbelege/fahrtziele-python.log` und
`pruefbelege/fahrtziele-javascript.log`.

Die isolierte Browserprüfung bestand mit 164 Prüfungen in sechs Ansichten.
Sie bestätigte Duplikatfreiheit, Unicode-Zielnamen, Scrollen bis zum Footer,
Dunkelmodus, automatische Anzeigeaktualisierung nach 30 Sekunden und Erholung
nach einem fehlgeschlagenen Abruf. Ziele aus Meldungen vor dem ersten
Seitenbesuch waren vorhanden und blieben auch nach simuliertem Ablauf der
Fahrzeugpositionen nach sieben Stunden erhalten. Die Prüfung verwendete einen
isolierten Dienst und synthetische Meldungen; keine Produktionsdaten wurden
eingespeist. Beleg: `pruefbelege/fahrtziele-browser-ergebnis.json`.


Ein echter Neustart des isolierten Vorschauprozesses mit derselben temporären
SQLite-Datei bestätigte die dauerhafte Sammlung ohne erneute Einspeisung:
Alle 95 zuvor gesammelten Ziele waren weiterhin unverändert und in derselben
Reihenfolge in API und HTML vorhanden. Der Fahrzeugbestand war nach Ablauf
der sieben Stunden bereits leer. Der Speicher meldete keinen Fehler.
Beleg: `pruefbelege/fahrtziele-neustart-ergebnis.json`.

Die vollständige Rücknahme wurde in einer temporären Projektkopie erfolgreich
geprüft. Die sechs vorhandenen Dateien entsprachen danach ihren Originalen;
die fünf neuen Programm- und Testdateien waren entfernt. Ein wiederholter
Aufruf war unschädlich. Eine nachträgliche Änderung verhinderte den gesamten
Dateiaustausch. Die isolierte Datenbank blieb bytegenau unverändert. Der
vorherige Positionsspeicher wurde anschließend gegen diese Datenbank geöffnet
und geladen: Die zusätzliche Zieltabelle und ihr Prüfziel blieben erhalten.
Auch die Prüfsummenkontrolle der vorherigen Echtzeitgestaltungs-Sicherung
passte wieder. Die 76 Python- und 84 JavaScript-Tests des wiederhergestellten
Stands bestanden. Produktionsdateien und Dienst wurden dabei nicht verändert.
Beleg:
`/home/do1ffe/rb-map-sicherungen/2026-11-11_21-01-21-fahrtziele/prüfung-2026-11-11_21-14-00-fiu_fwlx/ergebnis.json`.


Die elf geprüften Dateien wurden am 11.11.2026 gegen 21:15 Uhr (Europe/Berlin)
auf rb.do1ffe.de bereitgestellt. `/liste` und `/liste/` liefern die vollständige
HTML-Liste, `/api/fahrtziele` den automatisch nachgeladenen Bestand; alle drei
Antworten sind mit `Cache-Control: no-store` versehen. Die neuen CSS- und
JavaScript-Dateien stimmen öffentlich bytegenau mit dem geprüften Stand überein.
Der Dienst ist aktiv, MQTT bestätigt verbunden und abonniert, der Speicher
meldet keinen Fehler. Die SQLite-Integritätsprüfung ist erfolgreich.
Beim öffentlichen Abgleich waren 104 unterschiedliche Zieltexte dauerhaft in
`fahrtziele` gespeichert. Alle 324 noch gültigen Fahrzeugpositionen aus dem
Vorher-Abgleich blieben mit unveränderter oder neuerer Empfangszeit erhalten.
Vor der Bereitstellung wurde zusätzlich eine konsistente SQLite-Sicherung
unter `fahrzeugdaten-vorher.sqlite3` in der Rücknahmesicherung erstellt.
Beleg: `pruefbelege/fahrtziele-bereitstellung-ergebnis.json`.

Die öffentliche Browserprüfung bestand auf Desktop mit 1440 Pixeln Breite,
Handy mit 390 Pixeln im Darkmode und schmalem Handy mit 320 Pixeln in heller
Darstellung. 104 eindeutige Zieltexte, `dauerhaft: true`, fehlende Speicherfehler,
Navigation Karte↔Liste und der echte automatische Abruf nach 30 Sekunden
wurden bestätigt. Es gab keine JavaScript-Fehler oder Seitenüberläufe.
Beleg: `pruefbelege/fahrtziele-live-browser-ergebnis.json`. Die eigenen
isolierten Vorschauen sind beendet; ihre temporäre SQLite-Datenbank wurde
nach dem erfolgreichen Neustarttest entfernt.

Die echte ZÄPP-Quelle enthält im Zielfeld neben Ortsnamen auch Sonderanzeigen
wie „Bleibt gesund!“ oder „Abfahrt in 3 Minuten“. Diese werden als gemeldete
Zieltexte ebenfalls dauerhaft gesammelt. Es werden keine unbelegten Ortsnamen
oder Zielzuordnungen daraus abgeleitet und keine Sondertexte stillschweigend
weggefiltert. Vor der Aktivierung bereits abgelaufene oder überschriebene
Fahrzeugmeldungen lassen sich aus dem vorhandenen Cache nicht nachträglich
rekonstruieren; die Sammlung startet mit dem validierten vorhandenen Bestand
und wächst mit neu akzeptierten Meldungen.

## Dauerhafte Linienzuordnung zu Fahrtzielen am 12.11.2026

Die gemeinsame alphabetische Liste erhält aufklappbare Einträge mit den
zum jeweiligen Ziel gemeldeten Linien. Ziel-Linien-Paare werden dauerhaft
und ohne Duplikate in der zusätzlichen Tabelle fahrtziel_linien gespeichert.
Die heutige Rücknahme der Meldungszählung bleibt bestehen; frühere
Statistiktabellen werden nicht reaktiviert. Historische unbekannte Linien
werden nicht geraten. Gültige vorhandene Cachepositionen und neue akzeptierte
Fahrzeugmeldungen liefern belegte Zuordnungen.
Eigene Rücknahmesicherung:
`/home/do1ffe/rb-map-sicherungen/2026-11-12_15-16-08-ziellinien`.

Die vollständige Python-Suite besteht mit 106 Tests, darunter zwölf neue
Backendtests und 18 Fahrtziel-Integrationstests. Die bestehenden 84
JavaScript-Tests bestehen ebenfalls. Geprüft wurden mehrere Linien pro Ziel,
Ziel-/Linienwechsel desselben Fahrzeugs, Normalisierung, natürliche Sortierung,
leere Zuordnungen, gültige aktive und archivierte Cachepositionen, Neustarts,
Positionsablauf, atomarer Rollback und Nachholung von Schreib-/Lesefehlern.
Ein Test blockiert jeden Zugriff auf die alten Statistiktabellen und bestätigt,
dass sie nicht verwendet werden. HTML enthält native Details und sichere
Ziel-/Linientexte. Die vorhandenen Speicherwarnungen nennen nun auch Linien.
Belege: `pruefbelege/ziellinien-python.log`,
`pruefbelege/ziellinien-backend.log`,
`pruefbelege/ziellinien-integration.log`,
`pruefbelege/ziellinien-javascript.log`.

37 protokollierte isolierte Browserprüfungen bestätigen natürliche Sortierung,
Mehrfachlinien, den Leerhinweis, sichere Ziel-/Linientexte, Klick, Touch,
Enter und Leertaste sowie Aufklappen ohne JavaScript. Der echte automatische
Abruf nach 30 Sekunden ergänzt eine neue Linie und ein neues Ziel, ohne
offene Details oder Tastaturfokus zu verlieren. Eine API-Störung lässt den
vorhandenen Stand sichtbar. Desktop hell, Handy dunkel und schmales Handy
hell bleiben ohne JavaScript-Fehler und horizontalen Überlauf nutzbar.
Desktop und Handy wurden auch visuell geprüft. Drei weitere Prüfungen
bestätigen nach Ablauf der Positionen und echtem Prozessneustart alle
30 Testziele mit 34 unveränderten Zuordnungen. Ein unabhängiges Review
fand keine blockierenden Befunde. Belege:
`pruefbelege/ziellinien-browser-ergebnis.json`,
`pruefbelege/ziellinien-neustart-ergebnis.json`,
`pruefbelege/ziellinien-review.json`.

Die Rücknahme wurde in einer temporären Projektkopie erfolgreich ausgeführt:
Zehn Dateien entsprechen danach exakt ihren Originalen und die neue
Zuordnungstestdatei ist entfernt. Nachträgliche Dateiänderungen verhindern
den Austausch; wiederholte Rücknahme ist unschädlich. Die Datenbank blieb
bytegenau unverändert, auch beim Öffnen mit dem vorherigen Positionsspeicher.
Zielnamen und die zusätzliche Linienzuordnung bleiben gespeichert. Die
vorherige Rücknahmehilfe passt wieder, die alten Tests bestehen. Beleg:
`/home/do1ffe/rb-map-sicherungen/2026-11-12_15-16-08-ziellinien/prüfung-2026-11-12_15-22-19-66fraoj4/ergebnis.json`.

Die Erweiterung wurde bereitgestellt und am 12.11.2026 um 15:23:36 (Europe/Berlin)
öffentlich geprüft. Alle 280 bisherigen Zielnamen und alle
360 noch gültigen Fahrzeugpositionen sind erhalten.
Beim Abgleich waren für 109 Ziele insgesamt
155 Ziel-Linien-Paare dauerhaft gespeichert. Alle
153 normalisierbaren Paare der vorhandenen
Fahrzeugpositionen waren in der neuen Tabelle enthalten. Die alten
Statistiktabellen sind gegenüber der Sicherung exakt unverändert. SQLite ist
intakt; MQTT ist verbunden und abonniert, ohne Speicherfehler. HTML, API und
statische Dateien entsprechen dem geprüften Stand. Vorher wurde eine
konsistente SQLite-Sicherung angelegt. Beleg:
`pruefbelege/ziellinien-online-ergebnis.json`.

Für Bautzen war beim Abgleich weiterhin keine belegte Linie vorhanden.
Die Oberfläche zeigt deshalb den Leerhinweis, bis eine neue akzeptierte
Meldung ein tatsächliches Linienpaar liefert. Es wurden keine historischen
Linienzuordnungen erfunden oder aus Zieltexten abgeleitet.

Die rein lesende öffentliche Browserprüfung bestätigt Desktop mit 1440,
Handy mit 390 Pixeln im Darkmode und schmales Handy mit 320 Pixeln. Aufklappen,
Linienanzeige und Leerhinweis funktionieren; beim echten 30-Sekunden-Abruf
bleiben Details geöffnet und der Tastaturfokus erhalten. Es gab keine
JavaScript-Fehler oder horizontalen Überläufe. Beleg:
`pruefbelege/ziellinien-live-browser-ergebnis.json`.
Eigene Vorschauprozesse sind beendet und die temporären Testdaten entfernt.
Die Rücknahmehilfe prüft den Produktionsstand erfolgreich; tatsächlich
angewandt wurde die Rücknahme ausschließlich in der isolierten Testkopie.

## Letzter Empfang je Fahrtziel und Linie am 12.11.2026

Die Linienanzeige erhält Datum und Uhrzeit der letzten zum Ziel empfangenen
Meldung. Die bisherige Zuordnung bleibt bestehen. Eine additive nullable
Spalte speichert nur belegte Empfangszeiten; ältere Daten ohne Zeitpunkt
werden als unbekannt angezeigt, bis eine Meldung oder gültige Cacheposition
einen Zeitpunkt belegt. Meldungszählung und Häufigkeitsgruppen bleiben aus.
Eigene Rücknahmesicherung:
`/home/do1ffe/rb-map-sicherungen/2026-11-12_15-32-59-ziellinienzeiten`.

117 Python-Tests und 84 JavaScript-Tests bestanden. Die neuen Fälle prüfen
unter anderem idempotente Migration, unbekannte Altzeiten, UTC-Vergleich,
getrennte Ziel-Linien-Paare und unveränderte Originalzeiten bei Archivierung.
Fehlgeschlagene Schreibvorgänge behalten neuere offene Zeiten auch dann,
wenn danach eine ältere Position erfolgreich geschrieben oder die Datenbank
neu eingelesen wird. Ziel, Linie, Empfang und Position werden atomar gesichert.

Die isolierte Browserprüfung besteht 42 Prüfpunkte bei 1440, 390 und 320
Pixeln, hell und dunkel sowie ohne JavaScript. Eine Änderung ausschließlich
der Empfangszeit erscheint beim echten 30-Sekunden-Abruf; aufgeklappte Ziele
und Tastaturfokus bleiben erhalten. Sommer-/Winterzeit, unbekannte Altzeiten,
lange und HTML-artige Texte funktionieren ohne Überlauf oder Skriptausführung.
Drei weitere Prüfungen bestätigen nach echtem Prozessneustart und Ablauf
sämtlicher Fahrzeugpositionen unverändert 23 Ziele und 27 Linienpaare samt
Empfangszeiten. Der unabhängige Code-Review hat keine Befunde ergeben.
Belege: `pruefbelege/ziellinienzeiten-python.log`,
`pruefbelege/ziellinienzeiten-javascript.log`,
`pruefbelege/ziellinienzeiten-browser-ergebnis.json`,
`pruefbelege/ziellinienzeiten-neustart-ergebnis.json`,
`pruefbelege/ziellinienzeiten-review.json`.

Die Rücknahme wurde ausschließlich in einer isolierten Projektkopie geprüft.
Alle elf Dateien entsprechen danach wieder ihrem Ausgangsstand; die alten
106 Python- und 84 JavaScript-Tests bestehen. Änderungsschutz und wiederholte
Rücknahme funktionieren. Die Datenbank bleibt bytegenau unverändert, auch
beim Öffnen mit dem vorherigen Positionsspeicher. Gespeicherte Empfangszeiten
bleiben in der zusätzlichen Spalte erhalten. Beleg:
`/home/do1ffe/rb-map-sicherungen/2026-11-12_15-32-59-ziellinienzeiten/prüfung-2026-11-12_15-41-29-aof7n38p/ergebnis.json`.

Die Änderung wurde um 15:42 Uhr (Europe/Berlin) bereitgestellt und öffentlich
gegen SQLite und den vorher gesicherten Bestand abgeglichen. Alle 280 Ziele
und 358 noch gültigen Positionen blieben erhalten. Beim ersten Abgleich waren
220 Ziel-Linien-Paare gespeichert: 157 mit belegter Empfangszeit und 63 noch
ohne rekonstruierbaren Zeitpunkt. Alle 157 normalisierbaren Cachepaare sind
mit mindestens ihrer ursprünglichen Empfangszeit übernommen. Die früheren
Statistiktabellen sind unverändert, SQLite ist intakt und MQTT verbunden und
abonniert, ohne Speicherfehler. In einem anschließenden Intervall von knapp
30 Sekunden aktualisierten echte Meldungen 121 Paarzeiten; kein bisheriger
Zeitpunkt ging zurück. Belege:
`pruefbelege/ziellinienzeiten-online-ergebnis.json` und
`pruefbelege/ziellinienzeiten-live-fortschritt.json`.

Der öffentliche Browserlauf bestätigt die Anzeige auf Desktop und zwei
Mobilbreiten, einschließlich Darkmode und echtem 30-Sekunden-Abruf. Die
angezeigten Empfangszeiten stimmen mit der API überein; offene Details und
Fokus bleiben erhalten. Navigation und Footer funktionieren, ohne Seitenfehler
oder horizontale Überläufe. Eigene Browser und Vorschau sind beendet und die
temporären Testdaten entfernt. Beleg:
`pruefbelege/ziellinienzeiten-live-browser-ergebnis.json`.
Die Rücknahmehilfe prüft den finalen Produktionsstand erfolgreich.

## Linien je Ziel nach letztem Empfang am 12.11.2026

Beim Aufklappen steht die zuletzt für dieses Ziel gemeldete Linie oben.
Unbekannte Empfangszeiten folgen am Ende. Bei Zeitgleichheit bleibt die
natürliche Linienfolge erhalten. Die API liefert diese Reihenfolge sowohl
für das erste HTML als auch für die automatische Aktualisierung. Die
Zielnamen bleiben alphabetisch. Die gespeicherten Daten werden nicht verändert.
117 vorhandene Python-Tests bestanden; es wurden keine neuen Unit-Tests ergänzt.
Eigene Rücknahmesicherung: `/home/do1ffe/rb-map-sicherungen/2026-11-12_15-45-15-zielliniensortierung`.

Die Rücknahme wurde in einer temporären Projektkopie erfolgreich geprüft:
Dateien werden exakt wiederhergestellt, fremde Änderungen blockieren den
Austausch und wiederholte Rücknahme ist unschädlich. Die Datenbank blieb
bytegenau erhalten; die vorherige Rücknahmehilfe passt danach wieder.
Beleg: `pruefbelege/zielliniensortierung-rücknahme.json`.

Isolierte und öffentliche Browserprüfung bestanden: Desktop, Mobil im
Darkmode, initiales HTML ohne JavaScript und echter 30-Sekunden-Abruf.
Eine neue Meldung für eine vorhandene Linie rückt sie nach oben; Details
und Tastaturfokus bleiben erhalten. Gleichzeitige Meldungen sind natürlich
sortiert, unbekannte Zeiten folgen zuletzt. Keine Seitenfehler oder Überläufe.
Der unabhängige Code-Review hat keine Befunde ergeben.

Die Änderung ist online. Der öffentliche API-Abgleich um 15:48:57 Uhr
(Europe/Berlin) bestätigt korrekte Sortierung für 280 Ziele und 234 Linienpaare.
Alle bisherigen Ziele und Linien bleiben erhalten, keine gespeicherte Zeit
wurde zurückgesetzt. MQTT ist verbunden und abonniert, ohne Speicherfehler.
Eigene Vorschau, Browser und temporäre Testdaten wurden entfernt. Die
Rücknahmehilfe prüft den Produktionsstand erfolgreich.
Belege: `pruefbelege/zielliniensortierung-ergebnis.json`,
`pruefbelege/zielliniensortierung-review.json`,
`pruefbelege/zielliniensortierung-online-ergebnis.json` und
`pruefbelege/zielliniensortierung-öffentlich-ergebnis.json`.

## Abfahrtsziele mit Minutenangaben zusammenfassen am 12.11.2026

Die Listenansicht fasst die vollständig passenden Ziele „Abfahrt in N Minute“
und „Abfahrt in N Minuten“ als „Abfahrt in … Minuten“ zusammen. Linien werden
über alle Varianten vereinigt; je Linie gilt der neueste belegte Empfang.
Die neue Gruppe zählt einmal und ist alphabetisch eingeordnet. Die
Originalsammlung und Fahrzeugdaten bleiben unverändert gespeichert.
Eigene Rücknahmesicherung: `/home/do1ffe/rb-map-sicherungen/2026-11-12_21-21-32-abfahrtsziele`.

121 Python-Tests bestanden, darunter 25 Fahrtziel-Integrationsprüfungen.
Vier zusätzliche Fälle prüfen die Vereinigung und UTC-Maximalzeiten der
Linien, den unveränderten Eingabebestand, Erhaltung der Originalziele nach
Neustart und Ablauf, exakte Erkennung einschließlich Singular, unbekannte
Zeiten sowie eine Kollision mit einem echten Ziel namens „Abfahrt in … Minuten“.
Ähnlich klingende Zieltexte mit Zusätzen bleiben getrennt. Belege:
`pruefbelege/abfahrtsziele-python.log` und
`pruefbelege/abfahrtsziele-integration.log`.

Die isolierte Browserprüfung bestätigt die Zusammenfassung und Aktualisierung
auch bei neu hinzugekommenen Minutenvarianten. Die offene Gruppe und der
Tastaturfokus bleiben beim echten 30-Sekunden-Abruf erhalten. Desktop, Mobil
im Darkmode und HTML ohne JavaScript sind korrekt. Der unabhängige Review
hat keine Befunde ergeben. Eingabedaten und SQLite blieben in der isolierten
Prüfung unverändert; alle 17 Originalziele sind weiter vorhanden.

Die Änderung wurde bereitgestellt. Am 12.11.2026 um 21:25:10 Uhr
(Europe/Berlin) bestätigt der öffentliche Abgleich 301 gespeicherte
Originalziele und 260 angezeigte Einträge. 42 Minutenvarianten werden in
einer Gruppe mit 31 Linien zusammengefasst. Alle bisherigen Originalziele,
Linien und Empfangszeiten sind erhalten; kein Zeitpunkt wurde zurückgesetzt.
Die öffentliche Browserprüfung bestätigt Zähler, Linien und Zeiten auf
Desktop, Mobil und ohne JavaScript sowie beim echten 30-Sekunden-Abruf.
Es gab keine Seitenfehler oder horizontalen Überläufe.

Die Rücknahme wurde ausschließlich in einer temporären Projektkopie geprüft.
Alle sechs Dateien wurden exakt wiederhergestellt; Änderungsschutz und
wiederholte Rücknahme funktionieren, die Datenbank blieb bytegenau erhalten.
Die vorherige Rücknahmehilfe passt anschließend wieder. Eigene Browser und
Vorschau sind beendet, temporäre Testdaten entfernt. Die Rücknahmehilfe prüft
den finalen Produktionsstand erfolgreich.
Belege: `pruefbelege/abfahrtsziele-ergebnis.json`,
`pruefbelege/abfahrtsziele-review.json`,
`pruefbelege/abfahrtsziele-online-ergebnis.json`,
`pruefbelege/abfahrtsziele-öffentlich-ergebnis.json` und
`pruefbelege/abfahrtsziele-rücknahme.json`.

## Höchster Abfahrtswert am 13.11.2026

Der Sammeleintrag „Abfahrt in … Minuten“ zeigt den höchsten bisher erfassten
Minutenwert zusätzlich an, auch im zugeklappten Zustand. Der Wert wird aus
den dauerhaft gespeicherten Originalzielen abgeleitet. Linienzuordnungen und
Empfangszeiten bleiben unverändert. Eigene Rücknahmesicherung:
`/home/do1ffe/rb-map-sicherungen/2026-11-13_11-45-10-abfahrtsmaximum`.

125 Python-Tests bestanden, darunter 29 Fahrtziel-Integrationsprüfungen.
Vier neue Fälle prüfen numerische Maximalwerte einschließlich 0 und führenden
Nullen, Ziele ohne Linienangabe, fehlende Zahlen, lange Zahlentexte sowie die
Erhaltung nach Neustart, Ablauf und kleineren neuen Meldungen. Die Zusatzzeile
wird separat vom Zielnamen gelesen; Zielanzahl und Gruppenschlüssel bleiben
unverändert. Belege: `pruefbelege/abfahrtsmaximum-python.log` und
`pruefbelege/abfahrtsmaximum-integration.log`.

Isolierte Browserprüfung erfolgreich: fehlende Zahlen, 0, Singular 1,
führende Nullen und 9 → 10 → 99 → 100 werden korrekt dargestellt. Ein neuer
höherer Wert ohne Linienangabe verändert ausschließlich das Maximum; beim
echten 30-Sekunden-Abruf bleiben offene Details, derselbe Summary-Knoten und
Fokus erhalten. Kleinere Meldungen senken den Wert nicht. Desktop, Mobil
390 dunkel, 320 hell, ohne JavaScript und 5000-stellige Zahl wurden geprüft.
Keine horizontalen Überläufe oder Seitenfehler; unabhängiger Review ohne Befund.

Die Änderung ist online. Der Abgleich am 13.11.2026 um 11:48:58 Uhr
(Europe/Berlin) bestätigt 99 als höchsten gespeicherten Minutenwert. Sämtliche
329 Originalziele und bisherigen Linien/Zeiten bleiben erhalten. Die Anzeige
enthält weiterhin 286 Einträge; die Gruppe vereint 44 Minutenvarianten und
47 Linien. Die öffentliche Browserprüfung bestätigt die sichtbare Zusatzzeile
auf Desktop und Mobil sowie ohne JavaScript und beim automatischen Abruf.

Die Rücknahme wurde ausschließlich in einer temporären Kopie geprüft:
Alle acht Dateien werden exakt wiederhergestellt, spätere Änderungen verhindern
den Austausch und die Datenbank bleibt bytegenau erhalten. Die vorherige
Rücknahmehilfe passt anschließend wieder. Eigene Browser, Vorschau und
Testdaten sind aufgeräumt; die Rücknahmehilfe prüft den Produktionsstand.
Belege: `pruefbelege/abfahrtsmaximum-ergebnis.json`,
`pruefbelege/abfahrtsmaximum-review.json`,
`pruefbelege/abfahrtsmaximum-online-ergebnis.json`,
`pruefbelege/abfahrtsmaximum-öffentlich-ergebnis.json` und
`pruefbelege/abfahrtsmaximum-rücknahme.json`.

## Linien beim höchsten Abfahrtswert am 13.11.2026

Die Zusatzzeile zeigt die zum höchsten Minutenwert belegten Linien. Nur
Originalziele mit demselben numerischen Wert liefern die Zuordnung. Kleinere
Minutenangaben und das Gruppenlabel allein werden ausgeschlossen. Die
bisherige Gesamtliste bleibt erhalten. Rücknahmesicherung:
`/home/do1ffe/rb-map-sicherungen/2026-11-13_11-53-57-maximumlinien`.

128 Python-Tests bestanden, darunter 32 Fahrtziel-Integrationsprüfungen.
Drei neue Fälle prüfen den Ausschluss kleinerer Werte und des Gruppenlabels,
führende Nullen und doppelte Linienschreibweisen, die Sortierung anhand der
Empfänge zum exakten Höchstwert sowie einen höheren Wert ohne Linie und die
spätere Zuordnung. Vorhandene Anzeige- und Langzahltests wurden angepasst.
Belege: `pruefbelege/maximumlinien-python.log` und
`pruefbelege/maximumlinien-integration.log`.

Isolierter Browserlauf und unabhängiger Review erfolgreich. Eine neue Linie
zum Höchstwert erscheint beim echten 30-Sekunden-Abruf auch dann, wenn Zahl,
Zielnamen, Gesamtlinien und Gruppenzeiten unverändert bleiben. Der offene
Zustand, derselbe Summary-Knoten und Fokus bleiben erhalten. Gleiche Zahlen
mit führenden Nullen und doppelte Linienschreibweisen werden zusammengeführt.
Höhere Werte verwerfen vorherige Maximumlinien; ohne belegte Zuordnung steht
„Linie noch unbekannt“. HTML-artige Linientexte bleiben sicherer Text.

Die Änderung ist online. Der öffentliche SQL-/API-Abgleich am 13.11.2026 um
11:57:39 Uhr (Europe/Berlin) bestätigt „Höchster Wert: 99 Minuten · Linie 180“.
329 Originalziele und sämtliche bisherigen Linien/Empfangszeiten sind erhalten;
die Anzeige enthält weiterhin 286 Einträge, die Gruppe 44 Varianten und 47
Linien. Die öffentliche Browserprüfung bestätigt Desktop, 390 Pixel dunkel,
320 Pixel hell, HTML ohne JavaScript und automatischen Abruf. Keine Fehler
oder horizontalen Überläufe.

Die Rücknahme wurde in einer isolierten Kopie geprüft: sieben Dateien exakt
wiederhergestellt, Änderungsschutz und Wiederholung erfolgreich, Datenbank
bytegenau erhalten und vorherige Rücknahmehilfe wieder passend. Eigene
Browser, Vorschau und Testdaten sind aufgeräumt. Die Rücknahmehilfe prüft
den finalen Produktionsstand erfolgreich.
Belege: `pruefbelege/maximumlinien-ergebnis.json`,
`pruefbelege/maximumlinien-review.json`,
`pruefbelege/maximumlinien-online-ergebnis.json`,
`pruefbelege/maximumlinien-öffentlich-ergebnis.json` und
`pruefbelege/maximumlinien-rücknahme.json`.

## Empfangszeiten der Linien am Höchstwert am 13.11.2026

Jede Linie am höchsten Abfahrtswert erhält den Zeitpunkt ihres letzten
Empfangs mit exakt diesem Minutenwert. Die Zuordnung nutzt die bereits
berechneten Maximumzeiten und die dauerhaft gespeicherten Originaldaten.
Datenbank und Fahrzeugdarstellung bleiben unverändert. Rücknahmesicherung:
`/home/do1ffe/rb-map-sicherungen/2026-11-13_12-00-18-maximumzeiten`.

128 Python-Tests bestanden, darunter 32 Fahrtziel-Integrationsprüfungen.
Bestehende Fälle wurden gezielt erweitert: exakte Maximumzeit trotz neuerer
Meldung derselben Linie mit niedrigerer Zahl, UTC-Maximum über 99/099,
unbekannte Zeiten und Erhaltung nach Neustart. Der HTML-Parser trennt die
Maximumzeiten von der gewöhnlichen Linienanzeige. Syntax sowie Whitespace-
und Konfliktprüfung erfolgreich. Belege: `pruefbelege/maximumzeiten-python.log`
und `pruefbelege/maximumzeiten-integration.log`.

Isolierter Browserlauf und unabhängiger Review erfolgreich. Jede Maximumlinie
zeigt ihre eigene exakte Zeit. Beim echten 30-Sekunden-Abruf wurde ausschließlich
eine Maximumzeit geändert; Zahl, Linien und übrige Gruppenzeiten blieben
identisch. Der offene Zustand, Summary-Knoten und Fokus bleiben erhalten.
99/099/0099, unbekannte Altzeiten, Sommerzeit mit Datumswechsel, ein höheres
Maximum und sichere Linientexte wurden ebenfalls geprüft.

Die Änderung ist online. Der öffentliche SQL-/API-Abgleich am 13.11.2026 um
12:05:00 Uhr (Europe/Berlin) bestätigt für 99 Minuten die Linie 180 und deren
letzten exakten Empfang 2026-11-12T16:47:31.579Z. Die Oberfläche zeigt dafür
12.11.2026, 17:47:31 Uhr. Alle 330 Originalziele und vorhandenen Linien/Zeiten
sind erhalten; die Anzeige umfasst 287 Einträge. Der öffentliche Browserlauf
bestätigt Desktop, 390 Pixel dunkel, 320 Pixel hell, HTML ohne JavaScript und
automatischen Abruf. Es gab keine Seitenfehler oder Überläufe.

Die Rücknahme wurde ausschließlich in einer isolierten Kopie geprüft: acht
Dateien exakt wiederhergestellt, Änderungsschutz und Wiederholung erfolgreich,
Datenbank bytegenau erhalten und vorherige Rücknahmehilfe wieder passend.
Eigene Browser, Vorschau und Testdaten sind aufgeräumt. Die Rücknahmehilfe
prüft den finalen Produktionsstand erfolgreich.
Belege: `pruefbelege/maximumzeiten-ergebnis.json`,
`pruefbelege/maximumzeiten-review.json`,
`pruefbelege/maximumzeiten-online-ergebnis.json`,
`pruefbelege/maximumzeiten-öffentlich-ergebnis.json` und
`pruefbelege/maximumzeiten-rücknahme.json`.

## Eigene Abfahrtshöchstwerte je Linie am 13.11.2026

Die aufgeklappte Abfahrtsgruppe zeigt je Linie ihren eigenen höchsten
Minutenwert und den letzten Empfang genau dieses Werts. Die Reihenfolge
richtet sich nach diesen Empfangszeiten. Globale Übersicht, Originaldaten
und andere Fahrtziele bleiben erhalten. Rücknahmesicherung:
`/home/do1ffe/rb-map-sicherungen/2026-11-13_12-08-56-linienhoechstwerte`.

130 Python-Tests bestanden, darunter 34 Fahrtziel-Integrationsprüfungen.
Zwei neue Fälle und angepasste bestehende Erwartungen prüfen unterschiedliche
eigene Höchstwerte/Zeiten, kleinere Folgemeldungen, spätere Wiederholungen,
Neustart/Ablauf, 09/9 mit UTC-Vergleich, 0/1, einen größeren Wert mit unbekannter
Zeit und das Gruppenlabel ohne Zahl. Die bisherigen Rohaggregatzeiten sind
weiter separat geprüft. Syntax und Whitespace-/Konfliktprüfung erfolgreich.
Belege: `pruefbelege/linienhoechstwerte-python.log` und
`pruefbelege/linienhoechstwerte-integration.log`.

Isolierter Browserlauf und unabhängiger Review erfolgreich. Jede Linie zeigt
einen eigenen Wert mit exakter Zeit. Beim echten 30-Sekunden-Abruf änderte
sich ausschließlich eine eigene Höchstwertzeit; globale Übersicht und
übrige Gruppenwerte blieben identisch, Fokus und offene Details erhalten.
Desktop, Mobil, HTML ohne JavaScript, unbekannte Werte, höhere Zahlen mit
älterer Zeit und sichere Texte wurden geprüft. Ein echter Prozessneustart
erhält alle acht Testlinien mit ihren Werten, Zeiten und der Reihenfolge.

Die Änderung ist online. Der unabhängige SQL-/API-Abgleich am 13.11.2026 um
12:13:44 Uhr (Europe/Berlin) bestätigt alle 47 eigenen Höchstwerte und Zeiten.
Beispiele: Linie 180 mit 99 Minuten, Linie 145 mit 29 Minuten und Linie 101
mit 30 Minuten. Alle 330 Originalziele und vorherigen Linien/Zeiten sind
erhalten; die Ansicht enthält 287 Einträge. Statische Dateien entsprechen
dem geprüften Stand. Der öffentliche Browserlauf bestätigt Desktop, Mobil,
HTML ohne JavaScript und den automatischen Abruf, ohne Seitenfehler oder
Überläufe. Ein zuvor mit SIGTERM abgebrochener Browserprozess wurde einmal
mit gebündelten DOM-Lesezugriffen wiederholt; dieser Lauf war erfolgreich.

Die Rücknahme wurde ausschließlich in einer temporären Kopie geprüft:
Alle acht Dateien exakt wiederhergestellt, Änderungsschutz und Wiederholung
erfolgreich, Datenbank bytegenau erhalten, vorherige Rücknahmehilfe wieder
passend. Eigene Browser, Vorschau und Testdaten sind aufgeräumt. Die
Rücknahmehilfe prüft den finalen Produktionsstand erfolgreich.
Belege: `pruefbelege/linienhoechstwerte-ergebnis.json`,
`pruefbelege/linienhoechstwerte-neustart-ergebnis.json`,
`pruefbelege/linienhoechstwerte-review.json`,
`pruefbelege/linienhoechstwerte-online-ergebnis.json`,
`pruefbelege/linienhoechstwerte-öffentlich-ergebnis.json` und
`pruefbelege/linienhoechstwerte-rücknahme.json`.

## Farbige Markierung neuer Zielanzeigen am 14.11.2026

Neue Zielanzeigen werden für 24 Stunden ab dem ersten Empfang violett mit
„Neu · 24h“ markiert. Der erste Empfang wird dauerhaft gespeichert und bei
weiteren Meldungen nicht auf einen späteren Zeitpunkt gesetzt. Bestehende
Ziele haben weiterhin einen unbekannten Erstempfang und werden nicht
fälschlich neu markiert. Die zusammengefasste Abfahrtsgruppe verwendet den
ältesten belegten Erstempfang; ein enthaltenes Altziel ohne Erstzeit verhindert
eine Neu-Markierung der Gruppe.

147 Python-Tests bestanden, davon 13 neue Backendtests und vier neue
HTML-/API-Prüfungen. Geprüft wurden Migration, Wiederholungen, Neustart, Ablauf
des Fahrzeugcaches, ungültige Nachrichten, Schreib-/Lese-/Öffnungsfehler,
Nachholen der ursprünglichen Erstzeit sowie die exakte 24-Stunden-Grenze,
Zeitzonen und Zusammenfassung der Minutenanzeigen. JavaScript- und
Python-Syntaxprüfung bestanden.

Rücknahmesicherung:
`/home/do1ffe/rb-map-sicherungen/2026-11-14_17-04-14-neueziele`.
Die Rücknahme ersetzt keine Datenbank; die neue additive Spalte bleibt erhalten.
Beleg: `pruefbelege/neueziele-python.log`.

Der isolierte Browserlauf bestätigt Desktop, 320 Pixel, Dunkelmodus und HTML
ohne JavaScript. Eine absichtlich auf 2045 gestellte Browseruhr verändert die
Markierung nicht. Die 24-Stunden-Grenze wird auch bei blockierter API und nach
einer Hintergrundpause eingehalten. Der automatische 30-Sekunden-Abruf ergänzt
neue Ziele alphabetisch und erhält Fokus und aufgeklappte Details.

Die Rücknahme wurde in einer temporären Kopie geprüft: zwölf Dateien korrekt
zurückgenommen, zwischenzeitliche Änderungen geschützt, wiederholbare Rücknahme,
Datenbank unverändert und vorherige Rücknahmehilfe wieder passend. Der alte
Speichercode kann die additive Spalte erhalten. Belege:
`pruefbelege/neueziele-ergebnis.json` und `pruefbelege/neueziele-rücknahme.json`.

Die Änderung wurde am 14.11.2026 um 17:12 Uhr (Europe/Berlin) bereitgestellt.
Alle 371 ursprünglichen Zielanzeigen, ihre Linien und bisherigen Empfangszeiten
sind erhalten. Die gruppierte Ansicht enthält 318 Einträge. SQLite ist intakt,
MQTT ist verbunden und abonniert; der öffentliche Abgleich bestätigte 185
aktuelle Fahrzeuge und keinen Speicherfehler. Öffentliche statische Dateien
entsprechen dem geprüften Stand.

Der öffentliche Browserlauf bestätigt HTML ohne JavaScript, Desktop, 390 Pixel
dunkel und 320 Pixel hell ohne JavaScriptfehler oder Überlauf. Nach einem
echten 30-Sekunden-Abruf stimmen die eingefügten DOM-Daten exakt mit dessen
API-Antwort überein; Fokus und aufgeklappte Details bleiben erhalten. Die
isolierte Neustartprüfung erhält neun Testziele samt Erstzeiten, Linien und
Abfahrtsmaxima. Vorschau und temporäre Testdaten sind entfernt.
Belege: `pruefbelege/neueziele-online-ergebnis.json`,
`pruefbelege/neueziele-öffentlich-ergebnis.json` und
`pruefbelege/neueziele-neustart-ergebnis.json`.

Auf Wunsch wurde die rückwirkende Markierung der letzten 24 Stunden geprüft.
Die letzte vollständige Vergleichsliste vor der Aktivierung stammt vom
13.11.2026 um 12:11:32 Uhr (Europe/Berlin) und enthält 330 Ziele. Die seither
hinzugekommenen 41 Ziele lassen sich nicht sicher dem engeren 24-Stunden-Fenster
zuordnen. Die Datenbank bewahrt nur letzte Linienmeldungen; die früheren
Zähltabellen enden am 12.11., und das Dienstjournal enthält keine MQTT-Nutzlasten.
Deshalb wurden keine ungesicherten historischen Erstzeiten eingetragen. Der
Befund einschließlich Vergleichskandidaten liegt in
`pruefbelege/neueziele-rückblick.json`.

## Einmalige Neu-Markierung von 41 Zielanzeigen am 14.11.2026

Auf ausdrücklichen Wunsch werden die 41 in `neueziele-rückblick.json`
identifizierten Zielanzeigen einmalig für 24 Stunden markiert. Die feste
Auswahl und Frist liegen getrennt von Erstempfängen in
`data/zielmarkierungen-einmalig.json`. Beginn: 14.11.2026, 17:22:25 Uhr,
Ende: 15.11.2026, 17:22:25 Uhr (Europe/Berlin). Die zehn Minutenvarianten
teilen eine Gruppenmarkierung; somit erhalten 32 Listeneinträge das Abzeichen.
Es werden keine SQLite-Daten oder tatsächlichen Erstempfangszeiten verändert.

154 Python-Tests bestanden, darunter sieben neue Einmaligkeitsprüfungen.
Browserprüfungen für Hell/Dunkel, 320 Pixel und HTML ohne JavaScript bestanden.
Die Einmalfrist endet exakt nach 24 Stunden auch ohne API und bei falsch
gestellter Geräteuhr. Reguläre neue Ziele bleiben korrekt markiert. Wiederholte
Meldungen, ein echter Prozessneustart und ein 30-Sekunden-Abruf verlängern die
Frist nicht. Erstempfänge, Linien, Höchstwerte, Fokus und offene Details bleiben
erhalten. Vorschau und temporäre Daten wurden entfernt.

Rücknahmesicherung: `/home/do1ffe/rb-map-sicherungen/2026-11-14_17-17-28-einmalig-neu`.
Belege: `pruefbelege/einmalig-neu-python.log`,
`pruefbelege/einmalig-neu-ergebnis.json` und
`pruefbelege/einmalig-neu-neustart-ergebnis.json`.

Die Änderung ist online. Öffentliche API und Browser bestätigen exakt die
41 ausgewählten Originalziele als 32 markierte Listeneinträge mit derselben
festen Frist. Sämtliche unbekannten Erstempfänge bleiben NULL, SQLite ist
intakt, MQTT ist verbunden und abonniert. Desktop, 390 Pixel dunkel, 320 Pixel
hell, HTML ohne JavaScript und der echte automatische Abruf wurden öffentlich
geprüft; keine Seitenfehler oder Überläufe. Fokus und offene Details bleiben
erhalten. Rücknahme ausschließlich in einer Testkopie erfolgreich geprüft:
neun Dateien, Änderungsschutz, Wiederholbarkeit, Datenbank unverändert und
vorherige Rücknahmehilfe wieder passend. Belege:
`pruefbelege/einmalig-neu-online-ergebnis.json`,
`pruefbelege/einmalig-neu-öffentlich-ergebnis.json` und
`pruefbelege/einmalig-neu-rücknahme.json`.

## Schalter „Nur neue Ziele“ am 15.11.2026

Der neue Schalter oberhalb der Liste filtert die aktuell als neu markierten
Ziele. Standard ist die vollständige Sammlung. Anzahl, Überschrift und
Leerzustand folgen der Auswahl. Die Markierung läuft weiterhin nach ihrer
bestehenden 24-Stunden-Frist ab; bei aktivem Filter wird die Zeile verborgen,
beim Ausschalten bleibt sie normal und alphabetisch sichtbar. Details und
DOM-Knoten bleiben erhalten. Der Fokus eines abgelaufenen ausgeblendeten Ziels
wechselt zum Schalter. Backend, Datenbank und feste Einmalfrist bleiben
unverändert. Ohne JavaScript bleibt die vollständige Liste lesbar.

154 bestehende Python-Tests und JavaScript-Syntaxprüfung erfolgreich. Der
isolierte Browserlauf prüft Maus, Leertaste und Enter, korrekte Zählung,
regulären und einmaligen Ablauf auch ohne API und bei falscher Geräteuhr,
Fokuswechsel, erhaltene Details und den leeren Filter. Ein echter
30-Sekunden-Abruf ergänzt neue Ziele alphabetisch und erhält die Auswahl.
Desktop, Dunkelmodus, 320 Pixel und HTML ohne JavaScript sind ohne Überlauf
geprüft. Die Vorschau und temporären Testdaten sind aufgeräumt.

Rücknahmesicherung: `/home/do1ffe/rb-map-sicherungen/2026-11-15_10-19-52-neufilter`.
Belege: `pruefbelege/neufilter-python.log` und
`pruefbelege/neufilter-ergebnis.json`.

Die Änderung ist online. API-/Dateiabgleich bestätigt 328 erhaltene Anzeigen,
unveränderte Erstempfänge, unveränderte Einmalfrist und unveränderten
Backendcode. Die öffentliche Browserprüfung zeigt aktuell 42 von 328 Zielen
bei aktivem Filter und alle 328 bei ausgeschaltetem Filter. Desktop, 390 Pixel
dunkel, 320 Pixel hell, HTML ohne JavaScript sowie der echte automatische
Abruf sind erfolgreich geprüft. Keine Browserfehler oder Überläufe.

Die Rücknahme wurde ausschließlich in einer Kopie geprüft: fünf Dateien,
Änderungsschutz, wiederholbare Rücknahme, unveränderte Datenbank/Frist und
vorherige Rücknahmehilfe wieder passend. Belege:
`pruefbelege/neufilter-online-ergebnis.json`,
`pruefbelege/neufilter-öffentlich-ergebnis.json` und
`pruefbelege/neufilter-rücknahme.json`.

## Gespeicherte Stellung des Neuzielschalters am 15.11.2026

„Nur neue Ziele“ speichert seine Stellung im Browser unter
`rb-nur-neue-ziele` (`localStorage`). Beim nächsten Laden werden Schalter,
Beschriftung, Zählung und Filter gemeinsam wiederhergestellt. Ohne gültige
gespeicherte Auswahl startet der Filter ausgeschaltet. Nicht erlaubter
Speicherzugriff verhindert die Bedienung auf der offenen Seite nicht.
Die Markierungsfristen und Datenbank bleiben unverändert.

38 bestehende Fahrtziel-Tests sowie die JavaScript-Syntaxprüfung bestanden.
Der gezielte Browserlauf bestätigt Ein/Aus nach Neuladen, Übernahme im neuen
Tab, fehlende und ungültige Speicherwerte sowie Fehler beim Lesen, Schreiben
und beim Zugriff auf localStorage. Andere Browserschlüssel bleiben erhalten.
Ein gespeichertes Ein verlängert keine Frist: Nach Ablauf ist der Neu-Filter
leer; Ausschalten zeigt alle gespeicherten Ziele normal. Kein Browserfehler.
Vorschau und temporäre Daten sind aufgeräumt.

Rücknahmesicherung: `/home/do1ffe/rb-map-sicherungen/2026-11-15_10-46-53-neufilter-speichern`.
Belege: `pruefbelege/filterspeicher-python.log` und
`pruefbelege/filterspeicher-ergebnis.json`.

Die Änderung ist online. Öffentlich bestätigt: Ein bleibt nach Reload
aktiv (aktuell 43 von 329 Zielen), neuer Tab übernimmt Ein, Aus bleibt nach
Reload ausgeschaltet. Andere lokale Speicherwerte bleiben unverändert.
API, Erstempfänge, Einmalfrist und Backenddateien sind unverändert; der
Liveempfang läuft fehlerfrei. Die Rücknahme wurde ausschließlich in einer
Kopie geprüft: vier Dateien, Änderungsschutz, Wiederholbarkeit, Datenbank
und Frist unverändert, vorherige Rücknahmehilfe wieder passend. Belege:
`pruefbelege/filterspeicher-online-ergebnis.json`,
`pruefbelege/filterspeicher-öffentlich-ergebnis.json` und
`pruefbelege/filterspeicher-rücknahme.json`.
