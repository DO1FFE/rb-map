'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const skript = fs.readFileSync(path.join(__dirname, '../static/map.js'), 'utf8');
const startzeit = Date.parse('2026-10-25T12:00:00Z');

function fahrzeug(änderungen = {}) {
  return {
    id: 'ivanto:rbe:1234567890123456789', fahrzeug_id: '1234567890123456789',
    linie: '107', ziel: 'Essen Hbf', lat: 51.45, lon: 7.01,
    verkehrsmittel: 'Straßenbahn', quelle: 'zaepp', status: 'aktuell',
    empfangen_um: new Date(startzeit).toISOString(), richtung: null,
    kursnummer: null, trip_id: null, auslastungen: ['EMPTY'], ...änderungen
  };
}

function textAusMarkup(inhalt) {
  return String(inhalt).replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
}

function element(tagName = 'div', dokument = null) {
  let inhalt = '';
  const klassen = new Set();
  return {
    value: '', textContent: '', style: {}, children: [], options: [{}], checked: true,
    dataset: {}, ereignisse: {}, attribute: {}, tagName: tagName.toUpperCase(), parentNode: null,
    classList: {
      add: name => klassen.add(name),
      toggle: (name, aktiv) => aktiv ? klassen.add(name) : klassen.delete(name)
    },
    addEventListener(name, funktion) { this.ereignisse[name] = funktion; },
    setAttribute(name, wert) { this.attribute[name] = String(wert); },
    getAttribute(name) { return this.attribute[name]; },
    appendChild(kind) {
      kind.remove();
      this.children.push(kind);
      this.options.push(kind);
      kind.parentNode = this;
    },
    insertBefore(kind, bezug) {
      kind.remove();
      const index = bezug ? this.children.indexOf(bezug) : this.children.length;
      assert.ok(index >= 0, 'Der Bezugsknoten muss zum Elternelement gehören');
      this.children.splice(index, 0, kind);
      kind.parentNode = this;
    },
    remove() {
      if (!this.parentNode) return;
      const index = this.parentNode.children.indexOf(this);
      this.parentNode.children.splice(index, 1);
      this.parentNode = null;
      if (dokument?.activeElement === this) dokument.activeElement = null;
    },
    focus() { if (dokument) dokument.activeElement = this; },
    set innerHTML(wert) {
      for (const kind of [...this.children]) kind.remove();
      inhalt = wert;
      this.options = [{}];
    },
    get innerHTML() { return inhalt; }
  };
}

async function umgebung(fahrzeuge = [fahrzeug()], uhrVersatz = 0, optionen = {}) {
  const animationsprüfung = Boolean(optionen.animation);
  const zustand = {
    zeit: startzeit + uhrVersatz, monoton: 0, fahrzeuge, fehler: new Set(),
    marker: [], ebenen: [], intervalle: [], fensterEreignisse: {}, dokumentEreignisse: {},
    kartenEreignisse: {}, empfangsalterElemente: [], aktionen: [], zoom: 12, mobil: false,
    anfragen: [], antwortSperre: null, status: {
      serverzeit: new Date(startzeit).toISOString(), verbunden: true, abonniert: true,
      letzte_aktualisierung: new Date(startzeit).toISOString(), veraltet_nach_sekunden: 60,
      anzeigezeitraum_sekunden: 60, speicherdauer_sekunden: 21600,
      stadtfilter: 'stadtgrenze', hinweis: 'Aktuelle ZÄPP-Fahrzeuge.'
    }, linien: [{ linie: '107', verkehrsmittel: 'Straßenbahn' }]
  };
  zustand.webspeicher = new Map();
  zustand.ströme = [];
  zustand.animationsrahmen = new Map();
  zustand.positionsschritte = [];
  const bewegungspräferenz = {
    matches: Boolean(optionen.reduzierteBewegung), ereignisse: {},
    addEventListener(name, funktion) { this.ereignisse[name] = funktion; }
  };
  let rahmenkennung = 0;
  const rahmenAnfordern = funktion => {
    zustand.animationsrahmen.set(++rahmenkennung, funktion);
    return rahmenkennung;
  };
  const rahmenAbbrechen = kennung => zustand.animationsrahmen.delete(kennung);
  if (optionen.gespeicherteSortierung !== undefined) {
    zustand.webspeicher.set('rb-fahrzeugsortierung', optionen.gespeicherteSortierung);
  }
  const elemente = new Map();
  const dokument = {
    visibilityState: 'visible', activeElement: null,
    getElementById(kennung) {
      if (!elemente.has(kennung)) elemente.set(kennung, element('div', this));
      return elemente.get(kennung);
    },
    createElement: tagName => element(tagName, dokument),
    querySelectorAll: auswahl => auswahl === '.empfangsalter[data-empfangen]'
      ? zustand.empfangsalterElemente : [],
    addEventListener: (name, funktion) => { zustand.dokumentEreignisse[name] = funktion; }
  };
  const karte = {
    setView(punkt, zoom, optionen) {
      zustand.zoom = zoom;
      const koordinaten = Array.isArray(punkt) ? Array.from(punkt) : [punkt.lat, punkt.lng];
      zustand.mitte = { lat: koordinaten[0], lng: koordinaten[1] };
      zustand.aktionen.push({ art: 'zentrieren', punkt: koordinaten, zoom, optionen });
      if (zustand.bewegungsereignisse) {
        for (const [namen, funktion] of Object.entries(zustand.kartenEreignisse)) {
          if (namen.split(' ').includes('moveend')) funktion();
        }
      }
      return this;
    },
    panBy(versatz, optionen) {
      zustand.aktionen.push({ art: 'verschieben', versatz: Array.from(versatz), optionen });
      return this;
    },
    on(name, funktion) { zustand.kartenEreignisse[name] = funktion; }, getZoom: () => zustand.zoom,
    fitBounds() {}, invalidateSize() {}
  };
  if (optionen.animation) {
    const koordinaten = punkt => Array.isArray(punkt) ? { lat: punkt[0], lng: punkt[1] } : punkt;
    Object.assign(karte, {
      getCenter: () => ({ ...zustand.mitte }),
      getBounds: () => ({ pad() { return this; }, contains: () => true }),
      distance(erster, zweiter) {
        const a = koordinaten(erster), b = koordinaten(zweiter), winkel = Math.PI / 180;
        const sehne = Math.sin((b.lat - a.lat) * winkel / 2) ** 2
          + Math.cos(a.lat * winkel) * Math.cos(b.lat * winkel)
          * Math.sin((b.lng - a.lng) * winkel / 2) ** 2;
        return 6371000 * 2 * Math.atan2(Math.sqrt(sehne), Math.sqrt(1 - sehne));
      },
      project(punkt, zoom = zustand.zoom) {
        const ort = koordinaten(punkt), umfang = 256 * 2 ** zoom;
        const sinus = Math.sin(ort.lat * Math.PI / 180);
        return {
          x: (ort.lng + 180) / 360 * umfang,
          y: (0.5 - Math.log((1 + sinus) / (1 - sinus)) / (4 * Math.PI)) * umfang,
          add(versatz) {
            return { x: this.x + (versatz.x ?? versatz[0]), y: this.y + (versatz.y ?? versatz[1]) };
          }
        };
      },
      unproject(punkt, zoom = zustand.zoom) {
        const umfang = 256 * 2 ** zoom, x = punkt.x ?? punkt[0], y = punkt.y ?? punkt[1];
        return {
          lat: Math.atan(Math.sinh(Math.PI * (1 - 2 * y / umfang))) * 180 / Math.PI,
          lng: x / umfang * 360 - 180
        };
      }
    });
  }
  const leaflet = {
    map: () => karte,
    control: { zoom: () => ({ addTo() {} }) }, tileLayer: () => ({ addTo() {} }),
    divIcon: optionen => optionen,
    layerGroup() {
      const ebene = {
        marker: new Set(), geleert: 0, addTo() { return this; },
        clearLayers() {
          this.geleert++;
          for (const marker of this.marker) marker.closePopup();
          this.marker.clear();
        },
        removeLayer(marker) { this.marker.delete(marker); marker.closePopup(); }
      };
      zustand.ebenen.push(ebene);
      return ebene;
    },
    marker(punkt, optionen) {
      const marker = {
        punkt, optionen, offen: false, iconWechsel: 0, popupBindungen: 0, ereignisse: {},
        on(name, funktion) { this.ereignisse[name] = funktion; return this; },
        openPopup() {
          for (const eintrag of zustand.marker) eintrag.offen = false;
          this.offen = true;
          zustand.aktionen.push({ art: 'popup', marker: this });
          return this;
        },
        closePopup() { this.offen = false; return this; },
        isPopupOpen() { return this.offen; },
        getLatLng() { return { lat: this.punkt[0], lng: this.punkt[1] }; },
        bindPopup(inhalt, optionen = {}) {
          this.popup = inhalt;
          this.popupBindungen++;
          this.popupObjekt = { options: { autoPan: true, ...optionen }, getLatLng: () => this.getLatLng() };
        },
        getPopup() { return this.popupObjekt; },
        addTo(ebene) { ebene.marker.add(this); },
        setLatLng(neuerPunkt) {
          this.punkt = Array.isArray(neuerPunkt) ? neuerPunkt : [neuerPunkt.lat, neuerPunkt.lng];
          if (animationsprüfung) zustand.positionsschritte.push({
            marker: this, zeit: zustand.monoton, punkt: Array.from(this.punkt),
            autoPan: this.popupObjekt.options.autoPan
          });
        },
        setIcon(icon) { this.optionen.icon = icon; this.iconWechsel++; },
        setPopupContent(inhalt) { this.popup = inhalt; }
      };
      zustand.marker.push(marker);
      return marker;
    }
  };
  class Prüfuhr extends Date {
    static now() { return zustand.zeit; }
  }
  const kontext = vm.createContext({
    L: leaflet, document: dokument, Date: Prüfuhr, AbortController,
    ...(optionen.animation ? { requestAnimationFrame: rahmenAnfordern, cancelAnimationFrame: rahmenAbbrechen } : {}),
    performance: { now: () => zustand.monoton },
    istMobileAnsicht: () => zustand.mobil,
    setzeFahrzeuglisteOffen: offen => zustand.aktionen.push({ art: 'liste', offen }),
    setInterval: (funktion, intervall) => zustand.intervalle.push({ funktion, intervall }),
    window: {
      ...(optionen.animation ? {
        requestAnimationFrame: rahmenAnfordern, cancelAnimationFrame: rahmenAbbrechen,
        matchMedia: () => bewegungspräferenz
      } : {}),
      ...(optionen.liveUnterstützt ? { EventSource: class Prüfstrom {
        constructor(adresse) {
          this.adresse = adresse;
          this.ereignisse = {};
          this.readyState = 1;
          this.geschlossen = false;
          zustand.ströme.push(this);
        }
        addEventListener(art, funktion) { this.ereignisse[art] = funktion; }
        close() { this.geschlossen = true; this.readyState = 2; }
        sende(art, daten) { this.ereignisse[art]?.({ data: JSON.stringify(daten) }); }
      } } : {}),
      setTimeout: () => 1, clearTimeout() {},
      addEventListener: (name, funktion) => { zustand.fensterEreignisse[name] = funktion; },
      localStorage: {
        getItem(schlüssel) {
          if (optionen.speicherGesperrt) throw new Error('Browserspeicher gesperrt');
          return zustand.webspeicher.get(schlüssel) ?? null;
        },
        setItem(schlüssel, wert) {
          if (optionen.speicherGesperrt) throw new Error('Browserspeicher gesperrt');
          zustand.webspeicher.set(schlüssel, wert);
        }
      }
    },
    async fetch(pfad, optionen) {
      zustand.anfragen.push({ pfad, optionen });
      const adresse = new URL(pfad, 'https://pruefung.invalid');
      const zeitraum = Number(adresse.searchParams.get('zeitraum') || 60);
      const jetzt = startzeit + zustand.monoton + (zustand.serverzeitVersatz || 0);
      const enthalteneFahrzeuge = zustand.fahrzeuge.filter(eintrag => {
        const empfangen = Date.parse(eintrag?.empfangen_um);
        return !Number.isFinite(empfangen) || jetzt - empfangen < zeitraum * 1000;
      }).map(eintrag => {
        if (!eintrag) return eintrag;
        return { ...eintrag, status: jetzt - Date.parse(eintrag.empfangen_um) >= 60000
          ? 'veraltet' : eintrag.status };
      });
      const daten = {
        '/api/fahrzeuge': enthalteneFahrzeuge,
        '/api/status': {
          ...zustand.status, serverzeit: new Date(jetzt).toISOString(),
          anzeigezeitraum_sekunden: zeitraum
        },
        '/api/bahnverkehr': [], '/api/linien': zustand.linien, '/api/haltestellen': []
      };
      assert.ok(Object.hasOwn(daten, adresse.pathname), `Unerwarteter API-Pfad: ${pfad}`);
      const nutzdaten = JSON.parse(JSON.stringify(daten[adresse.pathname]));
      const fehler = zustand.fehler.has(adresse.pathname);
      if (zustand.antwortSperre) await zustand.antwortSperre(adresse);
      return {
        ok: !fehler, status: fehler ? 503 : 200,
        json: async () => {
          assert.ok(!fehler, 'Fehlerantwort darf nicht als Nutzdaten gelesen werden');
          return nutzdaten;
        }
      };
    }
  });
  zustand.elemente = elemente;
  zustand.kontext = kontext;
  zustand.dokument = dokument;
  zustand.ausführen = ausdruck => vm.runInContext(ausdruck, kontext);
  zustand.verstreichen = millisekunden => {
    zustand.zeit += millisekunden;
    zustand.monoton += millisekunden;
  };
  zustand.frame = millisekunden => {
    zustand.verstreichen(millisekunden);
    const rahmen = [...zustand.animationsrahmen.entries()];
    for (const [kennung, funktion] of rahmen) {
      if (!zustand.animationsrahmen.delete(kennung)) continue;
      funktion(zustand.monoton);
    }
  };
  zustand.bewegungReduzieren = aktiv => {
    bewegungspräferenz.matches = aktiv;
    bewegungspräferenz.ereignisse.change?.({ matches: aktiv });
  };
  zustand.zeitraumWählen = async index => {
    const regler = elemente.get('zeitraumregler');
    regler.value = String(index);
    regler.ereignisse.input();
    await new Promise(setImmediate);
  };
  vm.runInContext(skript, kontext);
  await new Promise(setImmediate);
  return zustand;
}

function datentakt(prüfung) {
  return prüfung.intervalle.find(eintrag => eintrag.funktion === prüfung.ausführen('aktualisiereSichtbareSeite'));
}

function alterstakt(prüfung) {
  return prüfung.intervalle.find(eintrag => eintrag.funktion === prüfung.ausführen('aktualisierePositionsalter'));
}

function senden(prüfung, art, daten, strom = prüfung.ströme.at(-1)) {
  strom.sende(art, { status: { ...prüfung.status,
    serverzeit: new Date(startzeit + prüfung.monoton).toISOString() }, ...daten });
}

function sendeBestand(prüfung, fahrzeuge = prüfung.fahrzeuge) {
  senden(prüfung, 'bestand', { fahrzeuge, linien: prüfung.linien });
}

async function gemischteVerkehrsmittel() {
  const prüfung = await umgebung([
    fahrzeug({ id: 'tram-107' }),
    fahrzeug({ id: 'bus-140', linie: '140', verkehrsmittel: 'Bus' }),
    fahrzeug({ id: 'bus-ne11', linie: 'NE11', verkehrsmittel: 'Bus' }),
    fahrzeug({ id: 'ubahn-u11', linie: 'U11', verkehrsmittel: 'U-Bahn' })
  ]);
  prüfung.linien = [
    { linie: '107', verkehrsmittel: 'Straßenbahn' },
    { linie: '140', verkehrsmittel: 'Bus' },
    { linie: 'NE11', verkehrsmittel: 'Bus' },
    { linie: 'U11', verkehrsmittel: 'U-Bahn' }
  ];
  await prüfung.ausführen('ladeLinien()');
  return prüfung;
}

function wählbareLinien(prüfung) {
  return prüfung.elemente.get('linienfilter').options
    .map(option => option.value).filter(wert => typeof wert === 'string' && wert !== '').sort();
}

function sichtbareFahrzeugkennungen(prüfung) {
  return prüfung.elemente.get('fahrzeugliste').children
    .map(eintrag => eintrag.dataset.fahrzeugId).filter(Boolean).sort();
}

function listenreihenfolge(prüfung) {
  return prüfung.elemente.get('fahrzeugliste').children
    .map(eintrag => eintrag.dataset.fahrzeugId).filter(Boolean);
}

function sortiereNach(prüfung, kriterium) {
  const auswahl = prüfung.elemente.get('fahrzeugsortierung');
  auswahl.value = kriterium;
  auswahl.ereignisse.change();
}

function kehreSortierungUm(prüfung) {
  prüfung.elemente.get('sortierrichtung').ereignisse.click();
}

test('Fahrzeugdetails zeigen Linie, Ziel und Auslastung sowie das Empfangsalter im Popup', async () => {
  const prüfung = await umgebung([fahrzeug({ ziel: '<script>falsch</script>', verspaetung_s: 120 })]);
  assert.equal(prüfung.marker.length, 1);
  const marker = prüfung.marker[0];
  const listeninhalt = prüfung.elemente.get('fahrzeugliste').children[0].innerHTML;
  for (const inhalt of [marker.popup, listeninhalt]) {
    const text = textAusMarkup(inhalt);
    assert.match(text, /Linie 107/);
    assert.match(text, /Ziel: &lt;script&gt;falsch&lt;\/script&gt;/);
    assert.match(text, /Auslastung: Leer/);
    assert.doesNotMatch(inhalt, /Fahrzeug:|1234567890123456789|Empfangen|Abweichung|Straßenbahn|ZÄPP|Kurs|GPS|geschätzt|Nächster Halt|<script>/);
  }
  assert.match(marker.popup, /class="empfangsalter" data-empfangen="2026-10-25T12:00:00\.000Z"/);
  assert.match(marker.popup, /Letzter Empfang: vor 0 Sekunden/);
  assert.doesNotMatch(listeninhalt, /Letzter Empfang|empfangsalter/);
  assert.doesNotMatch(marker.optionen.icon.html, /mit-richtung/);
  assert.equal(prüfung.elemente.get('verbindungsstatus').textContent, 'Verbunden');
  assert.equal(prüfung.elemente.get('anzahl').textContent, '1');
  assert.ok(prüfung.anfragen.every(anfrage => anfrage.optionen.cache === 'no-store'));
});

test('Empfangsalter verwendet volle Sekunden, Minuten und Stunden mit passenden Einheiten', async () => {
  const prüfung = await umgebung([], 5 * 60 * 60 * 1000);
  const fälle = [
    [0, 'vor 0 Sekunden'], [1, 'vor 1 Sekunde'], [59, 'vor 59 Sekunden'],
    [60, 'vor 1 Minute'], [119, 'vor 1 Minute'], [120, 'vor 2 Minuten'],
    [3599, 'vor 59 Minuten'], [3600, 'vor 1 Stunde'],
    [3900, 'vor 1 Stunde 5 Minuten'], [7260, 'vor 2 Stunden 1 Minute'],
    [-1, 'vor 0 Sekunden']
  ];
  for (const [sekunden, erwartet] of fälle) {
    const empfangen = new Date(startzeit - sekunden * 1000).toISOString();
    assert.equal(prüfung.ausführen(`empfangsalterText(${JSON.stringify(empfangen)})`), erwartet);
  }
  for (const ungültig of [null, '', 'keine Zeit']) {
    assert.equal(prüfung.ausführen(`empfangsalterText(${JSON.stringify(ungültig)})`), 'unbekannt');
  }
});

test('Das offene Popup zählt ohne neuen Abruf weiter und zeigt beim Öffnen das aktuelle Alter', async () => {
  const prüfung = await umgebung([fahrzeug()], 5 * 60 * 60 * 1000);
  await prüfung.zeitraumWählen(5);
  const marker = prüfung.marker[0];
  marker.offen = true;
  const alter = element();
  alter.dataset.empfangen = new Date(startzeit).toISOString();
  prüfung.empfangsalterElemente.push(alter);
  const vorherigeAnfragen = prüfung.anfragen.length;
  const popupBindungenVorher = marker.popupBindungen;
  const tick = alterstakt(prüfung).funktion;

  prüfung.verstreichen(59000);
  tick();
  assert.equal(alter.textContent, 'Letzter Empfang: vor 59 Sekunden');
  prüfung.verstreichen(1000);
  tick();
  assert.equal(alter.textContent, 'Letzter Empfang: vor 1 Minute');
  prüfung.verstreichen(3539000);
  tick();
  assert.equal(alter.textContent, 'Letzter Empfang: vor 59 Minuten');
  prüfung.verstreichen(1000);
  tick();
  assert.equal(alter.textContent, 'Letzter Empfang: vor 1 Stunde');
  prüfung.verstreichen(300000);
  prüfung.kartenEreignisse.popupopen();
  assert.equal(alter.textContent, 'Letzter Empfang: vor 1 Stunde 5 Minuten');
  assert.equal(marker.offen, true);
  assert.equal(marker.popupBindungen, popupBindungenVorher, 'Der Tick darf das Popup nicht neu binden');
  assert.equal(prüfung.anfragen.length, vorherigeAnfragen);
});

test('Auslastung zeigt gelieferte Stufen, mehrere Werte und unbekannte Angaben in beiden Ansichten', async () => {
  const fälle = [
    [['HALF'], 'Halb voll'], [['FULL'], 'Voll'], [['UNKNOWN'], 'Unbekannt'],
    [[], 'Unbekannt'], [undefined, 'Unbekannt'], [null, 'Unbekannt'],
    ['EMPTY', 'Unbekannt'], [['<script>falsch</script>'], 'Unbekannt'],
    [['EMPTY', 'HALF', 'FULL', 'UNKNOWN'], 'Leer / Halb voll / Voll / Unbekannt']
  ];
  for (const [auslastungen, erwartet] of fälle) {
    const prüfung = await umgebung([fahrzeug({ auslastungen })]);
    for (const inhalt of [prüfung.marker[0].popup, prüfung.elemente.get('fahrzeugliste').children[0].innerHTML]) {
      assert.ok(textAusMarkup(inhalt).includes(`Auslastung: ${erwartet}`));
      assert.doesNotMatch(inhalt, /<script>|%/);
    }
  }
});

test('Auslastungs-, Positions- und Linienänderungen erhalten denselben Marker und das offene Popup', async () => {
  const prüfung = await umgebung();
  const marker = prüfung.marker[0];
  marker.offen = true;
  assert.match(marker.optionen.icon.html, /data-auslastung="EMPTY"/);
  prüfung.fahrzeuge = [fahrzeug({ auslastungen: ['FULL'] })];
  await prüfung.ausführen('aktualisieren()');
  assert.equal(prüfung.marker.length, 1);
  assert.equal(prüfung.ebenen[0].marker.has(marker), true);
  assert.deepEqual(Array.from(marker.punkt), [51.45, 7.01]);
  assert.equal(marker.offen, true);
  assert.match(textAusMarkup(marker.popup), /Linie 107/);
  assert.match(marker.popup, /Auslastung: Voll/);
  assert.match(marker.optionen.icon.html, /data-auslastung="FULL"/);
  assert.equal(marker.iconWechsel, 1);
  await prüfung.ausführen('aktualisieren()');
  assert.equal(marker.iconWechsel, 1, 'Unveränderte Auslastung darf keinen weiteren Iconwechsel auslösen');
  prüfung.fahrzeuge = [fahrzeug({ lat: 51.46, lon: 7.02, linie: '108', richtung: 90 })];
  await prüfung.ausführen('aktualisieren()');
  assert.equal(prüfung.marker.length, 1);
  assert.deepEqual(Array.from(marker.punkt), [51.46, 7.02]);
  assert.equal(marker.offen, true);
  assert.match(textAusMarkup(marker.popup), /Linie 108/);
  assert.equal(marker.iconWechsel, 2);
  assert.match(marker.optionen.icon.html, /mit-richtung/);
  assert.equal(prüfung.ebenen[0].geleert, 0);
});

test('Fahrzeugauswahl zentriert den richtigen Marker mit der neuesten Position und öffnet sein Popup', async () => {
  const zweites = fahrzeug({ id: 'zweites-fahrzeug', linie: 'NE11', lat: 51.48, lon: 7.04 });
  const prüfung = await umgebung([fahrzeug(), zweites]);
  prüfung.mobil = true;
  const liste = prüfung.elemente.get('fahrzeugliste');
  const schaltfläche = liste.children.find(eintrag => eintrag.dataset.fahrzeugId === zweites.id);
  const marker = prüfung.marker[1];
  assert.equal(schaltfläche.tagName, 'BUTTON');
  assert.equal(schaltfläche.type, 'button');
  assert.match(schaltfläche.getAttribute('aria-label'), /Linie NE11, Ziel: Essen Hbf.*Auf Karte anzeigen/);

  prüfung.aktionen = [];
  schaltfläche.ereignisse.click();
  assert.deepEqual(prüfung.aktionen.map(aktion => aktion.art), ['liste', 'zentrieren', 'verschieben', 'popup']);
  assert.equal(prüfung.aktionen[0].offen, false, 'Die mobile Liste muss vor dem Zentrieren einklappen');
  assert.deepEqual(prüfung.aktionen[1].punkt, [51.48, 7.04]);
  assert.equal(prüfung.aktionen[1].zoom, 15);
  assert.equal(prüfung.aktionen[3].marker, marker);
  assert.equal(marker.offen, true);
  assert.equal(prüfung.marker[0].offen, false);
  assert.equal(schaltfläche.getAttribute('aria-pressed'), 'true');
  assert.equal(liste.children[0].getAttribute('aria-pressed'), 'false');

  prüfung.verstreichen(5000);
  prüfung.fahrzeuge = [fahrzeug(), { ...zweites, lat: 51.49, lon: 7.05, ziel: 'Neues Ziel' }];
  await prüfung.ausführen('aktualisieren()');
  prüfung.zoom = 17;
  prüfung.aktionen = [];
  schaltfläche.ereignisse.click();
  const zentrierung = prüfung.aktionen.find(aktion => aktion.art === 'zentrieren');
  assert.deepEqual(zentrierung.punkt, [51.49, 7.05], 'Der Klick darf keine alte Position aus der ersten Antwort verwenden');
  assert.equal(zentrierung.zoom, 17, 'Eine bereits größere Zoomstufe bleibt erhalten');
  assert.equal(prüfung.aktionen.at(-1).marker, marker);
  assert.match(textAusMarkup(marker.popup), /Neues Ziel/);
});

test('Ein direkter Marker-Klick klappt die mobile Liste ein, damit sie das Popup nicht verdeckt', async () => {
  const prüfung = await umgebung();
  const marker = prüfung.marker[0];
  const eintrag = prüfung.elemente.get('fahrzeugliste').children[0];
  prüfung.mobil = true;
  marker.offen = true; // Leaflet öffnet das gebundene Popup vor dem eigenen Klick-Handler.
  prüfung.aktionen = [];
  marker.ereignisse.click();
  assert.deepEqual(prüfung.aktionen, [{ art: 'liste', offen: false }]);
  assert.equal(marker.offen, true);
  assert.equal(eintrag.getAttribute('aria-pressed'), 'true');

  prüfung.mobil = false;
  prüfung.aktionen = [];
  marker.ereignisse.click();
  assert.deepEqual(prüfung.aktionen, [], 'Die Desktop-Seitenleiste und die Kartenposition bleiben erhalten');
  assert.equal(marker.offen, true);
});

test('Ein ausgewähltes Fahrzeug mit offenem Popup wird bei neuer Position mit unverändertem Zoom nachgeführt', async () => {
  for (const [mobil, zoom] of [[false, 11], [true, 17]]) {
    const prüfung = await umgebung();
    prüfung.mobil = mobil;
    const marker = prüfung.marker[0];
    prüfung.elemente.get('fahrzeugliste').children[0].ereignisse.click();
    prüfung.zoom = zoom;
    const popupBindungen = marker.popupBindungen;
    // Erst ändert sich nur die Breite, danach nur die Länge.
    for (const [lat, lon] of [[51.46, 7.01], [51.46, 7.02]]) {
      prüfung.verstreichen(5000);
      prüfung.fahrzeuge = [fahrzeug({ lat, lon })];
      prüfung.aktionen = [];
      await prüfung.ausführen('aktualisieren()');
      assert.deepEqual(prüfung.aktionen.map(aktion => aktion.art), mobil ? ['zentrieren', 'verschieben'] : ['zentrieren']);
      assert.deepEqual(prüfung.aktionen[0].punkt, [lat, lon]);
      assert.equal(prüfung.aktionen[0].zoom, zoom, 'Die Nachführung darf auch eine manuell kleinere Zoomstufe nicht ändern');
      if (mobil) assert.deepEqual(prüfung.aktionen[1].versatz, [0, 64]);
      assert.equal(prüfung.marker[0], marker);
      assert.equal(marker.isPopupOpen(), true);
      assert.equal(marker.popupBindungen, popupBindungen, 'Ein offenes Popup wird beim Nachführen nicht neu gebunden');
    }
  }
});

test('Unveränderter Standort und reine Zeit- oder Auslastungsupdates bewegen die Karte nicht', async () => {
  const prüfung = await umgebung();
  prüfung.mobil = true;
  prüfung.elemente.get('fahrzeugliste').children[0].ereignisse.click();
  const abfragen = datentakt(prüfung).funktion;
  for (const änderung of [
    {},
    { empfangen_um: new Date(startzeit + 5000).toISOString() },
    { auslastungen: ['FULL'] }
  ]) {
    prüfung.verstreichen(5000);
    prüfung.fahrzeuge = [fahrzeug(änderung)];
    prüfung.aktionen = [];
    await abfragen();
    assert.deepEqual(prüfung.aktionen, [], 'Ein neues Polling-Ergebnis allein darf nicht neu zentrieren');
    assert.equal(prüfung.marker[0].isPopupOpen(), true);
  }
  assert.match(prüfung.marker[0].popup, /Auslastung: Voll/);
});

test('Schließen des Popups stoppt die Nachführung und ein erneuter Marker-Klick aktiviert sie wieder', async () => {
  const prüfung = await umgebung();
  const marker = prüfung.marker[0];
  marker.openPopup();
  marker.ereignisse.click();
  prüfung.zoom = 14;
  marker.closePopup();
  prüfung.fahrzeuge = [fahrzeug({ lat: 51.46, lon: 7.02 })];
  prüfung.aktionen = [];
  await prüfung.ausführen('aktualisieren()');
  assert.deepEqual(prüfung.aktionen, []);
  assert.equal(marker.isPopupOpen(), false);
  assert.deepEqual(Array.from(marker.punkt), [51.46, 7.02], 'Der Marker selbst muss trotz geschlossenem Popup aktuell bleiben');

  marker.openPopup();
  marker.ereignisse.click();
  prüfung.fahrzeuge = [fahrzeug({ lat: 51.47, lon: 7.03 })];
  prüfung.aktionen = [];
  await prüfung.ausführen('aktualisieren()');
  assert.deepEqual(prüfung.aktionen.map(aktion => aktion.art), ['zentrieren']);
  assert.deepEqual(prüfung.aktionen[0].punkt, [51.47, 7.03]);
  assert.equal(prüfung.aktionen[0].zoom, 14);
  assert.equal(marker.isPopupOpen(), true);
});

test('Die Nachführung reagiert ausschließlich auf das ausgewählte Fahrzeug und folgt nach einem Wechsel dem neuen', async () => {
  const erstes = fahrzeug({ id: 'erstes', linie: '107' });
  const zweites = fahrzeug({ id: 'zweites', linie: '108', lat: 51.48, lon: 7.04 });
  const prüfung = await umgebung([erstes, zweites]);
  prüfung.elemente.get('fahrzeugliste').children[0].ereignisse.click();
  prüfung.fahrzeuge = [erstes, { ...zweites, lat: 51.49, lon: 7.05 }];
  prüfung.aktionen = [];
  await prüfung.ausführen('aktualisieren()');
  assert.deepEqual(prüfung.aktionen, [], 'Die Bewegung eines anderen Fahrzeugs darf die Kartenposition nicht verändern');

  prüfung.elemente.get('fahrzeugliste').children[1].ereignisse.click();
  prüfung.fahrzeuge = [{ ...erstes, lat: 51.46, lon: 7.02 }, { ...zweites, lat: 51.50, lon: 7.06 }];
  prüfung.aktionen = [];
  await prüfung.ausführen('aktualisieren()');
  assert.deepEqual(prüfung.aktionen.map(aktion => aktion.art), ['zentrieren']);
  assert.deepEqual(prüfung.aktionen[0].punkt, [51.50, 7.06]);
  assert.equal(prüfung.marker[0].isPopupOpen(), false);
  assert.equal(prüfung.marker[1].isPopupOpen(), true);
});

test('Gefilterte, abgelaufene oder entfernte Fahrzeuge beenden die Nachführung und werden später nicht automatisch wieder ausgewählt', async () => {
  for (const fall of ['gefiltert', 'abgelaufen', 'entfernt']) {
    const erstes = fahrzeug({ id: 'erstes', linie: '107' });
    const zweites = fahrzeug({ id: 'zweites', linie: '108', lat: 51.48, lon: 7.04 });
    const prüfung = await umgebung([erstes, zweites]);
    const marker = prüfung.marker[0];
    prüfung.elemente.get('fahrzeugliste').children[0].ereignisse.click();
    prüfung.aktionen = [];
    if (fall === 'gefiltert') {
      const filter = prüfung.elemente.get('linienfilter');
      filter.value = '108';
      filter.ereignisse.change();
      prüfung.fahrzeuge = [{ ...erstes, lat: 51.46, lon: 7.02 }, zweites];
    } else if (fall === 'abgelaufen') {
      prüfung.verstreichen(60001);
      prüfung.fahrzeuge = [{ ...erstes, lat: 51.46, lon: 7.02 }, {
        ...zweites, empfangen_um: new Date(startzeit + prüfung.monoton).toISOString()
      }];
    } else {
      prüfung.fahrzeuge = [zweites];
    }
    await prüfung.ausführen('aktualisieren()');
    assert.deepEqual(prüfung.aktionen, [], `${fall}: Keine Nachführung eines nicht mehr sichtbaren Fahrzeugs`);
    assert.equal(prüfung.ebenen[0].marker.has(marker), false);
    assert.equal(marker.isPopupOpen(), false);

    const filter = prüfung.elemente.get('linienfilter');
    filter.value = '';
    filter.ereignisse.change();
    prüfung.fahrzeuge = [{ ...erstes, lat: 51.47, lon: 7.03,
      empfangen_um: new Date(startzeit + prüfung.monoton).toISOString() }, {
      ...zweites, empfangen_um: new Date(startzeit + prüfung.monoton).toISOString()
    }];
    prüfung.aktionen = [];
    await prüfung.ausführen('aktualisieren()');
    assert.deepEqual(prüfung.aktionen, [], `${fall}: Wiedererscheinende Fahrzeuge benötigen eine neue Auswahl`);
    const wiederDa = prüfung.elemente.get('fahrzeugliste').children.find(eintrag => eintrag.dataset.fahrzeugId === erstes.id);
    assert.equal(wiederDa.getAttribute('aria-pressed'), 'false');
  }
});

test('Fahrzeugschaltflächen und Tastaturfokus bleiben bei Polling und geänderter Listenreihenfolge erhalten', async () => {
  const erstes = fahrzeug({ id: 'erstes-fahrzeug' });
  const zweites = fahrzeug({ id: 'zweites-fahrzeug', linie: '108' });
  const prüfung = await umgebung([erstes, zweites]);
  const liste = prüfung.elemente.get('fahrzeugliste');
  const ersteSchaltfläche = liste.children[0];
  const zweiteSchaltfläche = liste.children[1];
  zweiteSchaltfläche.focus();
  const abfragen = datentakt(prüfung).funktion;

  prüfung.verstreichen(5000);
  prüfung.fahrzeuge = [{ ...zweites, linie: '106', ziel: 'Geändertes Ziel', auslastungen: ['HALF'] }, erstes];
  await abfragen();
  assert.equal(liste.children[0], zweiteSchaltfläche);
  assert.equal(liste.children[1], ersteSchaltfläche);
  assert.equal(prüfung.dokument.activeElement, zweiteSchaltfläche, 'Verschieben darf den Tastaturfokus nicht verlieren');
  assert.match(zweiteSchaltfläche.getAttribute('aria-label'), /Geändertes Ziel, Auslastung: Halb voll/);

  prüfung.verstreichen(5000);
  await abfragen();
  assert.equal(liste.children[0], zweiteSchaltfläche);
  assert.equal(prüfung.dokument.activeElement, zweiteSchaltfläche);
  zweiteSchaltfläche.ereignisse.click();
  assert.equal(prüfung.aktionen.at(-1).marker, prüfung.marker[1]);
});

test('Abgelaufene Fahrzeuge lösen weder Kartenbewegung noch Popup oder Fokuswechsel aus', async () => {
  const prüfung = await umgebung();
  const liste = prüfung.elemente.get('fahrzeugliste');
  const schaltfläche = liste.children[0];
  const filter = prüfung.elemente.get('linienfilter');
  filter.focus();
  prüfung.verstreichen(60001);
  prüfung.aktionen = [];
  schaltfläche.ereignisse.click();
  assert.deepEqual(prüfung.aktionen, [], 'Auch vor dem nächsten Bereinigungstakt muss eine alte Position gesperrt sein');
  assert.equal(prüfung.marker[0].offen, false);
  assert.equal(prüfung.dokument.activeElement, filter);

  alterstakt(prüfung).funktion();
  assert.equal(liste.children.includes(schaltfläche), false);
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  schaltfläche.ereignisse.click();
  assert.deepEqual(prüfung.aktionen, []);
  assert.equal(prüfung.dokument.activeElement, filter);
});

test('Serverzeit korrigiert falsche Browseruhr und entfernt Positionen nach 60 Sekunden', async () => {
  const prüfung = await umgebung([fahrzeug()], 5 * 60 * 60 * 1000);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  prüfung.verstreichen(59000);
  prüfung.ausführen('entferneVeralteteFahrzeuge()');
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  prüfung.verstreichen(1001);
  alterstakt(prüfung).funktion();
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  assert.equal(prüfung.elemente.get('anzahl').textContent, '0');
  assert.equal(prüfung.elemente.get('gesamtanzahl').textContent, '0');
});

test('HTTP-Fehler zeigen einen Ausfall und lassen alte Positionen zuverlässig ablaufen', async () => {
  const prüfung = await umgebung();
  prüfung.fehler.add('/api/fahrzeuge');
  await prüfung.ausführen('aktualisieren()');
  assert.equal(prüfung.elemente.get('verbindungsstatus').textContent, 'Abruf unterbrochen');
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  prüfung.verstreichen(61000);
  await prüfung.ausführen('aktualisieren()');
  assert.equal(prüfung.ebenen[0].marker.size, 0);
});

test('Alte, unvollständige und fremde Meldungen werden nicht als aktuelle ZÄPP-Fahrzeuge gezeichnet', async () => {
  const prüfung = await umgebung([
    fahrzeug(), fahrzeug({ id: 'alt', status: 'veraltet' }),
    fahrzeug({ id: 'zu-alt', empfangen_um: new Date(startzeit - 61000).toISOString() }),
    fahrzeug({ id: 'zukunft', empfangen_um: new Date(startzeit + 60000).toISOString() }),
    fahrzeug({ id: 'ohne-zeit', empfangen_um: null }),
    fahrzeug({ id: 'ohne-position', lat: null }),
    fahrzeug({ id: 'falsche-position', lon: 181 }),
    fahrzeug({ id: 'schätzung', quelle: 'geschaetzt' }), null
  ]);
  assert.equal(prüfung.marker.length, 1);
  assert.equal(prüfung.elemente.get('gesamtanzahl').textContent, '1');
});

test('Rückkehr zu einem pausierten Tab entfernt abgelaufene Marker vor dem neuen Abruf', async () => {
  const prüfung = await umgebung();
  prüfung.verstreichen(61000);
  prüfung.kontext.fetch = () => new Promise(() => {});
  prüfung.dokumentEreignisse.visibilitychange();
  assert.equal(prüfung.ebenen[0].marker.size, 0);
});

test('Ein zurückgestelltes Systemdatum verlängert die Sichtbarkeit nicht', async () => {
  const prüfung = await umgebung();
  prüfung.verstreichen(61000);
  prüfung.zeit -= 3600000;
  prüfung.ausführen('entferneVeralteteFahrzeuge()');
  assert.equal(prüfung.ebenen[0].marker.size, 0);
});

test('Linienfilter bleibt bei vorübergehend fehlender Linie und Fehler des Linienabrufs erhalten', async () => {
  const prüfung = await umgebung();
  const filter = prüfung.elemente.get('linienfilter');
  filter.value = '107';
  prüfung.linien = [];
  await prüfung.ausführen('ladeLinien()');
  assert.equal(filter.value, '107');
  assert.match(filter.options[1].textContent, /107.*aktuell ohne Fahrzeuge/);
  prüfung.fehler.add('/api/linien');
  prüfung.ausführen('letzteLinienAktualisierung = 0');
  await prüfung.ausführen('aktualisieren()');
  assert.equal(filter.value, '107');
  assert.equal(prüfung.elemente.get('verbindungsstatus').textContent, 'Verbunden');
});

test('Wechsel von einer Straßenbahnlinie zu Bus entfernt die unpassende Linie und zeigt ausschließlich Busse', async () => {
  const prüfung = await gemischteVerkehrsmittel();
  const linie = prüfung.elemente.get('linienfilter');
  const art = prüfung.elemente.get('verkehrsmittelfilter');
  linie.value = '107';
  linie.ereignisse.change();
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), ['tram-107']);

  art.value = 'Bus';
  art.ereignisse.change();
  assert.equal(linie.value, '', 'Eine Straßenbahnlinie darf den Busfilter nicht leeren');
  assert.deepEqual(wählbareLinien(prüfung), ['140', 'NE11']);
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), ['bus-140', 'bus-ne11']);
  assert.equal(prüfung.ebenen[0].marker.size, 2);
  for (const marker of prüfung.ebenen[0].marker) {
    assert.match(marker.optionen.title, /^Linie (140|NE11) nach /);
  }
  assert.equal(prüfung.elemente.get('anzahl').textContent, '2');
});

test('Eine zum Verkehrsmittel passende gewählte Linie bleibt beim Wechsel erhalten', async () => {
  const prüfung = await gemischteVerkehrsmittel();
  const linie = prüfung.elemente.get('linienfilter');
  const art = prüfung.elemente.get('verkehrsmittelfilter');
  linie.value = '140';
  linie.ereignisse.change();
  art.value = 'Bus';
  art.ereignisse.change();
  assert.equal(linie.value, '140');
  assert.deepEqual(wählbareLinien(prüfung), ['140', 'NE11']);
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), ['bus-140']);
  assert.equal(prüfung.ebenen[0].marker.size, 1);

  art.value = '';
  art.ereignisse.change();
  assert.equal(linie.value, '140', 'Alle Verkehrsmittel schließt die gewählte Buslinie weiterhin ein');
  assert.deepEqual(wählbareLinien(prüfung), ['107', '140', 'NE11', 'U11']);
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), ['bus-140']);
});

test('Alle Verkehrsmittel stellt die vollständige Linienauswahl und Fahrzeuganzeige unmittelbar wieder her', async () => {
  const prüfung = await gemischteVerkehrsmittel();
  const art = prüfung.elemente.get('verkehrsmittelfilter');
  const anfragenVorher = prüfung.anfragen.length;
  art.value = 'Bus';
  art.ereignisse.change();
  assert.deepEqual(wählbareLinien(prüfung), ['140', 'NE11']);
  art.value = '';
  art.ereignisse.change();
  assert.deepEqual(wählbareLinien(prüfung), ['107', '140', 'NE11', 'U11']);
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), ['bus-140', 'bus-ne11', 'tram-107', 'ubahn-u11']);
  assert.equal(prüfung.ebenen[0].marker.size, 4);
  assert.equal(prüfung.anfragen.length, anfragenVorher, 'Vorhandene Filterdaten müssen ohne neuen Abruf nutzbar sein');
});

test('Eine verspätete Linienantwort berücksichtigt das inzwischen gewählte Verkehrsmittel', async () => {
  const prüfung = await gemischteVerkehrsmittel();
  const linie = prüfung.elemente.get('linienfilter');
  const art = prüfung.elemente.get('verkehrsmittelfilter');
  art.value = 'Straßenbahn';
  art.ereignisse.change();
  linie.value = '107';
  linie.ereignisse.change();
  prüfung.linien.push({ linie: '108', verkehrsmittel: 'Straßenbahn' });
  let freigeben;
  prüfung.antwortSperre = adresse => adresse.pathname === '/api/linien'
    ? new Promise(fertig => { freigeben = fertig; }) : undefined;
  const ausstehendeAntwort = prüfung.ausführen('ladeLinien()');
  await new Promise(setImmediate);
  assert.equal(typeof freigeben, 'function');

  art.value = 'Bus';
  art.ereignisse.change();
  assert.deepEqual(wählbareLinien(prüfung), ['140', 'NE11']);
  freigeben();
  await ausstehendeAntwort;
  assert.equal(art.value, 'Bus');
  assert.equal(linie.value, '');
  assert.deepEqual(wählbareLinien(prüfung), ['140', 'NE11'], 'Weder bekannte noch neue Straßenbahnlinien dürfen zurückkehren');
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), ['bus-140', 'bus-ne11']);
});

test('Eine kurzzeitig fehlende gewählte Linie bleibt bei derselben Verkehrsart erhalten', async () => {
  const prüfung = await gemischteVerkehrsmittel();
  const linie = prüfung.elemente.get('linienfilter');
  const art = prüfung.elemente.get('verkehrsmittelfilter');
  art.value = 'Bus';
  art.ereignisse.change();
  linie.value = '140';
  linie.ereignisse.change();
  prüfung.fahrzeuge = prüfung.fahrzeuge.filter(eintrag => eintrag.id !== 'bus-140');
  await prüfung.ausführen('aktualisieren()');
  prüfung.linien = prüfung.linien.filter(eintrag => eintrag.linie !== '140');
  await prüfung.ausführen('ladeLinien()');
  assert.equal(linie.value, '140');
  assert.deepEqual(wählbareLinien(prüfung), ['140', 'NE11']);
  assert.match(linie.options.find(option => option.value === '140').textContent, /aktuell ohne Fahrzeuge/);
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), []);
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  art.value = 'Straßenbahn';
  art.ereignisse.change();
  assert.equal(linie.value, '');
  assert.deepEqual(wählbareLinien(prüfung), ['107']);
  assert.deepEqual(sichtbareFahrzeugkennungen(prüfung), ['tram-107']);
});

test('Zeitraum startet mit 60 Sekunden und überträgt jede Reglerstufe an alle Fahrzeug-APIs', async () => {
  const prüfung = await umgebung();
  const regler = prüfung.elemente.get('zeitraumregler');
  assert.equal(regler.value, '0');
  assert.match(prüfung.elemente.get('zeitraumwert').textContent, /60 Sekunden/);
  assert.match(regler.getAttribute('aria-valuetext'), /60 Sekunden/);
  const stufen = [60, 120, 300, 1800, 3600, 21600];
  for (let index = 0; index < stufen.length; index++) {
    const vorher = index === 0 ? 0 : prüfung.anfragen.length;
    if (index > 0) await prüfung.zeitraumWählen(index);
    for (const pfad of ['/api/fahrzeuge', '/api/status', '/api/linien']) {
      assert.ok(prüfung.anfragen.slice(vorher).some(anfrage => {
        const adresse = new URL(anfrage.pfad, 'https://pruefung.invalid');
        return adresse.pathname === pfad
          && Number(adresse.searchParams.get('zeitraum')) === stufen[index];
      }), `${pfad} muss für die Reglerstufe ${stufen[index]} angefordert werden`);
    }
  }
  assert.match(prüfung.elemente.get('zeitraumwert').textContent, /6 Stunden/);
  const neuGeöffnet = await umgebung();
  assert.equal(neuGeöffnet.elemente.get('zeitraumregler').value, '0');
  assert.match(neuGeöffnet.elemente.get('zeitraumwert').textContent, /60 Sekunden/);
});

test('Größere Zeiträume laden ältere Positionen nach und die Rückkehr auf 60 Sekunden entfernt sie sofort', async () => {
  const alterInSekunden = [0, 90, 240, 1799, 3599, 21599, 21600];
  const prüfung = await umgebung(alterInSekunden.map(alter => fahrzeug({
    id: `fahrzeug-${alter}`,
    empfangen_um: new Date(startzeit - alter * 1000).toISOString()
  })));
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  prüfung.elemente.get('linienfilter').value = '107';
  for (let index = 1; index <= 5; index++) {
    await prüfung.zeitraumWählen(index);
    assert.equal(prüfung.ebenen[0].marker.size, index + 1);
    assert.equal(prüfung.elemente.get('linienfilter').value, '107');
  }
  const marker = [...prüfung.ebenen[0].marker];
  assert.equal(marker.filter(eintrag => /class="fahrzeug-symbol[^\"]*ältere-position/.test(eintrag.optionen.icon.html)).length, 5);
  prüfung.kontext.fetch = () => new Promise(() => {});
  await prüfung.zeitraumWählen(0);
  assert.equal(prüfung.ebenen[0].marker.size, 1, 'Der kleinere Zeitraum muss auch ohne Serverantwort sofort gelten');
  assert.equal(prüfung.elemente.get('anzahl').textContent, '1');
  assert.doesNotMatch([...prüfung.ebenen[0].marker][0].optionen.icon.html, /ältere-position/);
});

test('Marker wechseln ohne neuen Abruf nach 60 Sekunden zur älteren Position und verschwinden an der gewählten Grenze', async () => {
  const prüfung = await umgebung([fahrzeug({ empfangen_um: new Date(startzeit - 59000).toISOString() })]);
  await prüfung.zeitraumWählen(1);
  const marker = [...prüfung.ebenen[0].marker][0];
  const vorherigeAnfragen = prüfung.anfragen.length;
  assert.doesNotMatch(marker.optionen.icon.html, /ältere-position/);
  prüfung.verstreichen(1000);
  alterstakt(prüfung).funktion();
  assert.equal(prüfung.ebenen[0].marker.has(marker), true);
  assert.match(marker.optionen.icon.html, /class="fahrzeug-symbol[^\"]*ältere-position/);
  assert.equal(marker.iconWechsel, 1);
  prüfung.verstreichen(59000);
  alterstakt(prüfung).funktion();
  assert.equal(prüfung.ebenen[0].marker.has(marker), true);
  prüfung.verstreichen(1000);
  alterstakt(prüfung).funktion();
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  assert.equal(prüfung.anfragen.length, vorherigeAnfragen, 'Altersgrenzen müssen auch ohne weitere API-Antwort wirken');
});

test('Unbestätigte Positionen erscheinen nur im erweiterten Zeitraum und bleiben als älter markiert', async () => {
  const prüfung = await umgebung([fahrzeug({ status: 'veraltet' })]);
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  await prüfung.zeitraumWählen(1);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  assert.match([...prüfung.ebenen[0].marker][0].optionen.icon.html, /class="fahrzeug-symbol[^\"]*ältere-position/);
  await prüfung.zeitraumWählen(0);
  assert.equal(prüfung.ebenen[0].marker.size, 0);
});

test('Verspätete Antworten eines älteren Zeitraums überschreiben weder Auswahl noch neue Fahrzeugdaten', async () => {
  const prüfung = await umgebung();
  const freigaben = [];
  prüfung.fahrzeuge = [fahrzeug({ ziel: 'Alter Zieltext' })];
  prüfung.status.hinweis = 'Alter Hinweis';
  prüfung.antwortSperre = adresse => adresse.searchParams.get('zeitraum') === '120'
    ? new Promise(fertig => freigaben.push(fertig)) : undefined;
  await prüfung.zeitraumWählen(1);
  assert.ok(freigaben.length >= 2, 'Fahrzeug- und Statusantwort der alten Auswahl sind verzögert');
  prüfung.fahrzeuge = [fahrzeug({ ziel: 'Neuer Zieltext' })];
  prüfung.status.hinweis = 'Neuer Hinweis';
  await prüfung.zeitraumWählen(2);
  assert.match([...prüfung.ebenen[0].marker][0].popup, /Neuer Zieltext/);
  for (const freigeben of freigaben) freigeben();
  await new Promise(setImmediate);
  assert.equal(prüfung.elemente.get('zeitraumregler').value, '2');
  assert.match(prüfung.elemente.get('zeitraumwert').textContent, /300 Sekunden|5 Minuten/);
  assert.match([...prüfung.ebenen[0].marker][0].popup, /Neuer Zieltext/);
  assert.doesNotMatch(prüfung.elemente.get('hinweis').textContent, /Alter Hinweis/);
});

test('Verspätete Linienantworten einer alten Auswahl überschreiben den aktuellen Filter nicht', async () => {
  const prüfung = await umgebung();
  const filter = prüfung.elemente.get('linienfilter');
  filter.value = '107';
  prüfung.linien = [{ linie: '107', verkehrsmittel: 'Straßenbahn' }, { linie: '999', verkehrsmittel: 'Bus' }];
  let freigeben;
  prüfung.antwortSperre = adresse => adresse.pathname === '/api/linien'
    && adresse.searchParams.get('zeitraum') === '120'
    ? new Promise(fertig => { freigeben = fertig; }) : undefined;
  await prüfung.zeitraumWählen(1);
  assert.equal(typeof freigeben, 'function', 'Die Linienantwort der alten Auswahl ist verzögert');
  prüfung.linien = [{ linie: '107', verkehrsmittel: 'Straßenbahn' }, { linie: '108', verkehrsmittel: 'Straßenbahn' }];
  await prüfung.zeitraumWählen(2);
  assert.ok(filter.options.some(option => option.value === '108'));
  freigeben();
  await new Promise(setImmediate);
  assert.equal(filter.value, '107');
  assert.ok(filter.options.some(option => option.value === '108'));
  assert.ok(!filter.options.some(option => option.value === '999'));
});

test('Archivierte Positionen bleiben bei 300 Sekunden und kehren nach einem Wechsel auf 60 Sekunden zurück', async () => {
  const prüfung = await umgebung([fahrzeug({
    status: 'veraltet', archiviert: true,
    empfangen_um: new Date(startzeit - 61000).toISOString()
  })]);
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  await prüfung.zeitraumWählen(2);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  assert.match([...prüfung.ebenen[0].marker][0].optionen.icon.html, /ältere-position/);
  await prüfung.zeitraumWählen(0);
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  await prüfung.zeitraumWählen(2);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  prüfung.verstreichen(239000);
  alterstakt(prüfung).funktion();
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  await prüfung.zeitraumWählen(5);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
});

test('Ein gestörter dauerhafter Speicher wird trotz laufendem Liveempfang verständlich angezeigt', async () => {
  const prüfung = await umgebung();
  prüfung.status.speicherfehler = 'SQLite-Fehler mit internem Pfad /geheim/positionen.sqlite3';
  await prüfung.ausführen('aktualisieren()');
  assert.match(prüfung.elemente.get('verbindungsstatus').textContent, /Verbunden · Zwischenspeicher gestört/);
  assert.match(prüfung.elemente.get('hinweis').textContent, /bei einem Neustart verloren/);
  assert.doesNotMatch(prüfung.elemente.get('hinweis').textContent, /SQLite|geheim/);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  await prüfung.zeitraumWählen(2);
  assert.match(prüfung.elemente.get('hinweis').textContent, /Zwischenspeicher ist gestört/);
});

test('Die Gebietsangabe umfasst Essen und Mülheim und übernimmt konfigurierte Gebiete aus der API', async () => {
  const prüfung = await umgebung();
  assert.equal(prüfung.elemente.get('stadtfilter').textContent, 'Essen und Mülheim an der Ruhr');
  prüfung.status.anzeigegebiet = 'Benutzerdefiniertes Gebiet';
  await prüfung.ausführen('aktualisieren()');
  assert.equal(prüfung.elemente.get('stadtfilter').textContent, 'Benutzerdefiniertes Gebiet');
});

test('Linien stehen standardmäßig in natürlicher Reihenfolge und fehlende Linien bleiben auch rückwärts zuletzt', async () => {
  const prüfung = await umgebung(['NE11', '10', 'U11', '', '2', 'NE2'].map((linie, index) =>
    fahrzeug({ id: `fahrzeug-${index}`, linie })));
  assert.deepEqual(listenreihenfolge(prüfung), ['fahrzeug-4', 'fahrzeug-1', 'fahrzeug-5', 'fahrzeug-0', 'fahrzeug-2', 'fahrzeug-3']);
  assert.equal(prüfung.elemente.get('fahrzeugsortierung').value, 'linie');
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'A–Z');
  kehreSortierungUm(prüfung);
  assert.deepEqual(listenreihenfolge(prüfung), ['fahrzeug-2', 'fahrzeug-0', 'fahrzeug-5', 'fahrzeug-1', 'fahrzeug-4', 'fahrzeug-3']);
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'Z–A');
  assert.match(prüfung.elemente.get('sortierrichtung').getAttribute('aria-label'), /Linie: Z–A\. Zu A–Z wechseln/);
});

test('Ziele berücksichtigen deutsche Umlaute und unbekannte Angaben bleiben in beiden Richtungen zuletzt', async () => {
  const prüfung = await umgebung([
    fahrzeug({ id: 'zoll', ziel: 'Zollverein' }),
    fahrzeug({ id: 'unbekannt', ziel: 'Unbekannt' }),
    fahrzeug({ id: 'börbeck', ziel: 'Börbeck' }),
    fahrzeug({ id: 'öhde', ziel: 'Öhde' }),
    fahrzeug({ id: 'äcker', ziel: 'Äcker' })
  ]);
  sortiereNach(prüfung, 'ziel');
  assert.deepEqual(listenreihenfolge(prüfung), ['äcker', 'börbeck', 'öhde', 'zoll', 'unbekannt']);
  kehreSortierungUm(prüfung);
  assert.deepEqual(listenreihenfolge(prüfung), ['zoll', 'öhde', 'börbeck', 'äcker', 'unbekannt']);
});

test('Verkehrsmittel lassen sich unabhängig vom Fahrzeugfilter in beide Richtungen sortieren', async () => {
  const prüfung = await umgebung([
    fahrzeug({ id: 'ubahn', verkehrsmittel: 'U-Bahn' }),
    fahrzeug({ id: 'tram', verkehrsmittel: 'Straßenbahn' }),
    fahrzeug({ id: 'unbekannt', verkehrsmittel: null }),
    fahrzeug({ id: 'bus', verkehrsmittel: 'Bus' })
  ]);
  sortiereNach(prüfung, 'verkehrsmittel');
  assert.deepEqual(listenreihenfolge(prüfung), ['bus', 'tram', 'ubahn', 'unbekannt']);
  kehreSortierungUm(prüfung);
  assert.deepEqual(listenreihenfolge(prüfung), ['ubahn', 'tram', 'bus', 'unbekannt']);
});

test('Die Auslastung sortiert nach der höchsten bekannten Balkenstufe und unbekannte Angaben immer zuletzt', async () => {
  const prüfung = await umgebung([
    fahrzeug({ id: 'voll', auslastungen: ['FULL'] }),
    fahrzeug({ id: 'unbekannt', auslastungen: ['UNKNOWN'] }),
    fahrzeug({ id: 'halb', auslastungen: ['EMPTY', 'HALF', 'UNKNOWN'] }),
    fahrzeug({ id: 'leer', auslastungen: ['UNKNOWN', 'EMPTY'] }),
    fahrzeug({ id: 'fehlend', auslastungen: [] })
  ]);
  sortiereNach(prüfung, 'auslastung');
  assert.deepEqual(listenreihenfolge(prüfung), ['leer', 'halb', 'voll', 'fehlend', 'unbekannt']);
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'Leer zuerst');
  kehreSortierungUm(prüfung);
  assert.deepEqual(listenreihenfolge(prüfung), ['voll', 'halb', 'leer', 'fehlend', 'unbekannt']);
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'Voll zuerst');
});

test('Empfangsreihenfolge beginnt mit den neuesten Positionen und ändert sich bei neuen Meldungen', async () => {
  const prüfung = await umgebung([30, 1, 9].map(sekunden => fahrzeug({
    id: `alter-${sekunden}`, empfangen_um: new Date(startzeit - sekunden * 1000).toISOString()
  })));
  sortiereNach(prüfung, 'empfang');
  assert.deepEqual(listenreihenfolge(prüfung), ['alter-1', 'alter-9', 'alter-30']);
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'Neueste zuerst');
  kehreSortierungUm(prüfung);
  assert.deepEqual(listenreihenfolge(prüfung), ['alter-30', 'alter-9', 'alter-1']);
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'Älteste zuerst');
  prüfung.fahrzeuge[0].empfangen_um = new Date(startzeit).toISOString();
  await prüfung.ausführen('aktualisieren()');
  assert.deepEqual(listenreihenfolge(prüfung), ['alter-9', 'alter-1', 'alter-30']);
  sortiereNach(prüfung, 'linie');
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'A–Z', 'Ein neues Kriterium beginnt in seiner normalen Reihenfolge');
});

test('Gleichstände werden nach Linie, Ziel und Kennung unabhängig von der Lieferreihenfolge aufgelöst', async () => {
  const prüfung = await umgebung([
    fahrzeug({ id: 'b', linie: '10', ziel: 'Bredeney' }),
    fahrzeug({ id: 'a2', linie: '2', ziel: 'Altenessen' }),
    fahrzeug({ id: 'a1', linie: '2', ziel: 'Altenessen' }),
    fahrzeug({ id: 'a0', linie: '2', ziel: 'Bredeney' })
  ]);
  sortiereNach(prüfung, 'auslastung');
  assert.deepEqual(listenreihenfolge(prüfung), ['a1', 'a2', 'a0', 'b']);
  prüfung.fahrzeuge.reverse();
  await prüfung.ausführen('aktualisieren()');
  assert.deepEqual(listenreihenfolge(prüfung), ['a1', 'a2', 'a0', 'b']);
  kehreSortierungUm(prüfung);
  assert.deepEqual(listenreihenfolge(prüfung), ['a1', 'a2', 'a0', 'b']);
});

test('Die Sortierung gilt nach dem Filtern für alle Fahrzeuge vor der Begrenzung auf 80 Listenplätze', async () => {
  const busse = Array.from({ length: 85 }, (_, index) => fahrzeug({
    id: `bus-${index + 2}`, linie: String(index + 2), verkehrsmittel: 'Bus'
  })).reverse();
  const prüfung = await umgebung([
    fahrzeug({ id: 'tram', linie: '1' }),
    fahrzeug({ id: 'veraltet', linie: '0', verkehrsmittel: 'Bus', empfangen_um: new Date(startzeit - 61000).toISOString() }),
    ...busse
  ]);
  const filter = prüfung.elemente.get('verkehrsmittelfilter');
  filter.value = 'Bus';
  filter.ereignisse.change();
  let reihenfolge = listenreihenfolge(prüfung);
  assert.equal(reihenfolge.length, 80);
  assert.equal(reihenfolge[0], 'bus-2');
  assert.equal(reihenfolge.at(-1), 'bus-81');
  assert.equal(prüfung.ebenen[0].marker.size, 85, 'Auch nicht in der Liste gezeigte Fahrzeuge behalten ihren Marker');
  kehreSortierungUm(prüfung);
  reihenfolge = listenreihenfolge(prüfung);
  assert.equal(reihenfolge[0], 'bus-86');
  assert.equal(reihenfolge.at(-1), 'bus-7');
  assert.equal(prüfung.elemente.get('anzahl').textContent, '85');
  assert.match(prüfung.elemente.get('fahrzeugliste').children.at(-1).textContent, /5 weitere Fahrzeuge/);
  const linienfilter = prüfung.elemente.get('linienfilter');
  linienfilter.value = '10';
  linienfilter.ereignisse.change();
  sortiereNach(prüfung, 'empfang');
  assert.deepEqual(listenreihenfolge(prüfung), ['bus-10']);
});

test('Sortierwechsel erhält Auswahl, Tastaturfokus, Marker und Popup ohne Kartenbewegung', async () => {
  const prüfung = await umgebung([
    fahrzeug({ id: 'erstes', linie: '2' }), fahrzeug({ id: 'zweites', linie: '10' })
  ]);
  const schaltfläche = prüfung.elemente.get('fahrzeugliste').children[0];
  schaltfläche.ereignisse.click();
  schaltfläche.focus();
  const marker = prüfung.marker[0];
  marker.setPopupContent = () => assert.fail('Sortieren darf das Popup nicht neu zeichnen');
  marker.setLatLng = () => assert.fail('Sortieren darf die Kartenposition nicht aktualisieren');
  prüfung.aktionen = [];
  kehreSortierungUm(prüfung);
  assert.deepEqual(listenreihenfolge(prüfung), ['zweites', 'erstes']);
  assert.equal(prüfung.elemente.get('fahrzeugliste').children[1], schaltfläche);
  assert.equal(prüfung.dokument.activeElement, schaltfläche);
  assert.equal(schaltfläche.getAttribute('aria-pressed'), 'true');
  assert.equal(marker.isPopupOpen(), true);
  assert.equal(prüfung.marker.length, 2);
  assert.deepEqual(prüfung.aktionen, []);
});

test('Sortierauswahl und Richtung werden gespeichert und beim nächsten Besuch wiederhergestellt', async () => {
  const fahrzeuge = [fahrzeug({ id: 'a', ziel: 'Altenessen' }), fahrzeug({ id: 'b', ziel: 'Bredeney' })];
  const prüfung = await umgebung(fahrzeuge);
  sortiereNach(prüfung, 'ziel');
  kehreSortierungUm(prüfung);
  const gespeichert = prüfung.webspeicher.get('rb-fahrzeugsortierung');
  assert.deepEqual(JSON.parse(gespeichert), { kriterium: 'ziel', richtung: 'ab' });
  const nächsterBesuch = await umgebung(fahrzeuge, 0, { gespeicherteSortierung: gespeichert });
  assert.equal(nächsterBesuch.elemente.get('fahrzeugsortierung').value, 'ziel');
  assert.equal(nächsterBesuch.elemente.get('sortierrichtung-text').textContent, 'Z–A');
  assert.deepEqual(listenreihenfolge(nächsterBesuch), ['b', 'a']);
});

test('Ungültiger oder gesperrter Browserspeicher verhindert weder Start noch Sortierwechsel', async () => {
  const ungültigeWerte = ['kaputtes JSON', 'null', '{}', '[]',
    '{"kriterium":"__proto__","richtung":"auf"}',
    '{"kriterium":["ziel"],"richtung":"ab"}',
    '{"kriterium":"empfang","richtung":"falsch"}',
    '{"kriterium":"nicht-vorhanden","richtung":"auf"}'];
  for (const gespeichert of ungültigeWerte) {
    const prüfung = await umgebung([fahrzeug()], 0, { gespeicherteSortierung: gespeichert });
    assert.equal(prüfung.elemente.get('fahrzeugsortierung').value, 'linie');
    assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'A–Z');
    assert.equal(prüfung.marker.length, 1);
  }
  const prüfung = await umgebung([fahrzeug()], 0, { speicherGesperrt: true });
  sortiereNach(prüfung, 'empfang');
  kehreSortierungUm(prüfung);
  assert.equal(prüfung.elemente.get('sortierrichtung-text').textContent, 'Älteste zuerst');
  assert.equal(prüfung.marker.length, 1);
});

test('Der Sekundentakt übernimmt neue Positionen und zeigt echtes Empfangsalter von null und einer Sekunde', async () => {
  const prüfung = await umgebung();
  assert.equal(datentakt(prüfung).intervall, 1000);
  assert.equal(alterstakt(prüfung).intervall, 1000);
  prüfung.marker[0].openPopup();
  prüfung.verstreichen(1000);
  prüfung.fahrzeuge = [fahrzeug({
    lat: 51.46, empfangen_um: new Date(startzeit + 750).toISOString()
  })];
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.marker[0].punkt[0], 51.46);
  assert.match(prüfung.marker[0].popup, /Letzter Empfang: vor 0 Sekunden/);
  const anzeige = element();
  anzeige.dataset.empfangen = prüfung.fahrzeuge[0].empfangen_um;
  prüfung.empfangsalterElemente = [anzeige];
  prüfung.verstreichen(1000);
  alterstakt(prüfung).funktion();
  assert.equal(anzeige.textContent, 'Letzter Empfang: vor 1 Sekunde');
  assert.equal(prüfung.marker[0].isPopupOpen(), true);
});

test('Ausgeblendete Seiten rufen keine neuen Daten ab und laden beim Sichtbarwerden sofort nach', async () => {
  const prüfung = await umgebung();
  prüfung.dokument.visibilityState = 'hidden';
  const anfragen = prüfung.anfragen.length;
  await prüfung.dokumentEreignisse.visibilitychange();
  await prüfung.fensterEreignisse.pageshow();
  for (let sekunde = 0; sekunde < 3; sekunde++) {
    prüfung.verstreichen(1000);
    await datentakt(prüfung).funktion();
  }
  assert.equal(prüfung.anfragen.length, anfragen);
  prüfung.fahrzeuge = [fahrzeug({ lat: 51.47, empfangen_um: new Date(startzeit + 3000).toISOString() })];
  prüfung.dokument.visibilityState = 'visible';
  await prüfung.dokumentEreignisse.visibilitychange();
  assert.equal(prüfung.anfragen.length, anfragen + 2);
  assert.equal(prüfung.marker[0].punkt[0], 51.47);
  assert.match(prüfung.marker[0].popup, /Letzter Empfang: vor 0 Sekunden/);
});

test('Langsame Fahrzeugantworten führen auch im Sekundentakt nicht zu überlappenden Abrufen', async () => {
  const prüfung = await umgebung();
  const freigaben = [];
  prüfung.antwortSperre = () => new Promise(fertig => freigaben.push(fertig));
  const anfragen = prüfung.anfragen.length;
  const ersterAbruf = datentakt(prüfung).funktion();
  for (let sekunde = 0; sekunde < 3; sekunde++) {
    prüfung.verstreichen(1000);
    await datentakt(prüfung).funktion();
  }
  assert.equal(prüfung.anfragen.length, anfragen + 2);
  assert.equal(freigaben.length, 2);
  prüfung.antwortSperre = null;
  freigaben.forEach(fertig => fertig());
  await ersterAbruf;
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.anfragen.length, anfragen + 4);
});

test('Eine langsame Linienantwort hält den Sekundentakt der Fahrzeuge nicht auf und wird nicht doppelt angefordert', async () => {
  const prüfung = await umgebung();
  let freigeben;
  prüfung.antwortSperre = adresse => adresse.pathname === '/api/linien'
    ? new Promise(fertig => { freigeben = fertig; }) : undefined;
  await prüfung.zeitraumWählen(1);
  assert.equal(typeof freigeben, 'function');
  const linienanfragen = () => prüfung.anfragen.filter(eintrag => eintrag.pfad.startsWith('/api/linien')).length;
  const vorher = linienanfragen();
  for (let sekunde = 1; sekunde <= 3; sekunde++) {
    prüfung.verstreichen(1000);
    prüfung.fahrzeuge = [fahrzeug({
      lat: 51.45 + sekunde / 100, empfangen_um: new Date(startzeit + sekunde * 1000).toISOString()
    })];
    await datentakt(prüfung).funktion();
    assert.equal(prüfung.marker[0].punkt[0], prüfung.fahrzeuge[0].lat);
  }
  assert.equal(linienanfragen(), vorher);
  freigeben();
  await new Promise(setImmediate);
});

test('Eine gültige leere Linienliste wird ebenfalls erst nach einer Minute erneut geladen', async () => {
  const prüfung = await umgebung();
  prüfung.linien = [];
  await prüfung.zeitraumWählen(1);
  const linienanfragen = () => prüfung.anfragen.filter(eintrag => eintrag.pfad.startsWith('/api/linien')).length;
  const vorher = linienanfragen();
  for (let sekunde = 0; sekunde < 3; sekunde++) {
    prüfung.verstreichen(1000);
    await datentakt(prüfung).funktion();
  }
  assert.equal(linienanfragen(), vorher);
  prüfung.verstreichen(57000);
  await datentakt(prüfung).funktion();
  await new Promise(setImmediate);
  assert.equal(linienanfragen(), vorher + 1);
});

test('Fehlerhafte Linienabrufe werden frühestens nach fünf Sekunden wiederholt und lassen Live-Daten verfügbar', async () => {
  const prüfung = await umgebung();
  prüfung.fehler.add('/api/linien');
  await prüfung.zeitraumWählen(1);
  const linienanfragen = () => prüfung.anfragen.filter(eintrag => eintrag.pfad.startsWith('/api/linien')).length;
  const vorher = linienanfragen();
  for (let sekunde = 0; sekunde < 4; sekunde++) {
    prüfung.verstreichen(1000);
    await datentakt(prüfung).funktion();
  }
  assert.equal(linienanfragen(), vorher);
  assert.equal(prüfung.elemente.get('verbindungsstatus').textContent, 'Verbunden');
  prüfung.verstreichen(1000);
  await datentakt(prüfung).funktion();
  await new Promise(setImmediate);
  assert.equal(linienanfragen(), vorher + 1);
  assert.deepEqual(wählbareLinien(prüfung), ['107']);
});

test('Push übernimmt einzelne Fahrzeugänderungen sofort ohne weiteren Abruf und erhält Popup sowie Nachführung', async () => {
  const prüfung = await umgebung([fahrzeug(), fahrzeug({ id: 'zweites', linie: '108' })], 0, { liveUnterstützt: true });
  assert.equal(prüfung.ströme.length, 1);
  assert.equal(prüfung.ströme[0].adresse, '/api/live?zeitraum=60');
  sendeBestand(prüfung);
  prüfung.elemente.get('fahrzeugliste').children[0].ereignisse.click();
  const marker = prüfung.marker[0];
  const zoom = prüfung.zoom;
  prüfung.marker[1].setLatLng = () => assert.fail('Ein unverändertes Fahrzeug braucht keine Markeraktualisierung');
  const vorherigeAnfragen = prüfung.anfragen.length;
  prüfung.verstreichen(250);
  const neu = fahrzeug({ lat: 51.46, empfangen_um: new Date(startzeit + 200).toISOString() });
  senden(prüfung, 'fahrzeug', { id: neu.id, fahrzeug: neu });
  assert.equal(marker.punkt[0], 51.46);
  assert.equal(marker.isPopupOpen(), true);
  assert.equal(prüfung.zoom, zoom);
  assert.equal(prüfung.aktionen.at(-1).art, 'zentrieren');
  assert.match(marker.popup, /vor 0 Sekunden/);
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.anfragen.length, vorherigeAnfragen, 'Gesunder Pushbetrieb braucht keine Fahrzeugabfragen');
});

test('Push überträgt neue Linien sofort und entfernt offline gemeldete Fahrzeuge ohne neue Empfangszeit', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  const bus = fahrzeug({ id: 'bus', linie: 'NE12', verkehrsmittel: 'Bus' });
  senden(prüfung, 'fahrzeug', { id: bus.id, fahrzeug: bus });
  assert.ok(wählbareLinien(prüfung).includes('NE12'));
  assert.equal(prüfung.ebenen[0].marker.size, 2);
  senden(prüfung, 'fahrzeug', { id: bus.id, fahrzeug: null });
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  assert.ok(!wählbareLinien(prüfung).includes('NE12'));
  await prüfung.zeitraumWählen(2);
  sendeBestand(prüfung);
  const archiviert = { ...bus, archiviert: true, status: 'veraltet' };
  senden(prüfung, 'fahrzeug', { id: bus.id, fahrzeug: archiviert });
  assert.ok(sichtbareFahrzeugkennungen(prüfung).includes('bus'));
  assert.equal(prüfung.ausführen('alleFahrzeuge.find(f => f.id === "bus").empfangen_um'), bus.empfangen_um);
});

test('Hintergrundpause und Zeitraumwechsel schließen alte Streams und ignorieren deren spätere Ereignisse', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  const alterStrom = prüfung.ströme[0];
  prüfung.dokument.visibilityState = 'hidden';
  await prüfung.dokumentEreignisse.visibilitychange();
  assert.equal(alterStrom.geschlossen, true);
  const anfragen = prüfung.anfragen.length;
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.anfragen.length, anfragen);
  prüfung.dokument.visibilityState = 'visible';
  await prüfung.dokumentEreignisse.visibilitychange();
  assert.equal(prüfung.ströme.length, 2);
  sendeBestand(prüfung);
  senden(prüfung, 'bestand', { fahrzeuge: [], linien: [] }, alterStrom);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  const zweiterStrom = prüfung.ströme[1];
  await prüfung.zeitraumWählen(5);
  assert.equal(zweiterStrom.geschlossen, true);
  assert.equal(prüfung.ströme.at(-1).adresse, '/api/live?zeitraum=21600');
});

test('Eine verspätete HTTP-Antwort überschreibt keine inzwischen per Push empfangene Position', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  const freigaben = [];
  prüfung.antwortSperre = () => new Promise(fertig => freigaben.push(fertig));
  prüfung.ströme[0].sende('error');
  assert.equal(freigaben.length, 2);
  prüfung.verstreichen(250);
  const neu = fahrzeug({ lat: 51.48, empfangen_um: new Date(startzeit + 200).toISOString() });
  sendeBestand(prüfung, [neu]);
  freigaben.forEach(fertig => fertig());
  await new Promise(setImmediate);
  assert.equal(prüfung.marker[0].punkt[0], 51.48);
  assert.equal(prüfung.ausführen('alleFahrzeuge[0].empfangen_um'), neu.empfangen_um);
});

test('Pushausfall aktiviert Ersatzabrufe und ein neuer Bestand beendet diese wieder', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  const vorher = prüfung.anfragen.length;
  prüfung.ströme[0].sende('error');
  await new Promise(setImmediate);
  assert.equal(prüfung.anfragen.length, vorher + 2);
  prüfung.verstreichen(1000);
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.anfragen.length, vorher + 4);
  sendeBestand(prüfung);
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.anfragen.length, vorher + 4);
});

test('Ein stiller Stream wird erneuert, während regelmäßige Statusereignisse ihn offen halten', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  prüfung.verstreichen(30000);
  senden(prüfung, 'status', {});
  prüfung.verstreichen(10000);
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.ströme.length, 1);
  prüfung.verstreichen(26000);
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.ströme[0].geschlossen, true);
  assert.equal(prüfung.ströme.length, 2);
});

test('Gepufferte Pushnachrichten setzen weder die Uhr noch das Empfangsalter künstlich zurück', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  prüfung.verstreichen(10000);
  senden(prüfung, 'fahrzeug', { id: fahrzeug().id, fahrzeug: fahrzeug(),
    status: { ...prüfung.status, serverzeit: new Date(startzeit).toISOString() } });
  assert.match(prüfung.marker[0].popup, /vor 10 Sekunden/);
  senden(prüfung, 'fahrzeug', { id: fahrzeug().id,
    fahrzeug: fahrzeug({ lat: 51.49, empfangen_um: new Date(startzeit - 1000).toISOString() }) });
  assert.equal(prüfung.marker[0].punkt[0], 51.45);
});

test('Defekte Pushnachrichten lösen einen sicheren Neuaufbau aus und bereits laufende HTTP-Antworten starten versteckt keine Linienabfrage', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  prüfung.ströme[0].ereignisse.fahrzeug({ data: 'kein JSON' });
  await new Promise(setImmediate);
  assert.equal(prüfung.ströme[0].geschlossen, true);
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  prüfung.verstreichen(60000);
  const freigaben = [];
  prüfung.antwortSperre = () => new Promise(fertig => freigaben.push(fertig));
  const anfragen = prüfung.anfragen.length;
  const abruf = datentakt(prüfung).funktion();
  prüfung.dokument.visibilityState = 'hidden';
  await prüfung.dokumentEreignisse.visibilitychange();
  freigaben.forEach(fertig => fertig());
  await abruf;
  assert.equal(prüfung.anfragen.slice(anfragen).filter(anfrage => !anfrage.pfad.startsWith('/api/bahnverkehr')).length, 2);
  assert.equal(prüfung.ströme.length, 1);
});

test('Eine alte Linienantwort überschreibt auch während eines Pushausfalls keine neu gemeldeten Linien', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  let freigeben;
  prüfung.antwortSperre = adresse => adresse.pathname === '/api/linien'
    ? new Promise(fertig => { freigeben = fertig; }) : undefined;
  const alterAbruf = prüfung.ausführen('ladeLinien()');
  const neu = fahrzeug({ id: 'ne12', linie: 'NE12', verkehrsmittel: 'Bus' });
  senden(prüfung, 'fahrzeug', { id: neu.id, fahrzeug: neu });
  assert.ok(wählbareLinien(prüfung).includes('NE12'));
  prüfung.fehler.add('/api/fahrzeuge');
  prüfung.ströme[0].sende('error');
  freigeben();
  await alterAbruf;
  assert.ok(wählbareLinien(prüfung).includes('NE12'));
  await new Promise(setImmediate);
});

test('Verstellen der Geräteuhr lässt im Pushbetrieb weder frische Fahrzeuge verschwinden noch alte verjüngen', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  const anfragen = prüfung.anfragen.length;
  prüfung.zeit += 120000;
  prüfung.verstreichen(1000);
  alterstakt(prüfung).funktion();
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  assert.equal(prüfung.ausführen('empfangsalterText(alleFahrzeuge[0].empfangen_um)'), 'vor 1 Sekunde');
  prüfung.zeit -= 300000;
  prüfung.verstreichen(2000);
  senden(prüfung, 'status', {});
  assert.equal(prüfung.ausführen('empfangsalterText(alleFahrzeuge[0].empfangen_um)'), 'vor 3 Sekunden');
  await datentakt(prüfung).funktion();
  assert.equal(prüfung.anfragen.length, anfragen);
});

test('Ohne HTTP-Zeitanker zählt ein verzögerter erster Pushbestand die Verbindungszeit zum Empfangsalter', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  prüfung.ausführen('serverzeitAnker = null');
  prüfung.verstreichen(3000);
  senden(prüfung, 'bestand', { fahrzeuge: [fahrzeug()], linien: prüfung.linien,
    status: { ...prüfung.status, serverzeit: new Date(startzeit).toISOString() } });
  assert.match(prüfung.marker[0].popup, /vor 3 Sekunden/);
});

test('Nach pausierter monotoner Uhr wird der Zeitanker per HTTP neu abgeglichen', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { liveUnterstützt: true });
  sendeBestand(prüfung);
  const anfragen = prüfung.anfragen.length;
  prüfung.serverzeitVersatz = 10000;
  prüfung.fahrzeuge = [fahrzeug({ empfangen_um: new Date(startzeit + 10000).toISOString() })];
  senden(prüfung, 'status', { status: { ...prüfung.status,
    serverzeit: new Date(startzeit + 10000).toISOString() } });
  await new Promise(setImmediate);
  assert.equal(prüfung.ströme[0].geschlossen, true);
  assert.equal(prüfung.anfragen.length, anfragen + 2);
  assert.equal(prüfung.ströme.length, 2);
  assert.equal(prüfung.ausführen('aktuelleServerzeit()'), startzeit + 10000);
  assert.match(prüfung.marker[0].popup, /vor 0 Sekunden/);
});

function nahezuGleich(ist, soll, hinweis = 'Koordinate stimmt überein') {
  assert.ok(Math.abs(ist - soll) < 1e-9, `${hinweis}: ${ist} statt ${soll}`);
}

async function bewegePrüffahrzeug(prüfung, änderungen = {}) {
  prüfung.fahrzeuge = [fahrzeug({ lat: 51.451, lon: 7.012,
    empfangen_um: new Date(startzeit + prüfung.monoton).toISOString(), ...änderungen })];
  await prüfung.ausführen('aktualisieren()');
}

test('Neue Positionen werden weich interpoliert und nach 800 ms exakt erreicht, ohne weiterzufahren', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
  const marker = prüfung.marker[0];
  await bewegePrüffahrzeug(prüfung, { ziel: 'Mülheim Hbf', auslastungen: ['FULL'] });
  assert.deepEqual(Array.from(marker.punkt), [51.45, 7.01], 'Der Empfang selbst darf den Marker nicht versetzen');
  assert.match(marker.popup, /Mülheim Hbf/);
  assert.match(marker.popup, /Auslastung: Voll/);
  assert.equal(prüfung.animationsrahmen.size, 1);
  prüfung.frame(200);
  nahezuGleich(marker.punkt[0], 51.45 + 0.001 * 0.15625, 'Sanfter Beginn nach einem Viertel der Dauer');
  prüfung.frame(200);
  nahezuGleich(marker.punkt[0], 51.4505);
  nahezuGleich(marker.punkt[1], 7.011);
  prüfung.frame(400);
  assert.deepEqual(Array.from(marker.punkt), [51.451, 7.012]);
  assert.equal(prüfung.animationsrahmen.size, 0);
  prüfung.frame(1000);
  assert.deepEqual(Array.from(marker.punkt), [51.451, 7.012], 'Es werden keine zukünftigen Positionen erfunden');
});

test('Mehrere bewegte Fahrzeuge teilen sich einen Animationsrahmen und behalten ihre Marker', async () => {
  const erster = fahrzeug(), zweiter = fahrzeug({ id: 'zweites', lat: 51.455, lon: 7.015 });
  const prüfung = await umgebung([erster, zweiter], 0, { animation: true });
  const marker = [...prüfung.marker];
  prüfung.fahrzeuge = [{ ...erster, lat: 51.451 }, { ...zweiter, lat: 51.456 }];
  await prüfung.ausführen('aktualisieren()');
  assert.equal(prüfung.animationsrahmen.size, 1, 'Ein gemeinsamer RAF genügt für sämtliche Fahrzeuge');
  prüfung.frame(400);
  nahezuGleich(marker[0].punkt[0], 51.4505);
  nahezuGleich(marker[1].punkt[0], 51.4555);
  assert.equal(prüfung.animationsrahmen.size, 1);
  prüfung.frame(400);
  assert.equal(prüfung.marker.length, 2);
  assert.equal(prüfung.ebenen[0].geleert, 0);
  assert.equal(prüfung.animationsrahmen.size, 0);
});

test('Eine Meldung während der Bewegung beginnt am sichtbaren Punkt und erreicht nur das neueste Ziel', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
  const marker = prüfung.marker[0];
  await bewegePrüffahrzeug(prüfung);
  prüfung.frame(200);
  const zwischenpunkt = Array.from(marker.punkt);
  await bewegePrüffahrzeug(prüfung, { lat: 51.452, lon: 7.014 });
  assert.deepEqual(Array.from(marker.punkt), zwischenpunkt, 'Ein neues Ziel darf keine Zwischenposition überspringen');
  assert.equal(prüfung.animationsrahmen.size, 1);
  prüfung.frame(400);
  nahezuGleich(marker.punkt[0], (zwischenpunkt[0] + 51.452) / 2);
  nahezuGleich(marker.punkt[1], (zwischenpunkt[1] + 7.014) / 2);
  prüfung.frame(400);
  assert.deepEqual(Array.from(marker.punkt), [51.452, 7.014]);
  assert.equal(prüfung.animationsrahmen.size, 0);
});

test('Gleiche Zielpositionen, neue Empfangszeiten und Filter-Neuzeichnen starten eine Bewegung nicht neu', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
  const marker = prüfung.marker[0];
  await bewegePrüffahrzeug(prüfung);
  prüfung.frame(400);
  const zwischenpunkt = Array.from(marker.punkt);
  await bewegePrüffahrzeug(prüfung, { auslastungen: ['HALF'] });
  prüfung.ausführen('zeichneFahrzeuge()');
  assert.deepEqual(Array.from(marker.punkt), zwischenpunkt);
  assert.match(marker.popup, /Auslastung: Halb voll/);
  prüfung.frame(400);
  assert.deepEqual(Array.from(marker.punkt), [51.451, 7.012]);
  assert.equal(prüfung.animationsrahmen.size, 0, 'Die ursprünglichen 800 ms bleiben maßgeblich');
});

test('Popup und ausgewähltes Fahrzeug werden während der Bewegung bei gleichem Zoom gemeinsam nachgeführt', async () => {
  for (const mobil of [false, true]) {
    const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
    prüfung.mobil = mobil;
    const marker = prüfung.marker[0];
    marker.openPopup();
    marker.ereignisse.click();
    prüfung.zoom = 16;
    prüfung.aktionen = [];
    await bewegePrüffahrzeug(prüfung);
    prüfung.frame(400);
    const zentrierungen = prüfung.aktionen.filter(aktion => aktion.art === 'zentrieren');
    assert.ok(zentrierungen.length > 0);
    const mitte = zentrierungen.at(-1);
    assert.equal(mitte.zoom, 16);
    assert.equal(marker.offen, true);
    assert.equal(marker.popupBindungen, 1);
    assert.equal(marker.getPopup().options.autoPan, true, 'Popup-Autopan wird nach dem Animationsschritt wiederhergestellt');
    assert.equal(prüfung.positionsschritte.at(-1).autoPan, false,
      'Leaflet-Autopan darf die gemeinsame Animation von Marker und Karte nicht unterbrechen');
    const markerpixel = prüfung.ausführen(`karte.project([${marker.punkt}], 16)`);
    const mittenpixel = prüfung.ausführen(`karte.project([${mitte.punkt}], 16)`);
    nahezuGleich(mittenpixel.x - markerpixel.x, 0);
    nahezuGleich(mittenpixel.y - markerpixel.y, mobil ? 64 : 0,
      'Der mobile Abstand bleibt während der gesamten Bewegung erhalten');
    assert.equal(prüfung.aktionen.some(aktion => aktion.art === 'verschieben'), false,
      'Eine Animation benötigt keine zweite Kartenverschiebung pro Frame');
    prüfung.frame(400);
    assert.equal(marker.offen, true);
    assert.equal(prüfung.zoom, 16);
  }
});

test('Ein geschlossenes Popup beendet die Kartennachführung, während der Marker sein Ziel weiter erreicht', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
  const marker = prüfung.marker[0];
  marker.openPopup();
  marker.ereignisse.click();
  await bewegePrüffahrzeug(prüfung);
  prüfung.frame(200);
  marker.closePopup();
  prüfung.aktionen = [];
  prüfung.frame(600);
  assert.deepEqual(Array.from(marker.punkt), [51.451, 7.012]);
  assert.equal(prüfung.aktionen.filter(aktion => aktion.art === 'zentrieren').length, 0);
});

test('Filtern entfernt laufende Animationen und zeigt beim Wiedereinblenden die echte Zielposition', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
  await bewegePrüffahrzeug(prüfung);
  prüfung.frame(200);
  const filter = prüfung.elemente.get('linienfilter');
  filter.value = 'NE11';
  filter.ereignisse.change();
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  assert.equal(prüfung.animationsrahmen.size, 0);
  prüfung.frame(600);
  assert.equal(prüfung.ebenen[0].marker.size, 0, 'Ein alter RAF darf kein entferntes Fahrzeug zurückbringen');
  filter.value = '';
  filter.ereignisse.change();
  assert.equal(prüfung.ebenen[0].marker.size, 1);
  assert.deepEqual(Array.from([...prüfung.ebenen[0].marker][0].punkt), [51.451, 7.012]);
  assert.equal(prüfung.animationsrahmen.size, 0);
});

test('Ein während der Bewegung ablaufender Datensatz hinterlässt keinen Animationsrahmen', async () => {
  const empfangen_um = new Date(startzeit - 59500).toISOString();
  const prüfung = await umgebung([fahrzeug({ empfangen_um })], 0, { animation: true });
  await bewegePrüffahrzeug(prüfung, { empfangen_um });
  prüfung.frame(200);
  prüfung.verstreichen(400);
  alterstakt(prüfung).funktion();
  assert.equal(prüfung.ebenen[0].marker.size, 0);
  assert.equal(prüfung.animationsrahmen.size, 0);
});

test('Ausblenden der Seite beendet die Animation an der echten Position und spielt sie später nicht nach', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
  const marker = prüfung.marker[0];
  await bewegePrüffahrzeug(prüfung);
  prüfung.frame(200);
  prüfung.dokument.visibilityState = 'hidden';
  await prüfung.dokumentEreignisse.visibilitychange();
  assert.deepEqual(Array.from(marker.punkt), [51.451, 7.012]);
  assert.equal(prüfung.animationsrahmen.size, 0);
  prüfung.frame(1000);
  prüfung.dokument.visibilityState = 'visible';
  await prüfung.dokumentEreignisse.visibilitychange();
  assert.deepEqual(Array.from(marker.punkt), [51.451, 7.012]);
  assert.equal(prüfung.animationsrahmen.size, 0);
});

test('Eine versteckt abgeschlossene Nachführung zentriert beim Wiederanzeigen einmalig das echte Ziel', async () => {
  for (const mobil of [false, true]) {
    const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
    prüfung.mobil = mobil;
    const marker = prüfung.marker[0];
    marker.openPopup();
    marker.ereignisse.click();
    prüfung.zoom = 16;
    await bewegePrüffahrzeug(prüfung);
    prüfung.frame(400);
    prüfung.aktionen = [];
    prüfung.dokument.visibilityState = 'hidden';
    await prüfung.dokumentEreignisse.visibilitychange();
    assert.deepEqual(Array.from(marker.punkt), [51.451, 7.012]);
    assert.equal(prüfung.aktionen.length, 0, 'Ein ausgeblendeter Tab darf die Karte nicht nachführen');
    // Ein weiterer Hintergrundtakt darf die ausstehende Nachführung nicht vergessen.
    await datentakt(prüfung).funktion();
    prüfung.dokument.visibilityState = 'visible';
    await prüfung.dokumentEreignisse.visibilitychange();
    const zentrierungen = prüfung.aktionen.filter(aktion => aktion.art === 'zentrieren');
    assert.equal(zentrierungen.length, 1, 'Die Karte muss bei unverändertem Bestand einmal zum echten Ziel aufschließen');
    const mitte = prüfung.ausführen('karte.project(karte.getCenter(), karte.getZoom())');
    const ziel = prüfung.ausführen('karte.project([51.451, 7.012], karte.getZoom())');
    nahezuGleich(mitte.x - ziel.x, 0);
    nahezuGleich(mitte.y - ziel.y, mobil ? 64 : 0);
    assert.equal(prüfung.zoom, 16);
    assert.equal(marker.offen, true);
    assert.equal(prüfung.animationsrahmen.size, 0);
    prüfung.aktionen = [];
    await datentakt(prüfung).funktion();
    assert.equal(prüfung.aktionen.filter(aktion => aktion.art === 'zentrieren').length, 0,
      'Spätere unveränderte Meldungen dürfen keine weitere Zentrierung auslösen');
  }
});

test('Pushdaten erscheinen sofort im Popup, während nur die Position weich zur neuen Meldung übergeht', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true, liveUnterstützt: true });
  sendeBestand(prüfung);
  prüfung.verstreichen(1000);
  const neu = fahrzeug({ lat: 51.451, lon: 7.012, ziel: 'Mülheim Stadtmitte',
    auslastungen: ['FULL'], empfangen_um: new Date(startzeit + 1000).toISOString() });
  senden(prüfung, 'fahrzeug', { id: neu.id, fahrzeug: neu });
  assert.deepEqual(Array.from(prüfung.marker[0].punkt), [51.45, 7.01]);
  assert.match(prüfung.marker[0].popup, /Mülheim Stadtmitte/);
  assert.match(prüfung.marker[0].popup, /Auslastung: Voll/);
  assert.match(prüfung.marker[0].popup, /vor 0 Sekunden/);
  prüfung.frame(400);
  nahezuGleich(prüfung.marker[0].punkt[0], 51.4505);
  prüfung.fensterEreignisse.pagehide();
  assert.deepEqual(Array.from(prüfung.marker[0].punkt), [51.451, 7.012]);
  assert.equal(prüfung.animationsrahmen.size, 0);
  assert.equal(prüfung.ströme.at(-1).geschlossen, true);
});

test('Reduzierte Bewegung überspringt Animationen und beendet eine laufende Bewegung sofort', async () => {
  for (const vonBeginn of [false, true]) {
    const prüfung = await umgebung([fahrzeug()], 0, { animation: true, reduzierteBewegung: vonBeginn });
    await bewegePrüffahrzeug(prüfung);
    if (!vonBeginn) {
      prüfung.frame(200);
      assert.equal(prüfung.animationsrahmen.size, 1);
      prüfung.bewegungReduzieren(true);
    }
    assert.deepEqual(Array.from(prüfung.marker[0].punkt), [51.451, 7.012]);
    assert.equal(prüfung.animationsrahmen.size, 0);
  }
});

test('Große Sprünge und ältere Positionen werden ohne scheinbare Fahrt über die Karte umgesetzt', async () => {
  const weit = await umgebung([fahrzeug()], 0, { animation: true });
  await bewegePrüffahrzeug(weit, { lat: 51.50, lon: 7.08 });
  assert.deepEqual(Array.from(weit.marker[0].punkt), [51.50, 7.08]);
  assert.equal(weit.animationsrahmen.size, 0);

  const alt = fahrzeug({ empfangen_um: new Date(startzeit - 65000).toISOString(), status: 'veraltet' });
  const prüfung = await umgebung([alt], 0, { animation: true });
  await prüfung.zeitraumWählen(1);
  await bewegePrüffahrzeug(prüfung);
  assert.deepEqual(Array.from([...prüfung.ebenen[0].marker][0].punkt), [51.451, 7.012]);
  assert.equal(prüfung.animationsrahmen.size, 0, 'Nach einer Empfangspause wird keine Fahrt erfunden');
});

test('Haltestellen werden beim animierten Nachführen abschließend statt bei jedem Frame neu aufgebaut', async () => {
  const prüfung = await umgebung([fahrzeug()], 0, { animation: true });
  const marker = prüfung.marker[0];
  marker.openPopup();
  marker.ereignisse.click();
  prüfung.zoom = 15;
  await prüfung.ausführen('aktualisiereHaltestellenEbene()');
  prüfung.bewegungsereignisse = true;
  const vorher = prüfung.ebenen[1].geleert;
  await bewegePrüffahrzeug(prüfung);
  for (let bild = 0; bild < 16; bild++) {
    prüfung.frame(50);
    await new Promise(setImmediate);
  }
  const aufbauten = prüfung.ebenen[1].geleert - vorher;
  assert.ok(aufbauten >= 1, 'Am Ende müssen die Haltestellen zum neuen Kartenausschnitt passen');
  assert.ok(aufbauten <= 2, `16 Frames dürfen nur höchstens zwei Neuaufbauten erzeugen, erhalten: ${aufbauten}`);
  assert.equal(prüfung.animationsrahmen.size, 0);
});

// © 2026 Erik Schauer, do1ffe@darc.de
