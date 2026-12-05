const karte = L.map('map', { zoomControl: false }).setView([51.44, 6.96], 11);
L.control.zoom({ position: 'bottomright' }).addTo(karte);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '© OpenStreetMap contributors'
}).addTo(karte);

const markerEbene = L.layerGroup().addTo(karte);
const haltestellenEbene = L.layerGroup().addTo(karte);
const linienfilter = document.getElementById('linienfilter');
const verkehrsmittelfilter = document.getElementById('verkehrsmittelfilter');
const haltestellenSchalter = document.getElementById('haltestellenschalter');
const fahrzeugliste = document.getElementById('fahrzeugliste');
const sortierauswahl = document.getElementById('fahrzeugsortierung');
const sortierknopf = document.getElementById('sortierrichtung');
const sortierrichtungText = document.getElementById('sortierrichtung-text');
const anzahl = document.getElementById('anzahl');
const gesamtanzahl = document.getElementById('gesamtanzahl');
const datenstand = document.getElementById('datenstand');
const feedzeit = document.getElementById('feedzeit');
const stadtfilter = document.getElementById('stadtfilter');
const verbindungsstatus = document.getElementById('verbindungsstatus');
const haltestellenstatus = document.getElementById('haltestellenstatus');
const hinweis = document.getElementById('hinweis');
const zeitraumregler = document.getElementById('zeitraumregler');
const zeitraumwert = document.getElementById('zeitraumwert');
const AKTUALISIERUNGS_INTERVALL_MS = 1000;
const LINIEN_AKTUALISIERUNGS_INTERVALL_MS = 60000;
const LINIEN_WIEDERHOLUNGS_INTERVALL_MS = 5000;
const LIVE_STILLE_MS = 35000;
const HALTESTELLEN_MIN_ZOOM = 13;
const ANFRAGE_TIMEOUT_MS = 10000;
const MAXIMALES_ALTER_MS = 60000;
const BEWEGUNGSDAUER_MS = 800;
const MAXIMALE_BEWEGUNGSSTRECKE_M = 2000;
const SORTIERSPEICHER = 'rb-fahrzeugsortierung';
const SORTIERKRITERIEN = {
  linie: 'Linie', ziel: 'Ziel', verkehrsmittel: 'Verkehrsmittel',
  auslastung: 'Auslastung', empfang: 'Letzter Empfang'
};
const deutscherVergleich = new Intl.Collator('de-DE', { numeric: true, sensitivity: 'base' });
const ZEITRÄUME = [
  { sekunden: 60, text: '60 Sekunden' },
  { sekunden: 120, text: '120 Sekunden' },
  { sekunden: 300, text: '300 Sekunden' },
  { sekunden: 1800, text: '30 Minuten' },
  { sekunden: 3600, text: '1 Stunde' },
  { sekunden: 21600, text: '6 Stunden' }
];
const fahrzeugMarker = new Map();
const fahrzeugEinträge = new Map();
const fahrzeugBewegungen = new Map();
const reduzierteBewegung = typeof window.matchMedia === 'function'
  ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
let bewegungsRahmen = null;
let kartenNachführungLäuft = false;
let haltestellenNachführungOffen = false;
let letzteHaltestellenNachführung = 0;
let nachzuholendeFahrzeugkennung = null;
let ausgewählteFahrzeugkennung = null;
let serverzeitVersatz = 0;
let serverzeitAnker = null;
let maximalesAlter = MAXIMALES_ALTER_MS;
let zeitraumVersion = 0;
let laufendeAktualisierungsVersion = null;

let alleFahrzeuge = [];
let ausfallAktiv = false;
let zugbestand = [];
let ersatzverkehr = [];
let nächsterZugabruf = 0;
let zugabrufLäuft = false;
let transitousVerfügbar = false;
const transitousArten = [
  ['Bus', 'Busse'], ['Straßenbahn', 'Straßenbahnen'], ['U-Bahn', 'U-Bahnen'],
  ['S-Bahn', 'S-Bahnen'], ['Regionalzug', 'Regionalzüge']
];

async function ladeZugverkehr() {
  const anzeige = document.getElementById('bahnstatus');
  if (!anzeige || zugabrufLäuft || performance.now() < nächsterZugabruf) return;
  zugabrufLäuft = true;
  try {
    const züge = await ladeJSON('/api/bahnverkehr?nahverkehr=1');
    if (!Array.isArray(züge)) throw new Error('Ungültiger Zugbestand');
    const bestand = züge.filter(fahrzeugImZeitraum);
    const istZug = fahrt => ['Regionalzug', 'S-Bahn'].includes(fahrt.verkehrsmittel);
    zugbestand = bestand.filter(istZug);
    ersatzverkehr = bestand.filter(fahrt => !istZug(fahrt));
    transitousVerfügbar = true;
  } catch {
    zugbestand = [];
    ersatzverkehr = [];
    transitousVerfügbar = false;
    anzeige.textContent = 'Transitous · Daten nicht verfügbar';
  } finally {
    nächsterZugabruf = performance.now() + 15000;
    zugabrufLäuft = false;
    aktualisiereLinienauswahl();
    zeichneFahrzeuge();
  }
}

function angezeigterBestand() {
  return (ausfallAktiv ? ersatzverkehr : alleFahrzeuge).concat(zugbestand);
}

function aktualisiereAusfallanzeige(aktiv) {
  if (aktiv === ausfallAktiv) return;
  ausfallAktiv = aktiv;
  übernehmeLiveLinien();
  zeichneFahrzeuge();
}

let alleLinien = [];
let alleHaltestellen = [];
let karteManuellBewegt = false;
let ersteMarkerAnsicht = true;
let aktualisierungLaeuft = false;
let letzteLinienAktualisierung = 0;
let letzteLinienAnfrage = null;
let laufendeLinienVersion = null;
let haltestellenGeladen = false;
let haltestellenLaedt = false;
let groessenTimer = null;
let positionsspeicherGestört = false;
let listensortierung = leseListensortierung();
let liveVerbindung = null;
let liveBereit = false;
let letzterLiveEmpfang = 0;
let liveNeustartAb = 0;
let liveDatenRevision = 0;

karte.on('movestart', () => {
  karteManuellBewegt = true;
});

function html(wert) {
  return String(wert ?? '').replace(/[&<>"']/g, zeichen => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  })[zeichen]);
}

function zeitraumHinweis() {
  const zeitraum = ZEITRÄUME.find(eintrag => eintrag.sekunden * 1000 === maximalesAlter);
  if (ausfallAktiv) return 'ZÄPP liefert keine aktuellen Positionen. Die Karte zeigt Transitous-Schätzungen.';
  const zeittext = zeitraum.sekunden === 3600 ? 'der letzten Stunde' : `der letzten ${zeitraum.text}`;
  return `Echtzeitdaten aus ZÄPP. Neue Fahrzeugmeldungen werden automatisch übernommen. Angezeigt wird je Fahrzeug die zuletzt empfangene Position innerhalb ${zeittext}.`
    + ' Die letzte Position bleibt unabhängig vom Filter bis zu 6 Stunden gespeichert.'
    + (maximalesAlter > MAXIMALES_ALTER_MS
      ? ' Blasse Marker zeigen ältere oder derzeit nicht bestätigte Positionen.' : '')
    + (positionsspeicherGestört
      ? ' Der dauerhafte Zwischenspeicher ist gestört; Positionen können bei einem Neustart verloren gehen.' : '');
}

function zeigeZeitraum() {
  const index = ZEITRÄUME.findIndex(eintrag => eintrag.sekunden * 1000 === maximalesAlter);
  zeitraumregler.value = String(index);
  zeitraumwert.textContent = ZEITRÄUME[index].text;
  zeitraumregler.setAttribute('aria-valuetext', ZEITRÄUME[index].text);
  hinweis.textContent = zeitraumHinweis();
}

function ändereZeitraum() {
  const index = Number(zeitraumregler.value);
  if (!Number.isInteger(index) || !ZEITRÄUME[index]) return;
  const neuesAlter = ZEITRÄUME[index].sekunden * 1000;
  if (neuesAlter === maximalesAlter) return;
  beendeLiveVerbindung();
  liveNeustartAb = 0;
  maximalesAlter = neuesAlter;
  zeitraumVersion++;
  letzteLinienAktualisierung = 0;
  letzteLinienAnfrage = null;
  zeigeZeitraum();
  zeichneFahrzeuge();
  return aktualisiereSichtbareSeite();
}

function zeitFormatieren(wert) {
  if (!wert) return 'unbekannt';
  const datum = new Date(wert);
  if (Number.isNaN(datum.getTime())) return 'unbekannt';
  return datum.toLocaleTimeString('de-DE', { timeZone: 'Europe/Berlin', hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function empfangsalterText(wert) {
  const empfangen = Date.parse(wert);
  if (!Number.isFinite(empfangen)) return 'unbekannt';
  const sekunden = Math.floor(Math.max(0, aktuelleServerzeit() - empfangen) / 1000);
  if (sekunden < 60) return `vor ${sekunden} ${sekunden === 1 ? 'Sekunde' : 'Sekunden'}`;
  const minuten = Math.floor(sekunden / 60);
  if (minuten < 60) return `vor ${minuten} ${minuten === 1 ? 'Minute' : 'Minuten'}`;
  const stunden = Math.floor(minuten / 60);
  const restminuten = minuten % 60;
  const stundenText = `vor ${stunden} ${stunden === 1 ? 'Stunde' : 'Stunden'}`;
  return restminuten > 0
    ? `${stundenText} ${restminuten} ${restminuten === 1 ? 'Minute' : 'Minuten'}`
    : stundenText;
}

function aktualisiereEmpfangsalter() {
  for (const anzeige of document.querySelectorAll('.empfangsalter[data-empfangen]')) {
    anzeige.textContent = `Letzter Empfang: ${empfangsalterText(anzeige.dataset.empfangen)}`;
  }
}

function auslastungText(auslastungen) {
  if (!Array.isArray(auslastungen) || auslastungen.length === 0) return 'Unbekannt';
  return auslastungen.map(wert => {
    switch (wert) {
      case 'EMPTY': return 'Leer';
      case 'HALF': return 'Halb voll';
      case 'FULL': return 'Voll';
      default: return 'Unbekannt';
    }
  }).join(' / ');
}

function auslastungStufe(auslastungen) {
  if (Array.isArray(auslastungen)) {
    // Bei mehreren Angaben zeigt der gemeinsame Balken die höchste bekannte Stufe.
    for (const stufe of ['FULL', 'HALF', 'EMPTY']) {
      if (auslastungen.includes(stufe)) return stufe;
    }
  }
  return 'UNKNOWN';
}

function leseListensortierung() {
  try {
    const gespeichert = JSON.parse(window.localStorage.getItem(SORTIERSPEICHER));
    if (gespeichert && typeof gespeichert.kriterium === 'string'
        && Object.hasOwn(SORTIERKRITERIEN, gespeichert.kriterium)
        && ['auf', 'ab'].includes(gespeichert.richtung)) {
      return { kriterium: gespeichert.kriterium, richtung: gespeichert.richtung };
    }
  } catch (fehler) {
    // Die Liste funktioniert auch bei gesperrtem oder beschädigtem Browserspeicher.
  }
  return { kriterium: 'linie', richtung: 'auf' };
}

function sortiertext(wert) {
  if (typeof wert !== 'string' && typeof wert !== 'number') return null;
  const text = String(wert).trim();
  return !text || ['unbekannt', 'unknown', '?', '-', '–', '—'].includes(text.toLocaleLowerCase('de-DE'))
    ? null : text;
}

function vergleicheSortierwerte(erster, zweiter, richtung = 1) {
  // Fehlende Angaben bleiben unabhängig von der gewählten Richtung am Ende.
  if (erster === null) return zweiter === null ? 0 : 1;
  if (zweiter === null) return -1;
  const unterschied = typeof erster === 'number' && typeof zweiter === 'number'
    ? erster - zweiter : deutscherVergleich.compare(erster, zweiter);
  return unterschied * richtung;
}

function sortierwert(fahrzeug, kriterium) {
  if (kriterium === 'auslastung') {
    const stufe = auslastungStufe(fahrzeug.auslastungen);
    return { EMPTY: 0, HALF: 1, FULL: 2 }[stufe] ?? null;
  }
  if (kriterium === 'empfang') {
    const zeit = Date.parse(fahrzeug.empfangen_um);
    // Die normale Empfangsreihenfolge beginnt mit den neuesten Meldungen.
    return Number.isFinite(zeit) ? -zeit : null;
  }
  return sortiertext(fahrzeug[kriterium]);
}

function sortierteListenFahrzeuge(fahrzeuge) {
  const { kriterium, richtung } = listensortierung;
  return [...fahrzeuge].sort((erster, zweiter) => {
    const unterschied = vergleicheSortierwerte(
      sortierwert(erster, kriterium), sortierwert(zweiter, kriterium), richtung === 'ab' ? -1 : 1
    );
    if (unterschied) return unterschied;
    // Gleichstände bleiben auch bei wechselnder Lieferreihenfolge ruhig.
    for (const merkmal of ['linie', 'ziel', 'id']) {
      const gleichstand = vergleicheSortierwerte(sortiertext(erster[merkmal]), sortiertext(zweiter[merkmal]));
      if (gleichstand) return gleichstand;
    }
    return 0;
  });
}

function zeigeListensortierung() {
  const { kriterium, richtung } = listensortierung;
  const beschriftungen = kriterium === 'auslastung' ? ['Leer zuerst', 'Voll zuerst']
    : kriterium === 'empfang' ? ['Neueste zuerst', 'Älteste zuerst'] : ['A–Z', 'Z–A'];
  const index = richtung === 'ab' ? 1 : 0;
  const beschreibung = `${SORTIERKRITERIEN[kriterium]}: ${beschriftungen[index]}. Zu ${beschriftungen[1 - index]} wechseln.`;
  sortierauswahl.value = kriterium;
  sortierrichtungText.textContent = beschriftungen[index];
  sortierknopf.dataset.richtung = richtung;
  sortierknopf.setAttribute('aria-label', beschreibung);
  sortierknopf.setAttribute('title', beschreibung);
}

function ändereListensortierung(richtungWechseln = false) {
  if (richtungWechseln) {
    listensortierung.richtung = listensortierung.richtung === 'auf' ? 'ab' : 'auf';
  } else {
    if (!Object.hasOwn(SORTIERKRITERIEN, sortierauswahl.value)) return;
    listensortierung = { kriterium: sortierauswahl.value, richtung: 'auf' };
  }
  try {
    window.localStorage.setItem(SORTIERSPEICHER, JSON.stringify(listensortierung));
  } catch (fehler) {
    // Ohne Browserspeicher bleibt die Auswahl während dieses Besuchs erhalten.
  }
  zeigeListensortierung();
  zeichneFahrzeugliste();
}

function farbeFuerVerkehrsmittel(verkehrsmittel) {
  const farben = {
    Bus: '#c53f32',
    Straßenbahn: '#f2c94c',
    'U-Bahn': '#245eb8',
    'S-Bahn': '#16744e',
    Regionalzug: '#72449a',
    Zug: '#3f5666'
  };
  return farben[verkehrsmittel] || '#8a5a00';
}

function textfarbeFuerVerkehrsmittel(verkehrsmittel) {
  return verkehrsmittel === 'Straßenbahn' ? '#1f1b00' : '#ffffff';
}

function auslastungsbalkenFuer(fahrzeug) {
  const beschriftung = html(`Auslastung: ${auslastungText(fahrzeug.auslastungen)}`);
  return `<span class="auslastungsbalken" data-auslastung="${auslastungStufe(fahrzeug.auslastungen)}" role="img" aria-label="${beschriftung}" title="${beschriftung}">
    <span class="auslastungssegment oben" aria-hidden="true"></span>
    <span class="auslastungssegment mitte" aria-hidden="true"></span>
    <span class="auslastungssegment unten" aria-hidden="true"></span>
  </span>`;
}

function linienplaketteFuer(fahrzeug) {
  return `<span class="linienplakette" style="--linienfarbe:${farbeFuerVerkehrsmittel(fahrzeug.verkehrsmittel)};--linientextfarbe:${textfarbeFuerVerkehrsmittel(fahrzeug.verkehrsmittel)}"><span class="sr-only">Linie </span>${html(fahrzeug.linie || 'unbekannt')}</span>`;
}

function kleinesSymbol(art) {
  const pfade = {
    personen: '<circle cx="9" cy="7" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3m2-17a3 3 0 0 1 0 6m2 11v-3a6 6 0 0 0-2-4"/>',
    uhr: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    pfeil: '<path d="m9 6 6 6-6 6"/>'
  };
  return `<svg class="kleines-symbol" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${pfade[art] || ''}</svg>`;
}

function schätzkürzel(fahrzeug) {
  return fahrzeug.schätzung.startsWith('Nur') ? 'FP' : 'EZ';
}

function iconFuer(fahrzeug) {
  const hatRichtung = typeof fahrzeug.richtung === 'number' && Number.isFinite(fahrzeug.richtung);
  const klasse = hatRichtung ? 'mit-richtung' : '';
  const richtung = hatRichtung ? fahrzeug.richtung : 0;
  const farbe = farbeFuerVerkehrsmittel(fahrzeug.verkehrsmittel);
  const textfarbe = textfarbeFuerVerkehrsmittel(fahrzeug.verkehrsmittel);
  const linienlänge = Array.from(String(fahrzeug.linie || '')).length;
  const durchmesser = linienlänge > 3 ? Math.min(58, 40 + Math.max(0, linienlänge - 5) * 6) : 32;
  return L.divIcon({
    className: '',
    html: `<div class="fahrzeug-symbol${fahrzeugIstFrisch(fahrzeug) ? '' : ' ältere-position'}" style="--marker-größe:${durchmesser}px">
      <div class="fahrzeug-marker ${klasse}" style="--marker-farbe:${farbe};--marker-text-farbe:${textfarbe};--richtung:${richtung}deg">${html(fahrzeug.linie)}</div>
      ${fahrzeug.schätzung ? '<span class="schätzkennzeichen" title="' + html(fahrzeug.schätzung) + '">' + schätzkürzel(fahrzeug) + '</span>' : auslastungsbalkenFuer(fahrzeug)}
    </div>`,
    iconSize: [durchmesser + 14, durchmesser],
    iconAnchor: [durchmesser / 2, durchmesser / 2],
    popupAnchor: [0, -(durchmesser / 2 + 2)]
  });
}

function haltestellenIcon() {
  return L.divIcon({
    className: '',
    html: '<div class="haltestellen-marker">H</div>',
    iconSize: [16, 16],
    iconAnchor: [8, 8],
    popupAnchor: [0, -9]
  });
}

function popupFuer(fahrzeug) {
  return `
    <div class="popup">
      <div class="popup-kopf">
        ${linienplaketteFuer(fahrzeug)}
        <strong class="popup-ziel"><span class="sr-only">Ziel: </span>${html(fahrzeug.ziel || 'Unbekannt')}</strong>
      </div>
      ${fahrzeug.schätzung ? '<strong>Transitous · ' + html(fahrzeug.schätzung) + '</strong>' : ''}
      <div class="popup-auslastung">${kleinesSymbol('personen')}<span>Auslastung: ${html(auslastungText(fahrzeug.auslastungen))}</span></div>
      <div class="popup-empfang">${kleinesSymbol('uhr')}<span class="empfangsalter" data-empfangen="${html(fahrzeug.empfangen_um)}">Letzter Empfang: ${html(empfangsalterText(fahrzeug.empfangen_um))}</span></div>
    </div>
  `;
}

function popupFuerHaltestelle(haltestelle) {
  return `
    <div class="popup">
      <strong>${html(haltestelle.name || 'Haltestelle')}</strong>
      <span>Stop-ID: ${html(haltestelle.stop_id || '')}</span>
      ${haltestelle.platform_code ? `<span>Steig: ${html(haltestelle.platform_code)}</span>` : ''}
    </div>
  `;
}

function setzeHaltestellenStatus(text) {
  if (haltestellenstatus) {
    haltestellenstatus.textContent = text;
  }
}

function haltestellenSollenSichtbarSein() {
  return Boolean(haltestellenSchalter?.checked) && karte.getZoom() >= HALTESTELLEN_MIN_ZOOM;
}

function zeichneHaltestellen() {
  haltestellenEbene.clearLayers();
  if (!haltestellenSollenSichtbarSein()) return;

  const grenzen = karte.getBounds().pad(0.2);
  let sichtbareHaltestellen = 0;
  for (const haltestelle of alleHaltestellen) {
    if (haltestelle.lat === null || haltestelle.lon === null) continue;
    const punkt = [haltestelle.lat, haltestelle.lon];
    if (!grenzen.contains(punkt)) continue;

    const marker = L.marker([haltestelle.lat, haltestelle.lon], {
      icon: haltestellenIcon(),
      keyboard: false,
      zIndexOffset: -1000
    });
    marker.bindPopup(popupFuerHaltestelle(haltestelle));
    marker.addTo(haltestellenEbene);
    sichtbareHaltestellen += 1;
  }
  setzeHaltestellenStatus(`${sichtbareHaltestellen} Haltestellen`);
}

async function ladeHaltestellenWennNoetig() {
  if (haltestellenGeladen) return true;
  if (haltestellenLaedt) return false;

  haltestellenLaedt = true;
  setzeHaltestellenStatus('Haltestellen laden');
  try {
    const haltestellen = await ladeJSON('/api/haltestellen');
    if (!Array.isArray(haltestellen)) throw new Error('Ungültige Haltestellendaten');
    alleHaltestellen = haltestellen;
    haltestellenGeladen = true;
    return true;
  } catch (fehler) {
    setzeHaltestellenStatus('Haltestellenfehler');
    hinweis.textContent = `Fehler beim Laden der Haltestellen: ${fehler}`;
    return false;
  } finally {
    haltestellenLaedt = false;
  }
}

async function aktualisiereHaltestellenEbene() {
  if (!haltestellenSchalter?.checked) {
    haltestellenEbene.clearLayers();
    setzeHaltestellenStatus('Haltestellen aus');
    return;
  }
  if (karte.getZoom() < HALTESTELLEN_MIN_ZOOM) {
    haltestellenEbene.clearLayers();
    setzeHaltestellenStatus(`Haltestellen ab Zoom ${HALTESTELLEN_MIN_ZOOM}`);
    return;
  }

  const geladen = await ladeHaltestellenWennNoetig();
  if (geladen) zeichneHaltestellen();
}

function aktuelleServerzeit() {
  if (!serverzeitAnker) return Date.now() + serverzeitVersatz;
  // Änderungen an der Geräteuhr dürfen den laufenden Pushbestand nicht altern lassen.
  return serverzeitAnker.zeit + performance.now() - serverzeitAnker.monoton;
}

function fahrzeugIstFrisch(fahrzeug) {
  return fahrzeug.status === 'aktuell'
    && aktuelleServerzeit() - Date.parse(fahrzeug.empfangen_um) < MAXIMALES_ALTER_MS;
}

function fahrzeugImZeitraum(fahrzeug) {
  if (fahrzeug.quelle === 'transitous') {
    const alter = aktuelleServerzeit() - Date.parse(fahrzeug.empfangen_um);
    return Number.isFinite(fahrzeug.lat) && Number.isFinite(fahrzeug.lon) && alter >= -5000 && alter < 60000;
  }
  if (fahrzeug.ausfallposition) return false;
  const empfangen = Date.parse(fahrzeug.empfangen_um);
  const alter = aktuelleServerzeit() - empfangen;
  return fahrzeug.quelle === 'zaepp'
    && (fahrzeug.status === 'aktuell' || (maximalesAlter > MAXIMALES_ALTER_MS && fahrzeug.status === 'veraltet'))
    && typeof fahrzeug.id === 'string' && fahrzeug.id.length > 0
    && Number.isFinite(fahrzeug.lat) && Math.abs(fahrzeug.lat) <= 90
    && Number.isFinite(fahrzeug.lon) && Math.abs(fahrzeug.lon) <= 180
    && Number.isFinite(alter) && alter >= -5000 && alter < maximalesAlter;
}

function gefilterteFahrzeuge() {
  return angezeigterBestand().filter(fahrzeug => {
    if (!fahrzeugImZeitraum(fahrzeug)) return false;
    if (linienfilter.value && fahrzeug.linie !== linienfilter.value) return false;
    if (verkehrsmittelfilter.value && fahrzeug.verkehrsmittel !== verkehrsmittelfilter.value) return false;
    return true;
  });
}

function markiereFahrzeugauswahl() {
  for (const [kennung, eintrag] of fahrzeugEinträge) {
    const ausgewählt = kennung === ausgewählteFahrzeugkennung;
    eintrag.classList.toggle('ausgewählt', ausgewählt);
    eintrag.setAttribute('aria-pressed', String(ausgewählt));
  }
}

function zentriereFahrzeug(fahrzeug, zoom = karte.getZoom()) {
  karteManuellBewegt = true;
  karte.setView([fahrzeug.lat, fahrzeug.lon], zoom, { animate: false });
  // Auf dem Handy bleibt oberhalb der eingeklappten Liste Platz für das Popup.
  if (typeof istMobileAnsicht === 'function' && istMobileAnsicht()) {
    karte.panBy([0, 64], { animate: false });
  }
}

function ohnePopupVerschiebung(marker, ausführen) {
  const popup = marker.getPopup?.();
  const autoPan = popup?.options.autoPan;
  if (popup) popup.options.autoPan = false;
  try {
    ausführen();
  } finally {
    if (popup) popup.options.autoPan = autoPan;
  }
}

function setzeBewegungspunkt(kennung, eintrag, punkt, nachführen = true) {
  ohnePopupVerschiebung(eintrag.marker, () => {
    if (nachführen && ausgewählteFahrzeugkennung === kennung && eintrag.marker.isPopupOpen()) {
      const zoom = karte.getZoom();
      // Ein einziger Kartenschritt hält Popup und Marker auch mobil zusammen.
      const mitte = typeof istMobileAnsicht === 'function' && istMobileAnsicht()
        ? karte.unproject(karte.project(punkt, zoom).add([0, 64]), zoom) : punkt;
      kartenNachführungLäuft = true;
      try {
        karte.setView(mitte, zoom, { animate: false });
        haltestellenNachführungOffen = true;
      } finally {
        kartenNachführungLäuft = false;
      }
    }
    eintrag.marker.setLatLng(punkt);
  });
}

function aktualisiereNachgeführteHaltestellen(abschließen = false) {
  if (!haltestellenNachführungOffen || document.visibilityState !== 'visible') return;
  if (!abschließen && performance.now() - letzteHaltestellenNachführung < 1000) return;
  haltestellenNachführungOffen = false;
  letzteHaltestellenNachführung = performance.now();
  aktualisiereHaltestellenEbene();
}

function entferneFahrzeugbewegung(kennung) {
  fahrzeugBewegungen.delete(kennung);
  if (!fahrzeugBewegungen.size && bewegungsRahmen !== null) {
    window.cancelAnimationFrame(bewegungsRahmen);
    bewegungsRahmen = null;
    aktualisiereNachgeführteHaltestellen(true);
  }
}

function beendeFahrzeugbewegungen() {
  if (bewegungsRahmen !== null) window.cancelAnimationFrame(bewegungsRahmen);
  bewegungsRahmen = null;
  for (const [kennung, bewegung] of fahrzeugBewegungen) {
    if (fahrzeugMarker.get(kennung) === bewegung.eintrag) {
      if (document.visibilityState !== 'visible' && kennung === ausgewählteFahrzeugkennung
          && bewegung.eintrag.marker.isPopupOpen()) nachzuholendeFahrzeugkennung = kennung;
      setzeBewegungspunkt(kennung, bewegung.eintrag, bewegung.ziel,
        document.visibilityState === 'visible');
    }
  }
  fahrzeugBewegungen.clear();
  aktualisiereNachgeführteHaltestellen(true);
}

function zeichneBewegungsrahmen(zeit) {
  bewegungsRahmen = null;
  if (document.visibilityState !== 'visible' || reduzierteBewegung?.matches) {
    beendeFahrzeugbewegungen();
    return;
  }
  for (const [kennung, bewegung] of fahrzeugBewegungen) {
    if (fahrzeugMarker.get(kennung) !== bewegung.eintrag) {
      fahrzeugBewegungen.delete(kennung);
      continue;
    }
    const fortschritt = Math.min(1, Math.max(0, (zeit - bewegung.beginn) / BEWEGUNGSDAUER_MS));
    const anteil = fortschritt * fortschritt * (3 - 2 * fortschritt);
    // Nur zwischen empfangenen Positionen überblenden, niemals weiterfahren lassen.
    const punkt = fortschritt === 1 ? bewegung.ziel : [
      bewegung.von[0] + (bewegung.ziel[0] - bewegung.von[0]) * anteil,
      bewegung.von[1] + (bewegung.ziel[1] - bewegung.von[1]) * anteil
    ];
    setzeBewegungspunkt(kennung, bewegung.eintrag, punkt);
    if (fortschritt === 1) fahrzeugBewegungen.delete(kennung);
  }
  aktualisiereNachgeführteHaltestellen(!fahrzeugBewegungen.size);
  if (fahrzeugBewegungen.size) bewegungsRahmen = window.requestAnimationFrame(zeichneBewegungsrahmen);
}

function übernehmeFahrzeugposition(fahrzeug, eintrag, frisch) {
  const ziel = [fahrzeug.lat, fahrzeug.lon];
  // Ein erneuter Bestand oder eine Statusmeldung darf einen laufenden Weg nicht neu beginnen.
  if (eintrag.zielpunkt?.[0] === ziel[0] && eintrag.zielpunkt?.[1] === ziel[1]) {
    if (!frisch && fahrzeugBewegungen.has(fahrzeug.id)) {
      setzeBewegungspunkt(fahrzeug.id, eintrag, ziel);
      entferneFahrzeugbewegung(fahrzeug.id);
    }
    return;
  }
  eintrag.zielpunkt = ziel;
  const bisher = eintrag.marker.getLatLng();
  const von = [bisher.lat, bisher.lng];
  const animieren = typeof window.requestAnimationFrame === 'function'
    && document.visibilityState === 'visible' && !reduzierteBewegung?.matches
    && frisch && eintrag.frisch
    && aktuelleServerzeit() - Date.parse(eintrag.empfangenUm) < MAXIMALES_ALTER_MS
    && karte.distance(von, ziel) <= MAXIMALE_BEWEGUNGSSTRECKE_M;
  if (animieren && (von[0] !== ziel[0] || von[1] !== ziel[1])) {
    fahrzeugBewegungen.set(fahrzeug.id, { eintrag, von, ziel, beginn: performance.now() });
    if (bewegungsRahmen === null) bewegungsRahmen = window.requestAnimationFrame(zeichneBewegungsrahmen);
  } else {
    entferneFahrzeugbewegung(fahrzeug.id);
    ohnePopupVerschiebung(eintrag.marker, () => {
      if (document.visibilityState === 'visible' && ausgewählteFahrzeugkennung === fahrzeug.id
          && eintrag.marker.isPopupOpen() && (von[0] !== ziel[0] || von[1] !== ziel[1])) {
        zentriereFahrzeug(fahrzeug);
      }
      eintrag.marker.setLatLng(ziel);
    });
  }
}

function zeigeFahrzeugAufKarte(kennung) {
  const eintrag = fahrzeugMarker.get(kennung);
  const fahrzeug = angezeigterBestand().find(fahrzeug => fahrzeug.id === kennung);
  if (!eintrag || !fahrzeug || !fahrzeugImZeitraum(fahrzeug)) return;
  ausgewählteFahrzeugkennung = kennung;
  markiereFahrzeugauswahl();
  if (typeof setzeFahrzeuglisteOffen === 'function') setzeFahrzeuglisteOffen(false);
  const punkt = eintrag.marker.getLatLng();
  zentriereFahrzeug({ lat: punkt.lat, lon: punkt.lng }, Math.max(karte.getZoom(), 15));
  eintrag.marker.openPopup();
}

function zeichneFahrzeuge(geänderteKennung = null) {
  if (typeof geänderteKennung !== 'string') geänderteKennung = null;
  const fahrzeuge = gefilterteFahrzeuge();
  const sichtbareKennungen = new Set(fahrzeuge.map(fahrzeug => fahrzeug.id));
  for (const [kennung, eintrag] of fahrzeugMarker) {
    if (!sichtbareKennungen.has(kennung)) {
      entferneFahrzeugbewegung(kennung);
      markerEbene.removeLayer(eintrag.marker);
      fahrzeugMarker.delete(kennung);
      if (ausgewählteFahrzeugkennung === kennung) ausgewählteFahrzeugkennung = null;
    }
  }
  const grenzen = [];
  for (const fahrzeug of fahrzeuge) {
    const punkt = [fahrzeug.lat, fahrzeug.lon];
    const frisch = fahrzeugIstFrisch(fahrzeug);
    const signatur = JSON.stringify([fahrzeug.linie, fahrzeug.verkehrsmittel, fahrzeug.richtung, fahrzeug.auslastungen, frisch, fahrzeug.schätzung]);
    let eintrag = fahrzeugMarker.get(fahrzeug.id);
    if (eintrag && geänderteKennung && fahrzeug.id !== geänderteKennung && eintrag.frisch === frisch) {
      grenzen.push(punkt);
      continue;
    }
    if (eintrag) {
      übernehmeFahrzeugposition(fahrzeug, eintrag, frisch);
      if (eintrag.signatur !== signatur) {
        eintrag.marker.setIcon(iconFuer(fahrzeug));
        eintrag.signatur = signatur;
      }
      ohnePopupVerschiebung(eintrag.marker, () => eintrag.marker.setPopupContent(popupFuer(fahrzeug)));
    } else {
      const marker = L.marker(punkt, { icon: iconFuer(fahrzeug), title: `Linie ${fahrzeug.linie} nach ${fahrzeug.ziel || 'unbekannt'}` });
      marker.bindPopup(popupFuer(fahrzeug), { maxWidth: 320, autoPanPaddingTopLeft: [16, 16], autoPanPaddingBottomRight: [16, 116] });
      marker.on('click', () => {
        ausgewählteFahrzeugkennung = fahrzeug.id;
        markiereFahrzeugauswahl();
        // Auch ein direkt angeklicktes Kartenfahrzeug braucht Platz für sein Popup.
        if (typeof istMobileAnsicht === 'function' && istMobileAnsicht()
            && typeof setzeFahrzeuglisteOffen === 'function') {
          setzeFahrzeuglisteOffen(false);
        }
      });
      marker.addTo(markerEbene);
      eintrag = { marker, signatur, zielpunkt: punkt };
      fahrzeugMarker.set(fahrzeug.id, eintrag);
    }
    eintrag.frisch = frisch;
    eintrag.empfangenUm = fahrzeug.empfangen_um;
    grenzen.push(punkt);
  }

  if (grenzen.length > 0 && ersteMarkerAnsicht && !karteManuellBewegt) {
    ersteMarkerAnsicht = false;
    karte.fitBounds(grenzen, { padding: [35, 35], maxZoom: 14 });
  }

  anzahl.textContent = String(fahrzeuge.length);
  const bestand = angezeigterBestand().filter(fahrzeugImZeitraum);
  gesamtanzahl.textContent = String(bestand.length);
  if (transitousVerfügbar) {
    const anzahlJeArt = new Map();
    let gesamt = 0;
    for (const fahrt of bestand) {
      if (fahrt.quelle !== 'transitous') continue;
      gesamt++;
      const zähler = anzahlJeArt.get(fahrt.verkehrsmittel) || { EZ: 0, FP: 0 };
      zähler[schätzkürzel(fahrt)]++;
      anzahlJeArt.set(fahrt.verkehrsmittel, zähler);
    }
    const aufteilung = transitousArten.map(([art, mehrzahl]) => {
      const { EZ, FP } = anzahlJeArt.get(art) || { EZ: 0, FP: 0 };
      const anzahl = EZ + FP;
      return `${anzahl} ${anzahl === 1 ? art : mehrzahl} · ${EZ} EZ / ${FP} FP`;
    });
    document.getElementById('bahnstatus').textContent =
      `Transitous · ${gesamt} ${gesamt === 1 ? 'Fahrzeug' : 'Fahrzeuge'}\n${aufteilung.join('\n')}`;
  }
  zeichneFahrzeugliste(fahrzeuge);
  if (nachzuholendeFahrzeugkennung && document.visibilityState === 'visible') {
    const kennung = nachzuholendeFahrzeugkennung;
    nachzuholendeFahrzeugkennung = null;
    const eintrag = fahrzeugMarker.get(kennung);
    // Nach einem Tabwechsel einmal aufschließen. Eine neue laufende Bewegung
    // übernimmt ihre Nachführung selbst; geschlossene oder entfernte Auswahl entfällt.
    if (kennung === ausgewählteFahrzeugkennung && eintrag?.marker.isPopupOpen()
        && !fahrzeugBewegungen.has(kennung)) {
      setzeBewegungspunkt(kennung, eintrag, eintrag.zielpunkt);
      aktualisiereNachgeführteHaltestellen(true);
    }
  }
}

function zeichneFahrzeugliste(fahrzeuge = gefilterteFahrzeuge()) {
  const listenFahrzeuge = sortierteListenFahrzeuge(fahrzeuge).slice(0, 80);
  const listenKennungen = new Set(listenFahrzeuge.map(fahrzeug => fahrzeug.id));
  for (const [kennung, eintrag] of fahrzeugEinträge) {
    if (!listenKennungen.has(kennung)) {
      eintrag.remove();
      fahrzeugEinträge.delete(kennung);
    }
  }
  for (const kind of Array.from(fahrzeugliste.children)) {
    if (!kind.dataset.fahrzeugId) kind.remove();
  }
  if (fahrzeuge.length === 0) {
    const leer = document.createElement('div');
    leer.className = 'leer';
    leer.textContent = 'Keine Fahrzeuge im gewählten Zeitraum und Filter.';
    fahrzeugliste.appendChild(leer);
    return;
  }

  for (const [index, fahrzeug] of listenFahrzeuge.entries()) {
    let eintrag = fahrzeugEinträge.get(fahrzeug.id);
    if (!eintrag) {
      eintrag = document.createElement('button');
      eintrag.type = 'button';
      eintrag.dataset.fahrzeugId = fahrzeug.id;
      eintrag.addEventListener('click', () => zeigeFahrzeugAufKarte(fahrzeug.id));
      fahrzeugEinträge.set(fahrzeug.id, eintrag);
    }
    eintrag.className = `fahrzeug${fahrzeugIstFrisch(fahrzeug) ? '' : ' ältere-position'}`;
    eintrag.setAttribute('aria-label', `Linie ${fahrzeug.linie || 'unbekannt'}, Ziel: ${fahrzeug.ziel || 'Unbekannt'}, Auslastung: ${auslastungText(fahrzeug.auslastungen)}. Auf Karte anzeigen`);
    const inhalt = `
      ${linienplaketteFuer(fahrzeug)}
      <span class="fahrzeug-ziel"><span class="sr-only">Ziel: </span>${html(fahrzeug.ziel || 'Unbekannt')}</span>
      <span class="fahrzeug-auslastung">${fahrzeug.schätzung ? html(fahrzeug.schätzung) : auslastungsbalkenFuer(fahrzeug) + '<span>Auslastung: ' + html(auslastungText(fahrzeug.auslastungen)) + '</span>'}</span>
      <span class="fahrzeug-pfeil">${kleinesSymbol('pfeil')}</span>
    `;
    if (eintrag.innerHTML !== inhalt) eintrag.innerHTML = inhalt;
    if (fahrzeugliste.children[index] !== eintrag) {
      const fokus = document.activeElement;
      fahrzeugliste.insertBefore(eintrag, fahrzeugliste.children[index] || null);
      if (fokus === eintrag) eintrag.focus({ preventScroll: true });
    }
  }
  if (fahrzeuge.length > 80) {
    const weitere = document.createElement('p');
    weitere.className = 'hinweis';
    weitere.textContent = `${fahrzeuge.length - 80} weitere Fahrzeuge auf der Karte.`;
    fahrzeugliste.appendChild(weitere);
  }
  markiereFahrzeugauswahl();
}

function entferneVeralteteFahrzeuge() {
  const aktuelleFahrzeuge = alleFahrzeuge.filter(fahrzeugImZeitraum);
  const frischeGeändert = aktuelleFahrzeuge.some(fahrzeug => {
    const eintrag = fahrzeugMarker.get(fahrzeug.id);
    return eintrag && eintrag.frisch !== fahrzeugIstFrisch(fahrzeug);
  });
  if (aktuelleFahrzeuge.length !== alleFahrzeuge.length || frischeGeändert) {
    alleFahrzeuge = aktuelleFahrzeuge;
    zeichneFahrzeuge();
  }
}

function aktualisiereStatus(status, anfrageBeginn = { zeit: Date.now(), monoton: performance.now() }, zeitAbgleichen = true) {
  const serverzeit = Date.parse(status.serverzeit);
  if (zeitAbgleichen && Number.isFinite(serverzeit)) {
    // Die Anfragezeit rechnet Transportzeit konservativ zum Alter hinzu.
    serverzeitVersatz = serverzeit - anfrageBeginn.zeit;
    serverzeitAnker = { zeit: serverzeit, monoton: anfrageBeginn.monoton };
  }
  aktualisiereAusfallanzeige(status.ausfallanzeige === true);
  datenstand.textContent = ausfallAktiv ? 'Transitous-Schätzungen' : 'Echtzeitdaten aus ZÄPP';
  positionsspeicherGestört = Boolean(status.speicherfehler);
  const verbunden = status.verbunden && status.abonniert;
  const letzterEmpfang = Date.parse(status.letzte_aktualisierung);
  const ohneLiveempfang = !Number.isFinite(letzterEmpfang)
    || serverzeit - letzterEmpfang >= status.veraltet_nach_sekunden * 1000;
  const meldungen = [verbunden ? 'Verbunden' : 'Verbindung unterbrochen'];
  if (ausfallAktiv) meldungen.push('Ersatzanzeige');
  else if (verbunden && ohneLiveempfang) meldungen.push('Keine aktuellen ZÄPP-Meldungen');
  if (positionsspeicherGestört) meldungen.push('Zwischenspeicher gestört');
  verbindungsstatus.textContent = meldungen.join(' · ');
  verbindungsstatus.classList.toggle('hinweis-chip', !verbunden || ohneLiveempfang || positionsspeicherGestört);
  feedzeit.textContent = `Letzter Empfang: ${zeitFormatieren(status.letzte_aktualisierung)}`;
  stadtfilter.textContent = status.anzeigegebiet || 'Essen und Mülheim an der Ruhr';
  hinweis.textContent = zeitraumHinweis();
}

async function ladeJSON(pfad) {
  const steuerung = new AbortController();
  const zeitlimit = window.setTimeout(() => steuerung.abort(), ANFRAGE_TIMEOUT_MS);
  try {
    const antwort = await fetch(pfad, { cache: 'no-store', signal: steuerung.signal });
    if (!antwort.ok) throw new Error(`HTTP ${antwort.status}`);
    return await antwort.json();
  } finally {
    window.clearTimeout(zeitlimit);
  }
}

function aktualisiereLinienauswahl(artGeändert = false) {
  const aktuellerWert = linienfilter.value;
  const art = verkehrsmittelfilter.value;
  const zusatzbestand = ausfallAktiv ? angezeigterBestand() : zugbestand;
  const bahnlinien = [...new Map(zusatzbestand.map(fahrt => [fahrt.verkehrsmittel + fahrt.linie, fahrt])).values()]
    .sort((a, b) => deutscherVergleich.compare(a.linie, b.linie));
  const auswahl = ausfallAktiv ? bahnlinien : alleLinien.concat(bahnlinien);
  const linien = auswahl.filter(eintrag => !art || eintrag.verkehrsmittel === art);
  const auswahlPasst = linien.some(eintrag => eintrag.linie === aktuellerWert);
  const andereArt = art && auswahl.some(eintrag => eintrag.linie === aktuellerWert) && !auswahlPasst;
  // Beim Artwechsel darf eine bisherige fremde Linie den neuen Filter nicht leeren.
  const neuerWert = !auswahlPasst && (artGeändert || andereArt) ? '' : aktuellerWert;
  linienfilter.innerHTML = '<option value="">Alle Linien</option>';
  for (const eintrag of linien) {
    const option = document.createElement('option');
    option.value = eintrag.linie;
    option.textContent = `${eintrag.linie} · ${eintrag.verkehrsmittel}`;
    linienfilter.appendChild(option);
  }
  if (neuerWert && !auswahlPasst) {
    const option = document.createElement('option');
    option.value = neuerWert;
    option.textContent = `${neuerWert} · aktuell ohne Fahrzeuge`;
    linienfilter.appendChild(option);
  }
  linienfilter.value = neuerWert;
  return neuerWert !== aktuellerWert;
}

function ändereVerkehrsmittel() {
  aktualisiereLinienauswahl(true);
  zeichneFahrzeuge();
}

async function ladeLinien(zeitraum = maximalesAlter / 1000, version = zeitraumVersion) {
  const revision = liveDatenRevision;
  const linien = await ladeJSON(`/api/linien?zeitraum=${zeitraum}`);
  if (version !== zeitraumVersion || revision !== liveDatenRevision) return;
  if (!Array.isArray(linien)) throw new Error('Ungültige Liniendaten');
  letzteLinienAktualisierung = Date.now();
  if (ausfallAktiv) return;
  alleLinien = linien;
  // Die Art kann sich während der Anfrage geändert haben; immer die aktuelle verwenden.
  if (aktualisiereLinienauswahl()) zeichneFahrzeuge();
}

function aktualisiereLinienBeiBedarf(zeitraum, version) {
  if (document.visibilityState !== 'visible') return;
  const veraltet = letzteLinienAktualisierung === 0
    || Date.now() - letzteLinienAktualisierung >= LINIEN_AKTUALISIERUNGS_INTERVALL_MS;
  if (!veraltet || laufendeLinienVersion === version
      || (letzteLinienAnfrage !== null
          && performance.now() - letzteLinienAnfrage < LINIEN_WIEDERHOLUNGS_INTERVALL_MS)) return;
  letzteLinienAnfrage = performance.now();
  laufendeLinienVersion = version;
  // Ein langsamer Linienabruf darf die nächsten Fahrzeugpositionen nicht aufhalten.
  ladeLinien(zeitraum, version).catch(() => {
    // Vorhandene Filter bleiben nutzbar; fehlgeschlagene Abrufe werden später wiederholt.
  }).finally(() => {
    if (laufendeLinienVersion === version) laufendeLinienVersion = null;
  });
}

async function aktualisieren() {
  entferneVeralteteFahrzeuge();
  if (aktualisierungLaeuft && laufendeAktualisierungsVersion === zeitraumVersion) return;
  aktualisierungLaeuft = true;
  const version = zeitraumVersion;
  const revision = liveDatenRevision;
  laufendeAktualisierungsVersion = version;
  const zeitraum = maximalesAlter / 1000;
  const anfrageBeginn = { zeit: Date.now(), monoton: performance.now() };
  try {
    const [fahrzeuge, status] = await Promise.all([
      ladeJSON(`/api/fahrzeuge?zeitraum=${zeitraum}`),
      ladeJSON(`/api/status?zeitraum=${zeitraum}`)
    ]);
    if (version !== zeitraumVersion || revision !== liveDatenRevision) return;
    if (!Array.isArray(fahrzeuge) || !status || typeof status !== 'object') {
      throw new Error('Ungültige Fahrzeugdaten');
    }
    aktualisiereStatus(status, anfrageBeginn);
    alleFahrzeuge = fahrzeuge.filter(fahrzeug => fahrzeug && fahrzeugImZeitraum(fahrzeug));
    zeichneFahrzeuge();
    aktualisiereLinienBeiBedarf(zeitraum, version);
  } catch (fehler) {
    if (version !== zeitraumVersion || revision !== liveDatenRevision) return;
    verbindungsstatus.textContent = 'Abruf unterbrochen';
    verbindungsstatus.classList.add('hinweis-chip');
    hinweis.textContent = 'Fahrzeugdaten konnten nicht geladen werden. Der Abruf wird automatisch wiederholt.';
    entferneVeralteteFahrzeuge();
  } finally {
    if (laufendeAktualisierungsVersion === version) aktualisierungLaeuft = false;
  }
}

function beendeLiveVerbindung() {
  liveVerbindung?.close();
  liveVerbindung = null;
  liveBereit = false;
}

function übernehmeLiveLinien(linien = null) {
  const eindeutige = new Map();
  for (const eintrag of (ausfallAktiv ? [] : linien || alleFahrzeuge)) {
    if (eintrag.linie) eindeutige.set(JSON.stringify([eintrag.linie, eintrag.verkehrsmittel]), {
      linie: eintrag.linie, verkehrsmittel: eintrag.verkehrsmittel
    });
  }
  const neueLinien = [...eindeutige.values()].sort((a, b) =>
    deutscherVergleich.compare(a.linie, b.linie) || deutscherVergleich.compare(a.verkehrsmittel, b.verkehrsmittel));
  if (JSON.stringify(neueLinien) !== JSON.stringify(alleLinien)) {
    alleLinien = neueLinien;
    aktualisiereLinienauswahl();
  }
  letzteLinienAktualisierung = Date.now();
}

function starteLiveVerbindung() {
  if (liveVerbindung || typeof window.EventSource !== 'function'
      || performance.now() < liveNeustartAb || document.visibilityState !== 'visible') return;
  const version = zeitraumVersion;
  const verbindungsbeginn = { zeit: Date.now(), monoton: performance.now() };
  let verbindung;
  try {
    verbindung = new window.EventSource(`/api/live?zeitraum=${maximalesAlter / 1000}`);
  } catch (fehler) {
    liveNeustartAb = performance.now() + 5000;
    return;
  }
  liveVerbindung = verbindung;
  letzterLiveEmpfang = performance.now();
  const istAktuell = () => liveVerbindung === verbindung && version === zeitraumVersion
    && document.visibilityState === 'visible';
  const empfangen = art => ereignis => {
    if (!istAktuell()) return;
    try {
      const daten = JSON.parse(ereignis.data);
      if (!daten || typeof daten.status !== 'object' || !daten.status
          || !Number.isFinite(Date.parse(daten.status.serverzeit))) throw new Error('Ungültiger Live-Status');
      if (art === 'bestand' && (!Array.isArray(daten.fahrzeuge) || !Array.isArray(daten.linien))) {
        throw new Error('Ungültiger Live-Bestand');
      }
      if (art !== 'bestand' && !liveBereit) throw new Error('Live-Bestand fehlt');
      if (art === 'fahrzeug' && (typeof daten.id !== 'string'
          || (daten.fahrzeug !== null && (!daten.fahrzeug || daten.fahrzeug.id !== daten.id)))) {
        throw new Error('Ungültiges Live-Fahrzeug');
      }
      if (serverzeitAnker && Date.parse(daten.status.serverzeit) > aktuelleServerzeit() + 5000) {
        // Manche Geräte pausieren ihre monotone Uhr im Standby. Dann neu abgleichen,
        // statt zukünftige Positionen wegzufiltern oder den Empfang künstlich zu verjüngen.
        beendeLiveVerbindung();
        liveNeustartAb = 0;
        aktualisiereSichtbareSeite();
        return;
      }
      liveDatenRevision++;
      letzterLiveEmpfang = performance.now();
      // Die kurze HTTP-Anfrage kalibriert die Uhr. Gepufferte Push-Nachrichten
      // dürfen ihren älteren Sendezeitpunkt nicht nachträglich als „jetzt“ setzen.
      aktualisiereStatus(daten.status, verbindungsbeginn, serverzeitAnker === null);
      if (art === 'bestand') {
        alleFahrzeuge = daten.fahrzeuge.filter(fahrzeug => fahrzeug && fahrzeugImZeitraum(fahrzeug));
        übernehmeLiveLinien(daten.linien);
        zeichneFahrzeuge();
        liveBereit = true;
      } else if (art === 'fahrzeug') {
        const bisher = alleFahrzeuge.find(fahrzeug => fahrzeug.id === daten.id);
        if (daten.fahrzeug && bisher
            && Date.parse(daten.fahrzeug.empfangen_um) < Date.parse(bisher.empfangen_um)) return;
        alleFahrzeuge = alleFahrzeuge.filter(fahrzeug => fahrzeug.id !== daten.id);
        if (daten.fahrzeug && fahrzeugImZeitraum(daten.fahrzeug)) alleFahrzeuge.push(daten.fahrzeug);
        übernehmeLiveLinien();
        zeichneFahrzeuge(daten.id);
      } else {
        entferneVeralteteFahrzeuge();
      }
    } catch (fehler) {
      beendeLiveVerbindung();
      liveNeustartAb = performance.now() + 5000;
      aktualisiereSichtbareSeite();
    }
  };
  for (const art of ['bestand', 'fahrzeug', 'status']) verbindung.addEventListener(art, empfangen(art));
  verbindung.addEventListener('error', () => {
    if (!istAktuell()) return;
    liveBereit = false;
    if (verbindung.readyState === 2) {
      beendeLiveVerbindung();
      liveNeustartAb = performance.now() + 5000;
    }
    aktualisiereSichtbareSeite();
  });
}

async function aktualisiereSichtbareSeite() {
  if (document.visibilityState !== 'visible') {
    beendeFahrzeugbewegungen();
    beendeLiveVerbindung();
    return;
  }
  ladeZugverkehr();
  if (liveVerbindung && performance.now() - letzterLiveEmpfang > LIVE_STILLE_MS) beendeLiveVerbindung();
  if (liveBereit) return;
  if (aktualisierungLaeuft && laufendeAktualisierungsVersion === zeitraumVersion) return;
  const version = zeitraumVersion;
  await aktualisieren();
  if (version === zeitraumVersion) starteLiveVerbindung();
}

function aktualisierePositionsalter() {
  if (zugbestand.some(fahrt => !fahrzeugImZeitraum(fahrt))
      || ersatzverkehr.some(fahrt => !fahrzeugImZeitraum(fahrt))) {
    zugbestand = zugbestand.filter(fahrzeugImZeitraum);
    ersatzverkehr = ersatzverkehr.filter(fahrzeugImZeitraum);
    aktualisiereLinienauswahl();
    zeichneFahrzeuge();
  }
  const vorher = alleFahrzeuge.length;
  entferneVeralteteFahrzeuge();
  aktualisiereEmpfangsalter();
  if (liveBereit && alleFahrzeuge.length !== vorher) übernehmeLiveLinien();
}

function aktualisiereKartengroesse() {
  window.clearTimeout(groessenTimer);
  groessenTimer = window.setTimeout(() => {
    karte.invalidateSize({ pan: false });
    aktualisiereHaltestellenEbene();
  }, 120);
}

linienfilter.addEventListener('change', zeichneFahrzeuge);
sortierauswahl.addEventListener('change', () => ändereListensortierung());
sortierknopf.addEventListener('click', () => ändereListensortierung(true));
verkehrsmittelfilter.addEventListener('change', ändereVerkehrsmittel);
haltestellenSchalter?.addEventListener('change', aktualisiereHaltestellenEbene);
zeitraumregler.addEventListener('input', ändereZeitraum);
karte.on('zoomend moveend', () => {
  if (!kartenNachführungLäuft) aktualisiereHaltestellenEbene();
});
karte.on('popupopen', aktualisiereEmpfangsalter);
window.addEventListener('resize', aktualisiereKartengroesse);
window.addEventListener('pageshow', aktualisiereSichtbareSeite);
window.addEventListener('pagehide', () => {
  beendeFahrzeugbewegungen();
  beendeLiveVerbindung();
});
document.addEventListener('visibilitychange', aktualisiereSichtbareSeite);
reduzierteBewegung?.addEventListener('change', () => {
  if (reduzierteBewegung.matches) beendeFahrzeugbewegungen();
});

zeigeListensortierung();
zeigeZeitraum();
aktualisiereHaltestellenEbene();
aktualisiereSichtbareSeite();
window.setTimeout(() => karte.invalidateSize({ pan: false }), 100);
window.setTimeout(() => karte.invalidateSize({ pan: false }), 900);
setInterval(aktualisiereSichtbareSeite, AKTUALISIERUNGS_INTERVALL_MS);
setInterval(aktualisierePositionsalter, 1000);

// © 2025 - 2026 Erik Schauer, do1ffe@darc.de
