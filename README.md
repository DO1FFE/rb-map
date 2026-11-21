# Live-ÖPNV-Karte Essen und Mülheim an der Ruhr

Die Flask-Anwendung zeigt die von ZÄPP / ivanto gelieferten Fahrzeugpositionen
auf einer Leaflet-Karte für Essen und Mülheim an der Ruhr. Beide Städte verwenden
denselben Fahrzeugdatenbestand; die gemeinsame Ansicht benötigt keinen zweiten
Empfänger. Die Fahrzeugliste zeigt Linie, Ziel und Auslastung.
Im Karten-Popup erscheint zusätzlich das Alter des letzten Empfangs: bis
59 Sekunden in Sekunden, danach in ganzen Minuten und ab einer Stunde in
Stunden mit verbleibenden Minuten. Die Angabe aktualisiert sich beim Öffnen und
sekündlich im geöffneten Popup anhand der Serverzeit. Die Auslastungsstufen aus
`fillLevels` erscheinen als „Leer“, „Halb voll“, „Voll“ oder „Unbekannt“.
Mehrere Werte bleiben in ihrer Reihenfolge erhalten und werden durch „ / “
getrennt. Fehlende Angaben erscheinen als „Unbekannt“. Eine betriebliche
Kursnummer liefert diese Quelle nicht; die Fahrzeugkennung bleibt in der API
separat verfügbar.

Rechts neben jedem Fahrzeugmarker zeigt ein senkrechter Balken die Auslastung:
Bei „Leer“ ist das untere Segment grün, bei „Halb voll“ zusätzlich das mittlere
orange und bei „Voll“ zusätzlich das obere rot. Inaktive Segmente bleiben grau;
bei „Unbekannt“ sind alle drei grau. Bei mehreren gelieferten Werten zeigt der
gemeinsame Balken die höchste bekannte Stufe. Die vollständigen Angaben bleiben
im Popup und als Text am Balken für Mauszeiger und Screenreader verfügbar.

Die Positionen werden direkt aus den Fahrzeugmeldungen übernommen. Das
Messverfahren, die Positionsgenauigkeit und die ursprüngliche Messzeit sind
unbekannt. Die globale Statusanzeige nennt die Quelle und den letzten lokalen
Empfangszeitpunkt. Fahrplanprognosen werden nicht als Fahrzeugpositionen verwendet.

## Bedienung der Karte

Die Oberfläche kennzeichnet das Angebot als „ÖPNV in Echtzeit“ und nennt im
Seitenkopf „Echtzeitdaten aus ZÄPP“. Petrolfarbene Akzente, ruhigere Flächen
und klarer gegliederte Bedienelemente heben Karte und Fahrzeuge hervor. Die
Statusanzeige „Echtzeitdaten“ nennt weiterhin Verbindung und letzten Empfang.
Die Erläuterung unterscheidet frische Fahrzeugmeldungen von letzten gespeicherten
Positionen: Ein längerer Anzeigezeitraum macht ältere Positionen sichtbar,
ohne sie als aktuell empfangene Meldung auszugeben. Die bekannten Fahrzeugfilter,
Sortierung, mobilen Bedienelemente und der Dunkelmodus bleiben verfügbar.

Verkehrsmittel, Linie, Anzeigezeitraum und Haltestellen stehen zusammen in der
Filterleiste. Die Fahrzeugart wird zuerst gewählt: Bei „Bus“ bietet die Linienauswahl
nur Buslinien an, Karte und Fahrzeugliste zeigen nur Busse. Eine beim Artwechsel
unpassende Linienauswahl wird auf „Alle Linien“ zurückgesetzt; eine passende bleibt
erhalten. „Alle“ öffnet die Linienauswahl wieder für sämtliche Verkehrsmittel.
Das Informationssymbol öffnet Erläuterungen zur Datenquelle und die
Farblegende. Verbindung und letzter Empfang bleiben kompakt auf der Karte sichtbar.

Oberhalb der rechten Fahrzeugliste lässt sich nach **Linie**, **Ziel**,
**Verkehrsmittel**, **Auslastung** oder **letztem Empfang** sortieren. Zu jedem
Merkmal sind beide Richtungen wählbar. Standard ist die aufsteigende Linienfolge;
Zahlen werden natürlich geordnet, beispielsweise 2 vor 10 und NE2 vor NE11.
Bei Auslastung zählt wie beim Balken die höchste bekannte Stufe. Fehlende oder
unbekannte Angaben stehen unabhängig von der Richtung am Ende. Die Sortierung
wird nach den Fahrzeugfiltern auf alle passenden Fahrzeuge angewandt, bevor die
Liste auf 80 Einträge begrenzt wird. Karte, ausgewähltes Fahrzeug und geöffnetes
Popup bleiben beim Wechsel der Listenreihenfolge erhalten.

Merkmal und Richtung werden gemeinsam im lokalen Browserspeicher gesichert und
beim nächsten Besuch wiederhergestellt. Ist die Speicherung gesperrt, bleibt die
Sortierung für die geöffnete Seite bedienbar. Auf dem Handy befinden sich die
Bedienelemente in der geöffneten Fahrzeugliste.

Ein Klick auf einen Fahrzeugeintrag zentriert dessen Position und öffnet das Popup.
Neu empfangene Positionswechsel werden in der Karte über 800 Millisekunden weich
angezeigt. Ein geöffnetes Popup und die Fahrzeugnachführung bewegen sich dabei
mit. Trifft währenddessen eine weitere Meldung ein, beginnt der neue Übergang
an der gerade angezeigten Position; es entsteht keine Warteschlange alter
Bewegungen. Empfangszeit, Auslastung, Ziel und übrige Daten werden sofort
übernommen. Die Zwischenpositionen dienen nur der Darstellung zwischen zwei
empfangenen Koordinaten und sind weder zusätzliche Messungen noch Vorhersagen.
Der Übergang läuft mit sanftem Anfahren und Abbremsen. Er gilt nur zwischen
frischen Positionen, deren vorheriger Empfang weniger als 60 Sekunden
zurückliegt, und bei einer Strecke bis zu zwei Kilometern. Ältere Positionen
und größere Sprünge werden direkt übernommen. Auch bei ausgeblendeter Seite
oder aktivierter Betriebssystemoption für reduzierte Bewegung wird direkt die
empfangene Position angezeigt. Bei Rückkehr zum Tab schließt eine zuvor
unterbrochene Nachführung einmal zur tatsächlichen Position auf. Das
Herausfiltern oder Entfernen eines Fahrzeugs beendet dessen Animation. Gleiche Zielkoordinaten starten sie nicht erneut.

Solange das ausgewählte Fahrzeug ein geöffnetes Popup hat, folgt die Karte seinen
neu empfangenen Positionen bei unveränderter Zoomstufe. Im laufenden sichtbaren
Betrieb lösen unveränderte Koordinaten keine zusätzliche Nachführung aus. Das Schließen des Popups, Herausfiltern oder Entfernen
des Fahrzeugs beendet die Nachführung. Ein erneut geöffnetes Fahrzeug-Popup
aktiviert sie wieder; es werden ausschließlich die gelieferten Positionen verwendet.
Die Listeneinträge bleiben beim Aktualisieren erhalten, damit die Tastaturauswahl
nicht verloren geht. Auf dem Handy lässt sich die Fahrzeugliste am Griff hochziehen
oder über die Schaltfläche öffnen und schließen; die Fahrzeugauswahl klappt sie
wieder ein. Die Bedienung funktioniert auch per Tastatur. Escape schließt geöffnete
Informationen, die Zeitraumwahl oder die fokussierte mobile Fahrzeugliste.

Der Schalter im Seitenkopf wechselt zwischen heller und dunkler Darstellung.
Ohne eigene Auswahl folgt die Seite der Hell-/Dunkel-Einstellung des Betriebssystems.
Eine bewusste Auswahl wird für diese Website im Browser gespeichert und bei
erneuten Besuchen wiederverwendet. Wenn der Browser die lokale Speicherung
verhindert, funktioniert der Wechsel weiterhin für die geöffnete Seite.

Der Dunkelmodus umfasst Filter, Fahrzeugliste, Informationsfenster, Status,
Popups, Kartensteuerung und Footer. Auch die OpenStreetMap-Karte wird abgedunkelt;
dafür werden ausschließlich die Kartenkacheln farblich angepasst. Fahrzeugmarker,
Linienfarben und die grünen, orangen und roten Auslastungssegmente behalten ihre
Bedeutung und Farben. Kartenanbieter und Quellenangaben bleiben erhalten. Die
Darstellung nativer Formularelemente folgt ebenfalls dem gewählten Farbschema.
Der Wechsel erhält Kartenausschnitt, Zoomstufe, Filter und ein geöffnetes
Fahrzeug-Popup.

Der Schieberegler „Anzeigezeitraum“ bietet **60 Sekunden, 120 Sekunden,
300 Sekunden, 30 Minuten, 1 Stunde und 6 Stunden**. Jede neu geöffnete Karte
startet mit 60 Sekunden. Die Auswahl gilt nur für die jeweilige Ansicht und
beeinflusst andere Besucher nicht. Je Fahrzeug wird die letzte empfangene
Position angezeigt, keine Fahrtspur. Ältere oder derzeit nicht bestätigte
Positionen sind bei längeren Zeiträumen blasser und gestrichelt markiert.
Längere Liniennamen wie NE11 oder NE12 erhalten größere Kreise ohne Zeilenumbruch.

Die Gestaltung vor dieser Modernisierung ist vollständig gesichert. Die
[Anleitung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-10-25_07-34-21-vor-modernisierung/ANLEITUNG.txt)
beschreibt den geprüften Wiederherstellungsbefehl. Das Skript prüft zunächst alle
Dateien, sichert den aktuellen Stand und stellt nur die von der Gestaltung
betroffenen Dateien zurück. Zwischenzeitlich veränderte Dateien werden nicht
ungeprüft überschrieben. Fahrzeugdatenquelle und API bleiben dabei unverändert.

Die Speicherung der Stellung von „Nur neue Ziele“ besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-15_10-46-53-neufilter-speichern/ANLEITUNG.txt).
Diese Stufe zuerst zurücknehmen. Der Filter selbst bleibt erhalten.

Der Schalter „Nur neue Ziele“ besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-15_10-19-52-neufilter/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen. Alle Ziele und Markierungsfristen bleiben erhalten.

Die einmalige Markierung von 41 bisherigen Zielanzeigen besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-14_17-17-28-einmalig-neu/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen; die reguläre Neu-Markierung bleibt aktiv.

Die farbige Markierung neuer Zielanzeigen besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-14_17-04-14-neueziele/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen. Ziele und gespeicherte Empfangszeiten bleiben erhalten.

Die eigenen Höchstwerte je Linie besitzen eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-13_12-08-56-linienhoechstwerte/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen, um die vorherige Linienliste wiederherzustellen.
Alle Originaldaten und die globale Höchstwertübersicht bleiben erhalten.

Die Empfangszeiten der Linien beim Höchstwert besitzen eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-13_12-00-18-maximumzeiten/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen, um die bisherige Zusatzzeile ohne Zeiten
wiederherzustellen. Alle Originaldaten bleiben erhalten.

Die Linienangabe beim höchsten Abfahrtswert besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-13_11-53-57-maximumlinien/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen, um die zugehörigen Linien wieder auszublenden.
Höchstwert, Gruppe und Originaldaten bleiben dabei erhalten.

Die Anzeige des höchsten Abfahrtswerts besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-13_11-45-10-abfahrtsmaximum/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen, um die Zusatzzeile auszublenden. Die
Abfahrtsgruppe und sämtliche gespeicherten Originaldaten bleiben erhalten.

Die Zusammenfassung der Abfahrtsziele besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-12_21-21-32-abfahrtsziele/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen, um alle Minutenangaben wieder einzeln
anzuzeigen. Die Originalziele, Linien und Empfangszeiten bleiben erhalten.

Die Sortierung nach letztem Empfang besitzt eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-12_15-45-15-zielliniensortierung/ANLEITUNG.txt).
Anschließend bei Bedarf diese Sortierung zurücksetzen und danach
bei Bedarf die Empfangszeiten oder die Linienanzeige zurücknehmen.

Die zuletzt empfangenen Meldungen je Fahrtziel und Linie besitzen eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-12_15-32-59-ziellinienzeiten/ANLEITUNG.txt).
Anschließend diese Stufe zurücknehmen, um die Linienanzeige ohne Empfangszeiten
wiederherzustellen. Bereits gespeicherte Zeiten bleiben in der Datenbank.

Die dauerhaft gespeicherten Linien je Fahrtziel besitzen eine eigene
[Sicherung zur Rücknahme](/home/do1ffe/rb-map-sicherungen/2026-11-12_15-16-08-ziellinien/ANLEITUNG.txt).
Danach diese Stufe zurücknehmen, um die bisherige Liste ohne Linienanzeige
wiederherzustellen. Die gesammelten Zielnamen und Linienzuordnungen bleiben
dabei in der Datenbank erhalten.

Die späteren Änderungen haben eigene Sicherungen. Für die Rückkehr zu einem
älteren Stand die Rücknahmen in dieser Reihenfolge ausführen und beim gewünschten
Stand aufhören; so stimmen die Dateiprüfungen der vorherigen Sicherungen überein:

1. [Fahrtzielliste zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-11-11_21-01-21-fahrtziele/ANLEITUNG.txt). Die neue Listenseite und ihr Kartenlink werden zurückgenommen; die dauerhafte Zielsammlung, Fahrzeugdaten und Echtzeitkarte bleiben erhalten.
2. [Echtzeitgestaltung zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-30_20-35-52-echtzeitgestaltung/ANLEITUNG.txt). Die bisherigen Farben, Abstände und Beschriftungen werden wiederhergestellt; weiche Bewegung, Live-Übertragung und Fahrzeugdaten bleiben erhalten.
3. [Weiche Fahrzeugbewegung zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-30_19-52-50-weiche-fahrzeugbewegung/ANLEITUNG.txt). Die unmittelbare Positionierung wird wiederhergestellt; direkte Übertragung, Empfangszeiten und gespeicherte Fahrzeugdaten bleiben erhalten.
4. [Direkte Übertragung neuer Fahrzeugmeldungen zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-30_19-35-06-sekundentakt/ANLEITUNG.txt). Die bisherigen Fünf-Sekunden-Abrufe werden wiederhergestellt; Sortierung, Fahrzeugdatenbank und gemeinsames Stadtgebiet bleiben erhalten.
5. [Fahrzeugsortierung zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-26_00-09-08-fahrzeugsortierung/ANLEITUNG.txt). Die Fahrzeugdatenbank und das gemeinsame Stadtgebiet bleiben erhalten.
6. [Erweiterung um Mülheim zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-25_20-41-33-mülheim/ANLEITUNG.txt). Die Rücknahme sichert die Standardpositionsdatenbank automatisch; abweichende Datenbankpfade vorher wie dort beschrieben sichern. Die wiederhergestellte Essen-Version entfernt Mülheimer Positionen beim Laden.
7. [Dunkelmodus zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-25_15-35-55-darkmode/ANLEITUNG.txt).
8. [Dauerhaften Sechs-Stunden-Speicher zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-25_08-41-58-sechs-stunden-speicher/ANLEITUNG.txt).
9. [Fahrzeugnachführung zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-25_08-14-43-fahrzeugnachführung/ANLEITUNG.txt).
10. [Filterreihenfolge und abhängige Linienauswahl zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-25_08-06-19-verkehrsmittelfilter/ANLEITUNG.txt).
11. [Modernisierung zurücknehmen](/home/do1ffe/rb-map-sicherungen/2026-10-25_07-34-21-vor-modernisierung/ANLEITUNG.txt).

## Dauerhafte Fahrtziele ohne doppelte Einträge

Unter [`/liste`](https://rb.do1ffe.de/liste) werden die bekannten Fahrtziele
alphabetisch und jeweils nur einmal gesammelt. Die Karte verlinkt diese Seite
im Informationsbereich. Neue ZÄPP-Fahrzeugmeldungen ergänzen die Sammlung
automatisch; der Empfänger läuft bereits ab dem Start der Anwendung und
benötigt keinen Seitenbesuch. Ein späterer Zielwechsel eines Fahrzeugs oder das Ablaufen seiner
Position aus dem Sechs-Stunden-Cache entfernt bereits gesammelte Ziele nicht.
Die Sammlung bleibt auch nach einem Neustart erhalten. Sie liegt in der
zusätzlichen Tabelle `fahrtziele` derselben SQLite-Datenbank, die über
`ZAEPP_CACHE_DB` für die Fahrzeugpositionen konfiguriert ist. Die Bereinigung
alter Positionen betrifft diese Tabelle nicht. Bereits vorhandene gültige
Fahrzeugmeldungen ergänzen beim Start den ersten Zielbestand.

Die Liste ist kein vollständiger Fahrplan: Sie enthält die vom Datenbestand
bekannten Zieltexte und wächst mit den empfangenen Meldungen. Leere oder
unbekannte Zielangaben werden nicht als Fahrtziel gezählt. Führende und
nachfolgende Leerzeichen sowie mehrfache Zwischenräume werden vereinheitlicht;
Groß-/Kleinschreibung und gleichwertige Unicode-Schreibweisen erzeugen keine
doppelten Einträge. Umlaute bleiben in der Darstellung erhalten.

Die Seite zeigt die Zahl der unterschiedlichen Fahrtziele und den Stand der
Liste. Bei sichtbarer Seite liest sie über `/api/fahrtziele` alle 30 Sekunden
den aktuellen Sammlungsstand; beim Zurückkehren in einen ausgeblendeten Tab
erfolgt ein sofortiger Abruf. Über „Liste aktualisieren“ ist das erneute Laden
auch ohne JavaScript möglich. Fehlgeschlagene Abrufe lassen den bisherigen
Stand sichtbar. Bei deaktiviertem oder gestörtem dauerhaftem Speicher weist
die Seite darauf hin. HTML und API werden mit `Cache-Control: no-store`
ausgeliefert. Die Darstellung
ist auf Handy und Desktop scrollbar; der bestehende Dunkelmodus sowie eine
Rückkehr zur Karte stehen zur Verfügung.

Die Rücknahme der neuen Funktion erhält die dauerhaft gespeicherte
Zielsammlung. Der vorherige Programmstand verwendet sie nicht; sie wird weder
gelöscht noch zusammen mit dem Fahrzeugcache bereinigt.

### Nur neue Zielanzeigen anzeigen

Der Schalter **„Nur neue Ziele“** oberhalb der Liste blendet alle derzeit
unmarkierten Ziele aus. Seine Stellung wird unter `rb-nur-neue-ziele` im
Browserspeicher (`localStorage`) gespeichert und nach Neuladen wiederhergestellt.
Ohne gespeicherte Auswahl startet er ausgeschaltet. Die Auswahl gilt für
diesen Browser und wird nicht an den Server übertragen. Bei gesperrtem
Browserspeicher bleibt der Schalter für die offene Seite bedienbar. Bei
aktivem Filter zeigt der Zähler die sichtbaren Ziele im Verhältnis zum
Gesamtbestand. Gibt es keine markierten Ziele, erscheint ein eigener
Leerhinweis. Ohne JavaScript bleibt die vollständige Sammlung lesbar.

Die bestehenden 24-Stunden-Fristen gelten unverändert. Sobald eine reguläre
oder einmalige Markierung abläuft, wird die Zeile bei aktivem Filter
verborgen. Nach Ausschalten des Filters ist das Ziel weiterhin alphabetisch
und ohne abgelaufene Markierung sichtbar. Neue API-Einträge werden automatisch
passend eingeordnet. Aufgeklappte Details bleiben erhalten; läuft die
Markierung eines fokussierten Eintrags ab, erhält der Schalter den Fokus.
Der Filter verändert keine Empfangszeiten oder gespeicherten Daten.

### Neue Zielanzeigen der letzten 24 Stunden

Zielanzeigen, die erstmals innerhalb der letzten 24 Stunden empfangen wurden,
erhalten einen farbigen Akzent und das Abzeichen **„Neu · 24h“**. Die
alphabetische Reihenfolge bleibt erhalten. Der Zeitpunkt liegt dauerhaft in
`fahrtziele.zuerst_empfangen_utc`; erneute Meldungen und Neustarts setzen ihn
nicht zurück. Bestehende Ziele behalten einen unbekannten ersten Empfang
(`NULL`), weil dieser bisher nicht erfasst wurde. Sie werden nicht nachträglich
als neu ausgegeben. Es werden keine Meldungen gezählt.

`/api/fahrtziele` liefert dafür `erster_empfang_je_ziel`: einen UTC-Zeitpunkt
oder `null` je dargestelltem Ziel. Die Markierung gilt ab dem ersten Empfang
bis unmittelbar vor dessen 24-Stunden-Grenze. JavaScript lässt sie automatisch
ablaufen, auch wenn der nächste Abruf scheitert; als Zeitbasis dient die
Serverzeit. Ohne JavaScript wird der Zustand beim Seitenaufruf berechnet.
Die Markierung ist auch im Dunkelmodus sichtbar und hat eine Textbeschriftung.

Die Abfahrtsgruppe erhält den frühesten bekannten Empfang ihrer Varianten.
Ist bei einer bereits enthaltenen Variante kein erster Empfang bekannt,
bleibt auch der Gruppenbeginn unbekannt. Ein später hinzukommender Minutenwert
verjüngt somit die bestehende Gruppe nicht.

Eine gesonderte einmalige Markierung gilt für die 41 Zielanzeigen aus dem
Vergleich mit dem Bestand vom 13.11.2026 um 12:11 Uhr. Die feste Auswahl und
der Aktivierungs- und Ablaufzeitpunkt stehen in
`data/zielmarkierungen-einmalig.json`. Diese Markierung läuft nach 24 Stunden
automatisch aus. Neustarts und weitere Meldungen verlängern sie nicht. Sie
ändert keine gespeicherten Erstempfangszeiten; unbekannte Zeiten bleiben
`NULL`. Die API liefert dafür getrennt `einmalige_markierung_je_ziel`.
Der Tooltip nennt bei dieser Markierung den Ablaufzeitpunkt.

Zehn der 41 Anzeigen sind Minutenvarianten der bestehenden Abfahrtsgruppe.
Diese erhalten gemeinsam eine Gruppenmarkierung; insgesamt werden damit
32 Listeneinträge einmalig markiert. Nach Ablauf bleibt die bestehende Regel
für tatsächlich neu empfangene Ziele aktiv.

### Zusammengefasste Abfahrtsmeldungen

In `/liste` und `/api/fahrtziele` erscheinen Ziele wie „Abfahrt in 3 Minuten“
und „Abfahrt in 10 Minuten“ gemeinsam als **„Abfahrt in … Minuten“**. Auch
„Abfahrt in 1 Minute“ wird erfasst. Die Erkennung verlangt den vollständigen
Text mit einer Zahl; andere Zieltexte oder zusätzliche Ortsangaben bleiben
unverändert. Die angezeigte Zielanzahl zählt die Gruppe einmal.

Schon beim zugeklappten Sammeleintrag zeigt „Höchster Wert: … Minuten“ den
höchsten bisher gespeicherten Minutenwert. Maßgeblich sind die Originalziele,
auch wenn zu einem Ziel noch keine Linie bekannt ist. Neue höhere Angaben
werden automatisch übernommen; kleinere Meldungen senken den Wert nicht.
Die API liefert `höchste_abfahrtsminuten` als Dezimalzeichenfolge ohne führende
Nullen oder `null`, wenn keine konkrete Minutenangabe vorliegt. Die Zahl wird
aus der bestehenden Sammlung abgeleitet und benötigt keine neue DB-Spalte.

Neben dem Höchstwert stehen die Linien, die genau diesen Minutenwert gemeldet
haben, beispielsweise „Höchster Wert: 99 Minuten · Linie 180“. Mehrere Linien
werden ohne Duplikate nach dem letzten Empfang für diesen Wert sortiert.
Schreibweisen mit führenden Nullen zählen zum gleichen Zahlenwert. Linien
kleinerer Minutenwerte und des Gruppenlabels allein werden nicht übernommen.
Zu einem höheren Wert ohne Linienzuordnung erscheint „Linie noch unbekannt“.
Die API ergänzt `linien_zum_abfahrtsmaximum` als Linienliste; ein Wechsel dieser
Zuordnung aktualisiert die Zusatzzeile auch bei unverändertem Höchstwert.

Je Linie am Höchstwert erscheint außerdem deren letzter Empfang mit genau
diesem Minutenwert als Datum und Uhrzeit in deutscher Ortszeit. Die Angabe
bleibt bereits bei geschlossener Gruppe sichtbar. Unterschiedliche Linien
haben eigene Zeiten. Die API ergänzt `letzter_empfang_je_maximumlinie` mit
UTC-Zeiten beziehungsweise `null`, falls kein belegter Zeitpunkt existiert.
Hierzu werden nur die vorhandenen Originalzuordnungen ausgewertet; spätere
Meldungen kleinerer Minutenwerte verändern diese Zeit nicht. Unbekannte Zeiten
werden als „Letzter Empfang noch unbekannt“ gekennzeichnet. Auch reine
Zeitänderungen werden automatisch angezeigt.

Beim Aufklappen der Abfahrtsgruppe erscheint für **jede Linie ihr eigener
höchster Minutenwert** mit Datum und Uhrzeit der letzten Meldung dieses Werts.
Die Liste ist nach diesen Zeiten absteigend sortiert, unbekannte Zeiten stehen
am Ende und Gleichstände werden natürlich nach Liniennummer geordnet. Ein
neuer größerer Wert ersetzt nur den bisherigen Höchstwert dieser Linie. Bei
erneuter Meldung desselben Werts wird dessen Zeit aktualisiert; kleinere Werte
ändern weder Höchstwert noch Zeit. Andere Fahrtziele behalten ihre Anzeige.

Die API ergänzt `abfahrtsmaximum_je_linie` mit je Linie `minuten` als kanonischer
Dezimalzeichenfolge und `empfangen_um` als UTC-Zeit. Fehlende Werte sind `null`.
Linien, die nur dem Gruppenlabel ohne Zahl zugeordnet sind, erhalten keinen
erfundenen Minutenwert. Die bisherigen aggregierten Empfangszeiten bleiben im
Feld `letzter_empfang_je_ziellinie` verfügbar; die Oberfläche der Abfahrtsgruppe
zeigt die neuen eigenen Höchstwertzeiten. Die vorhandene globale Übersicht
bleibt ebenfalls erhalten. Neue Datenbankspalten sind nicht erforderlich.

Beim Aufklappen erscheinen alle zugehörigen Linien ohne doppelte Einträge.
Je Linie gilt der jüngste belegte Empfang über sämtliche Minutenvarianten;
bekannte Zeiten gehen unbekannten vor. Die zuletzt gemeldete Linie steht
oben, bei Gleichstand gilt die natürliche Linienfolge. Neue Minutenvarianten
werden automatisch in denselben Eintrag aufgenommen.

Die Zusammenfassung erfolgt ausschließlich beim Erstellen der Anzeige und
API-Antwort. Die einzelnen Originalziele, ihre Linien und Zeiten bleiben
unverändert dauerhaft gespeichert. Fahrzeugkarte und Fahrzeugmeldungen
behalten den originalen Zieltext. Ein Zurücksetzen zeigt die Varianten wieder
getrennt an und benötigt keine Datenmigration.

### Linien zu einem Fahrtziel

Jedes Fahrtziel lässt sich aufklappen. Darunter stehen alle zu diesem Ziel
bisher aus akzeptierten ZÄPP-Fahrzeugmeldungen gesammelten Linien. Die Anzeige
ist eine historische Zuordnung und keine Zusage einer aktuellen Bedienung.
Ziele und zugehörige Linien bleiben dauerhaft gespeichert, auch wenn das
Fahrzeug später ein anderes Ziel oder eine andere Linie meldet, seine Position
nach sechs Stunden abläuft oder der Dienst neu startet. Die Liste bleibt
alphabetisch; es gibt keine Häufigkeitsgruppen oder Meldungszählung.

Die additive Tabelle `fahrtziel_linien` speichert jedes normalisierte Paar
aus Ziel und Linie einmal. Zielnamen verwenden die vorhandene Normalisierung;
Linien werden ebenfalls hinsichtlich Unicode, Leerzeichen und Groß-/Kleinschreibung
vereinheitlicht. Angezeigt werden gemeldete Linienbezeichnungen, nach ihrem letzten Empfang
für dieses Ziel absteigend sortiert. Unbekannte Zeiten stehen am Ende; bei
gleichen Zeiten gilt die natürliche Linienfolge (beispielsweise 2, 10, NE2, NE11).
Leere oder unbekannte Linienangaben erzeugen keine Zuordnung. Fehlende Linien werden nicht aus anderen Daten
abgeleitet. Noch vorhandene, geprüfte Fahrzeugpositionen liefern belegte
Startzuordnungen; darüber hinaus ergänzen neue Meldungen die Sammlung.
Für ältere Zielnamen ohne belegtes Paar erscheint ein entsprechender Hinweis.

Die API `/api/fahrtziele` behält `ziele`, `dauerhaft` und `status` und ergänzt
`linien_je_ziel` als Zuordnung vom angezeigten Zielnamen zu einer Linienliste;
unbekannte Zuordnungen enthalten eine leere Liste. Aufgeklappte Einträge und
Tastaturfokus bleiben bei der automatischen Aktualisierung erhalten. Native
Details-Elemente ermöglichen das Aufklappen auch ohne JavaScript.

### Letzte Meldung je Fahrtziel und Linie

Beim Aufklappen steht bei jeder Linie der Zeitpunkt der letzten zu diesem
Ziel empfangenen Meldung. Angezeigt werden Datum und Uhrzeit in deutscher
Ortszeit (`Europe/Berlin`, einschließlich Sommerzeit). Grundlage ist
`empfangen_um` der akzeptierten Fahrzeugmeldung. Es handelt sich um den
Empfang am Dienst; die Quelle liefert keine verlässlich belegte Messzeit.

Die zusätzliche nullable Spalte `zuletzt_empfangen_utc` in `fahrtziel_linien`
speichert den neuesten belegten Zeitpunkt dauerhaft. Die Migration erhält
alle bisherigen Paare. Ältere Meldungen, Cache-Wiederherstellung,
Offline-Markierungen und Wiederholungen beim Speichern setzen keine neuere
Zeit zurück und erzeugen keine erfundene neue Empfangszeit. Die neueste Zeit
gewinnt auch bei mehreren Fahrzeugen derselben Ziel-Linien-Kombination.

Vorhandene gültige Cachepositionen liefern ihren ursprünglichen Zeitpunkt.
Für ältere Zuordnungen ohne belegten Zeitpunkt bleibt der Wert `NULL`; die
Anzeige lautet dann „Letzter Empfang noch unbekannt“. Neue Meldungen ergänzen
oder aktualisieren ihn. Ein Neustart und der Ablauf der Fahrzeugpositionen
entfernen gespeicherte Zeiten nicht.

Die API ergänzt `letzter_empfang_je_ziellinie` als verschachtelte Zuordnung
von Ziel und Linie zu UTC-ISO-Zeit oder `null`. `linien_je_ziel` und alle
bisherigen Felder bleiben erhalten. Auch eine Zeitänderung bei unveränderter
Linie wird automatisch angezeigt; offene Details und Fokus bleiben erhalten.

## Voraussetzungen und Start

Python 3.11 oder neuer und die Pakete aus `requirements.txt` werden benötigt.
Eine eigene virtuelle Umgebung verhindert Konflikte mit dem System-Python:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Danach `http://localhost:8021` öffnen. Die Fahrzeuganzeige benötigt keine lokale
GTFS-Datenbank. Der Empfänger startet beim Start der Anwendung im Hintergrund,
ohne auf die Netzwerkverbindung zu warten. Dadurch wächst die dauerhafte
Zielsammlung auch ohne geöffneten Browser. Die Standardansicht
zeigt Fahrzeuge nach neuen bestätigten Meldungen. Bereits gespeicherte Positionen
können nach einem Neustart in den längeren Anzeigezeiträumen wieder erscheinen;
ohne vorhandenen Bestand bleibt die Karte bis zur ersten Meldung leer.
Bei sichtbarer Seite empfängt der Browser neue Fahrzeugmeldungen unmittelbar
über eine dauerhafte Verbindung zur eigenen API (Server-Sent Events, SSE).
Ist diese Verbindung unterbrochen oder im Browser nicht verfügbar, fragt die
Karte ersatzweise jede Sekunde den lokalen Fahrzeugbestand ab. Ein laufender
Abruf wird nicht überlappt. Im Hintergrund pausiert die Live-Übertragung;
beim Zurückkehren lädt die Karte sofort den aktuellen Bestand.
Neue Meldungen können dadurch bereits mit „vor 0 Sekunden“ oder „vor 1 Sekunde“
im Popup erscheinen. Diese Angabe beschreibt die Zeit seit dem Empfang auf dem
Server. Die ursprüngliche GPS-Messzeit und der Sendetakt des Fahrzeugs bleiben
unbekannt; die direkte Übertragung erzeugt keine zusätzlichen Fahrzeugmeldungen.
Die direkte Übertragung hält auch die Linienauswahl passend zum Fahrzeugbestand
aktuell. Im Ersatzbetrieb wird die Linienliste getrennt davon alle 60 Sekunden
abgerufen. Ein langsamer Linienabruf hält neue Fahrzeugpositionen nicht zurück;
bei einem Fehler wird die Linienabfrage nach fünf Sekunden erneut versucht.
Beim Wechsel des Anzeigezeitraums zählen nur Antworten für die aktuell gewählte
Einstellung.

## Datenabruf und Aktualität

Der Server lädt die Brokerkonfiguration über:

```text
https://service.ivanto.de/srs/api/v1/mqtt/info/?tenant=rbe&bundleIdentifier=de.ivanto.evag&appVersion=Android+15---9.0.2-100290
```

Die Antwort bestimmt Broker und Topic. Bei der Untersuchung lieferte sie
`tcp://mqtt.ivanto.de:2883` und `ivanto/prod/evag/vehiclelivedata/+`.
Der Empfänger verwendet MQTT 3.1.1 mit QoS 2. Browser verbinden sich ausschließlich
mit der eigenen Flask-API; der MQTT-Zugang liegt auf dem Server.

Am 25.10.2026 lieferten auch die Mülheimer App-Einstellungen
`tenant=rbm&bundleIdentifier=de.ivanto.muelheim` denselben Broker und dasselbe Topic.
Eine 90-sekündige Beobachtung bestätigte 145 neue Positionsmeldungen von
27 Fahrzeugen innerhalb der Mülheimer Stadtgrenze, unter anderem auf den Linien
102, 104, 125, 129, 130, 131, 134, 135, 139, 151 und U18. Das belegt die
Mülheimer Abdeckung dieser Quelle; eine vollständige Erfassung des gesamten
Fuhrparks lässt sich daraus nicht ableiten. Angezeigt werden alle passenden
Positionen, die der gemeinsame Feed liefert und die im gewählten Zeitraum liegen.

Eine App-Instanz hält einen Empfänger und einen gemeinsamen Fahrzeugcache.
Die Anwendung sollte deshalb in einem Prozess betrieben werden. Zusätzliche
WSGI-Worker würden jeweils eine eigene MQTT-Verbindung und einen eigenen Cache
aufbauen. Mehrere Browser benötigen keine weiteren MQTT-Abonnements.
Der gemeinsame Fahrzeugcache hält die letzte gültige Position jedes Fahrzeugs
innerhalb Essens oder Mülheims bis zu sechs Stunden vor und schreibt sie zusätzlich in die
SQLite-Datei `data/zaepp_positionen.sqlite3`. Ein kurzer Anzeigezeitraum löscht
diese Daten nicht. Beim Wechsel auf einen längeren Zeitraum lädt die API die
noch gültigen Positionen wieder nach. Es wird je Fahrzeug eine Position
gespeichert, keine Fahrtspur.

Beim Dienstneustart werden die Positionen mit ihrer ursprünglichen UTC-Empfangszeit
wiederhergestellt und zunächst als unbestätigt behandelt. Die vergangene Zeit
zählt vollständig mit: Ein vor fünf Stunden empfangenes Fahrzeug bleibt nach
dem Neustart höchstens eine weitere Stunde im Speicher. Offline-Meldungen,
Stadtaustritt, Retained-Meldungen und Neustarts verlängern diese Frist nicht.
Ab sechs Stunden werden die Positionen entfernt; ungültige oder in der Zukunft
liegende gespeicherte Empfangszeiten werden verworfen.

Bei Unterbrechungen stellt der Empfänger die Verbindung erneut her, mit Wartezeiten
von zunächst einer Sekunde bis höchstens 60 Sekunden. Vor jedem neuen
Verbindungsversuch wird die Brokerkonfiguration erneut geladen. Eine funktionierende
Verbindung bleibt bestehen. Die Status-API unterscheidet Verbindung und
bestätigtes Abonnement.

Für die Anzeige gelten folgende Regeln:

- Gespeicherte MQTT-Meldungen mit `retained=true` werden vollständig ausgeblendet.
  Ihr Empfang belegt keine aktuelle Position.
- Eine neue gültige Position innerhalb Essens oder Mülheims ersetzt den Stand mit derselben
  `vehicleId`, hebt eine vorherige Archivierung auf und beginnt eine neue
  Speicherfrist. Topic und ID müssen zusammenpassen.
- `offline=true` oder eine Position außerhalb beider Stadtgebiete archiviert
  die letzte gültige Stadtposition. Die Standardansicht blendet das Fahrzeug aus;
  in längeren Anzeigezeiträumen bleibt seine unveränderte letzte Stadtposition
  bis zur gewählten Altersgrenze sichtbar. Die Meldung erzeugt keine neue
  Empfangszeit für diese Position. Ohne vorherige Stadtposition wird kein
  Fahrzeugeintrag angelegt.
- Nach **60 Sekunden ohne neue Meldung** gilt ein Fahrzeug als veraltet. In der
  Standardansicht wird es ausgeblendet; bei einem längeren Anzeigezeitraum bleibt
  seine letzte Position bis zur gewählten Grenze sichtbar. Diese Fristen sind
  Regeln dieser Karte und keine Aussagen über die Messzeit des Anbieters.
- Bei einer unterbrochenen Verbindung werden noch vorhandene Fahrzeuge sofort
  als veraltet gekennzeichnet. Nach dem Wiederverbinden benötigen sie eine neue
  Meldung, um wieder als aktuell zu gelten. In längeren Zeiträumen bleiben solche
  Positionen als ältere, unbestätigte Angaben sichtbar.

## Stadtgebiet und optionale Haltestellen

Standard ist die lokale Datei `data/ruhrbahn_gebiet.geojson`. Ihre FeatureCollection
enthält die präzisen Stadtgrenzen von Essen und Mülheim an der Ruhr. Der Filter
prüft beide Polygone; ein Fahrzeug beim Wechsel zwischen den Städten bleibt
damit im selben Anzeigegebiet. Die gemeinsame Boundingbox dient bei vorhandenen
Polygonen nur zur Vorselektion. Quellen, Abruf und ODbL-Lizenz der OSM-Geometrien
stehen in [data/GEBIET-QUELLEN.txt](data/GEBIET-QUELLEN.txt).

`RUHRBAHN_GRENZE_GEOJSON` erlaubt eine eigene lokale GeoJSON-Datei. Die explizite
bisherige Einstellung `ESSEN_GRENZE_GEOJSON` wird weiterhin berücksichtigt und
begrenzt die Ansicht auf ihre konfigurierte Geometrie. Die Reihenfolge lautet:
neue Einstellung in der App-Konfiguration, alte Einstellung dort, neue
Umgebungsvariable, alte Umgebungsvariable, Standarddatei. Ohne lesbare Polygone
verwendet die neue Einstellung als Ersatz die beiden einzelnen Boundingboxen aus
`gtfs_cache.py`; die alte Essen-Einstellung behält ihren bisherigen Essen-Ersatz.
Die Ersatzbereiche sind ungenauer als die mitgelieferten Stadtgrenzen. Die
Status-API nennt das Anzeigegebiet und ob `stadtgrenze` oder `bbox` verwendet wird.

Die Haltestellenebene verwendet weiterhin einen statischen GTFS-Cache. Sie ist
unabhängig von der Fahrzeuganzeige und wird erst ab Zoomstufe 13 im sichtbaren
Kartenausschnitt dargestellt. Nur der Abruf der Haltestellen kann den Import der
Fahrplandaten anstoßen. Bei einem noch nicht fertigen Cache liefert die
Haltestellen-API zunächst eine leere Liste. Der vorhandene GTFS-Cache enthält
bereits die Haltestellen des gesamten Feeds und kann deshalb ohne erneuten Import
für Mülheim verwendet werden. Ein früher auf Essen begrenzter Fahrtenimport
schränkt diese Haltestellentabelle nicht ein. Die Prüfung des bestehenden
Datenbestands ergab 254 zusammengefasste Kartenhaltestellen in Mülheim und
873 in beiden Städten zusammen; Steige und übergeordnete Stationen werden für die
Anzeige wie bisher zusammengefasst. Für die Erweiterung wurde der GTFS-Bestand
weder heruntergeladen noch neu erstellt.

| Einstellung | Bedeutung / Standard |
| --- | --- |
| `ZAEPP_AUTO_START=0` | Automatischen MQTT-Start für Offline-Prüfungen abschalten. |
| `ZAEPP_CACHE_DB` | Dauerhafter Fahrzeugcache, Standard `data/zaepp_positionen.sqlite3` im Projektverzeichnis. Ein leerer Wert deaktiviert die Dateispeicherung für isolierte Prüfungen. |
| `GTFS_AUTO_IMPORT=0` | Automatischen Download und Import der optionalen Haltestellendaten abschalten. |
| `GTFS_STATIC_URL` | Fahrplandownload, Standard `https://download.gtfs.de/germany/nv_free/latest.zip`. |
| `GTFS_STATIC_ZIP` | Lokales Archiv, Standard `data/gtfs_de_nv_latest.zip`. |
| `GTFS_CACHE_DB` | Lokaler Haltestellencache, Standard `data/gtfs_cache.sqlite3`. |
| `RUHRBAHN_GRENZE_GEOJSON` | Lokale Geometrie des Anzeigegebiets, Standard `data/ruhrbahn_gebiet.geojson` mit Essen und Mülheim. |
| `ESSEN_GRENZE_GEOJSON` | Weiterhin unterstützte explizite Einstellung einer lokalen Essen-Geometrie; ohne neue Einstellung verwendet, mit bisherigem Essen-Fallback. |

SQLite ist Bestandteil von Python und benötigt keinen zusätzlichen Datenbankdienst.
Der Dienstbenutzer benötigt Schreibzugriff auf die Datenbank und deren Verzeichnis.

Die früheren Einstellungen `GTFS_RT_URL` und `GTFS_VEHICLE_POSITIONS_URL` steuern
die Fahrzeuganzeige nicht mehr. Der erhaltene Code in `live_daten.py` wird von der
Anwendung nicht als Datenquelle verwendet.

## API

- `GET /api/fahrzeuge`: aktuell gespeicherte Fahrzeuge im Stadtfilter.
- `GET /api/linien`: Linien der angezeigten ZÄPP-Fahrzeuge, ohne GTFS-Ersatzliste.
- `GET /api/live`: dauerhafte SSE-Verbindung mit Anfangsbestand, einzelnen
  Fahrzeugänderungen und Statusmeldungen.
- `GET /api/haltestellen`: optionale statische Haltestellen.
- `GET /api/status`: Quelle, Verbindung, Abonnement, Empfangszeit, Fehler,
  Fahrzeuganzahl, `speicherfehler` und separater Zustand des Haltestellencaches.

Die Fahrzeug-API unterstützt die Filter `linie`, `verkehrsmittel`, `genauigkeit`
und `status`; `line` bleibt als Alias für `linie` erreichbar.

`/api/fahrzeuge`, `/api/linien`, `/api/live` und `/api/status` unterstützen außerdem
`?zeitraum=60`, `120`, `300`, `1800`, `3600` oder `21600` (Sekunden).
Ohne Parameter gelten 60 Sekunden. Ungültige oder mehrfach angegebene Werte
liefern HTTP 400 mit einer deutschen JSON-Fehlermeldung. Die Statusantwort nennt
`anzeigezeitraum_sekunden`, `speicherdauer_sekunden` und die unveränderte
Frischegrenze `veraltet_nach_sekunden: 60`.

Der SSE-Endpunkt sendet zunächst das Ereignis `bestand` mit `fahrzeuge`, `linien`
und `status`. Das Ereignis `fahrzeug` enthält danach die Kennung `id`, den neuen
Datensatz als `fahrzeug` und den Status. Bei `fahrzeug: null` ist der Eintrag aus
der gewählten Ansicht zu entfernen. Statusänderungen und regelmäßige
Verbindungssignale kommen als Ereignis `status`; nach einem erforderlichen
Neuabgleich kann erneut ein vollständiger `bestand` folgen. Alle Ereignisse
tragen JSON im Feld `data`. Linien- und Verkehrsmittelfilter wendet der Browser
auf den gelieferten Bestand an. Jeder Browser hat eine eigene SSE-Verbindung,
während der gemeinsame MQTT-Empfänger weiterverwendet wird.

Die Antwort verwendet `text/event-stream`, `Cache-Control: no-store, no-transform`
und `X-Accel-Buffering: no`. Ein vorgeschalteter Proxy muss diese Antwort
fortlaufend weitergeben. Langsame Browser blockieren den MQTT-Empfang nicht;
nach Überfüllung ihrer auf 128 Ereignisse begrenzten Warteschlange erhalten sie
einen neuen Bestand. Nach einem Verbindungsabbruch wird ebenfalls ein neuer
Anfangsbestand geladen. Nach 15 Sekunden ohne Ereignis sendet der Server ein
Statussignal. Wenn im Browser länger als 35 Sekunden kein Ereignis ankommt,
wird die Verbindung neu aufgebaut und zwischenzeitlich der Ersatzabruf genutzt.
Die kurze anfängliche HTTP-Abfrage gleicht die Browseruhr mit der Serverzeit ab;
danach zählt eine monotone Uhr die vergangene Zeit, unabhängig vom Verstellen
der Geräteuhr. Gepufferte Ereignisse setzen diese Uhr und das Empfangsalter
nicht zurück. Falls beim ersten Pushbestand noch kein HTTP-Zeitabgleich vorliegt,
zählt die Verbindungsaufbauzeit zum Empfangsalter mit. Hat die monotone Uhr
beispielsweise im Ruhezustand pausiert, wird die Zeit erneut per HTTP abgeglichen.

`speicherfehler` ist im fehlerfreien Betrieb eine leere Zeichenkette. Bei einem
Lese-, Schreib- oder Bereinigungsfehler der SQLite-Datei enthält das Feld eine
deutsche Fehlermeldung. Der Liveempfang und der Cache im Arbeitsspeicher laufen
weiter. Ein später erfolgreicher Einzelzugriff löscht den Fehlerhinweis nicht,
weil dadurch fehlgeschlagene Schreibvorgänge noch nicht nachgeholt sind.

Wichtige Fahrzeugfelder:

| Feld | Bedeutung |
| --- | --- |
| `id` | Stabile Markerkennung, beispielsweise `ivanto:rbe:1127`. |
| `fahrzeug_id` | Fahrzeugkennung des Anbieters als Zeichenkette. |
| `linie`, `linien_id`, `ziel` | Linienbezeichnung, Anbieter-Linienkennung und Zieltext. |
| `auslastungen` | Aus `fillLevels` übernommene Liste mit `EMPTY`, `HALF`, `FULL` oder `UNKNOWN`; keine Prozentangabe. |
| `lat`, `lon` | Gelieferte Koordinaten. |
| `verkehrsmittel` | Straßenbahn, U-Bahn, Bus oder Unbekannt. |
| `quelle` | `zaepp`. |
| `genauigkeit` | `unbekannt`. |
| `empfangen_um` | Lokaler Empfangszeitpunkt; `aktualisiert_um` ist dessen Kompatibilitätsalias. |
| `messzeit`, `kursnummer`, `trip_id`, `richtung` | `null`, weil nicht belegt. Der Zieltext ist keine Kompassrichtung. |
| `status` | `aktuell` bei einer in der aktuellen bestätigten Verbindung neu empfangenen, nicht archivierten Position unter 60 Sekunden, sonst `veraltet`. |
| `archiviert` | `true`, wenn eine Offline- oder Stadtaustrittsmeldung die letzte Stadtposition unbestätigt gemacht hat. Ein Neustart allein setzt dieses Feld nicht; wiederhergestellte Positionen haben zunächst trotzdem `status: veraltet`. |
| `verspaetung_s` | Vom Anbieter gelieferte Verspätung in Sekunden, sofern vorhanden. |

Die alten Endpunkte `/vehicles`, `/lines`, `/essen_lines`, `/courses` und
`/missing_courses` bleiben erreichbar. `/vehicles` liefert `course: null` und
die Fahrzeugkennung separat als `vehicle_id`. Beide Kurslisten bleiben leer.

## Tests

Die Tests benötigen kein Netzwerk. Sie prüfen die Verarbeitung aufgezeichneter
ZÄPP-Feldbelegungen bis zur Flask-API sowie ungültige Nachrichten, gespeicherte
Brokerstände, Verbindungszustände, Offline-Archivierung und die Ablaufgrenze.
Die Speichertests prüfen außerdem Neustarts mit unveränderter Empfangszeit,
SQLite-Fehler, beschädigte gespeicherte Daten und parallele Zugriffe.
Die Streamtests prüfen außerdem Anfangsbestand und folgende Einzelmeldungen,
mehrere Browser am gemeinsamen MQTT-Empfänger, Offline-/Stadtaustrittsmeldungen,
Verbindungswechsel, langsame Leser, Abmeldung und die SSE-Antwort der Flask-API.
Die bisherigen GTFS-Tests prüfen weiterhin den erhaltenen Hilfscode und den
Haltestellenimport.

```bash
ZAEPP_AUTO_START=0 ZAEPP_CACHE_DB='' GTFS_AUTO_IMPORT=0 .venv/bin/python -m unittest discover -v
```

Die JavaScript-Verhaltenstests laufen mit Node.js. Sie prüfen Karteninteraktionen
und die Farbschemawahl einschließlich Systempräferenz, gespeicherter Auswahl
und fehlgeschlagenem Speicherzugriff. Hinzu kommen direkte Fahrzeugereignisse,
Hintergrundpause, Ersatzabrufe, Neuverbindung und unverfälschtes Empfangsalter:

```bash
node --test tests/test_karte.js tests/test_farbschema.js
```

## Betrieb mit systemd

Im bestehenden Betrieb heißt der Dienst `rb-map.service`; sein Arbeitsverzeichnis
ist `/home/do1ffe/rb-map`, der HTTP-Port ist 8021. Für die Installation mit
virtueller Umgebung muss `ExecStart` deren Python verwenden. Ein passender
systemd-Override enthält beispielsweise:

```ini
[Service]
ExecStart=
ExecStart=/home/do1ffe/rb-map/.venv/bin/python /home/do1ffe/rb-map/app.py
```

Nach dem Einspielen und Prüfen der Dateien sind bei geändertem Service-Override
`systemctl daemon-reload` und anschließend `systemctl restart rb-map.service`
erforderlich. Für spätere reine Python-Änderungen genügt der Dienstneustart.
Danach `/api/status` auf bestätigtes Abonnement, neu empfangene Fahrzeuge und ein
leeres Feld `speicherfehler` prüfen. Ein erfolgreicher HTTP-Aufruf allein belegt
noch keinen Fahrzeugempfang. Der dauerhafte Fahrzeugcache bleibt beim regulären
Dienstneustart erhalten; sein Alter wird dabei nicht zurückgesetzt.

Ein `.env` wird nicht automatisch geladen. Falls zusätzliche Einstellungen nötig
sind, müssen sie im Dienst als `Environment=` oder über ein ausdrücklich
konfiguriertes `EnvironmentFile=` gesetzt werden. Für die Standard-ZÄPP-Quelle
sind keine Zugangsdaten oder zusätzlichen Umgebungsvariablen nötig.


Hinweis zu den gesammelten Fahrtzielen: Die Sammlung übernimmt das von ZÄPP
gelieferte Zielfeld. Es kann auch Sonderanzeigen wie „Bleibt gesund!“ oder
„Abfahrt in 3 Minuten“ enthalten. Solche Texte werden ebenfalls gesammelt.
Bei der ersten Aktivierung werden vorhandene, validierte Fahrzeugmeldungen
übernommen. Zuvor schon abgelaufene oder überschriebene Ziele können nicht
rückwirkend aus dem Sechs-Stunden-Cache rekonstruiert werden.
