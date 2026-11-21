const mobilAbfrage = typeof window.matchMedia === 'function'
  ? window.matchMedia('(max-width: 900px)')
  : null;
const fahrzeugbereich = document.getElementById('fahrzeugbereich');
const listenumschalter = document.getElementById('listenumschalter');
const listeninhalt = document.getElementById('listeninhalt');
const infoknopf = document.getElementById('infoknopf');
const infobereich = document.getElementById('infobereich');
const infoschliessen = document.getElementById('infoschliessen');
const zeitraummenü = document.getElementById('zeitraummenü');
let mobileListeOffen = false;
let listenbewegung = null;
let klickUnterdrücktBis = 0;

function istMobileAnsicht() {
  return mobilAbfrage ? mobilAbfrage.matches : window.innerWidth <= 900;
}

function aktualisiereListenansicht() {
  if (!fahrzeugbereich || !listenumschalter || !listeninhalt) return;
  const offen = !istMobileAnsicht() || mobileListeOffen;
  if (!offen && listeninhalt.contains(document.activeElement)) {
    listenumschalter.focus({ preventScroll: true });
  }
  fahrzeugbereich.dataset.zustand = offen ? 'offen' : 'zu';
  listenumschalter.setAttribute('aria-expanded', String(offen));
  listenumschalter.setAttribute('aria-label', offen ? 'Fahrzeugliste schließen' : 'Fahrzeugliste öffnen');
  listeninhalt.inert = !offen;
  listeninhalt.setAttribute('aria-hidden', String(!offen));
}

// Auch die Fahrzeugauswahl kann die mobile Liste vor dem Zentrieren einklappen.
function setzeFahrzeuglisteOffen(offen) {
  mobileListeOffen = Boolean(offen);
  aktualisiereListenansicht();
}

function schließeZeitraum(fokusZurück = false) {
  if (!zeitraummenü?.open) return;
  const fokusImMenü = zeitraummenü.contains(document.activeElement);
  zeitraummenü.open = false;
  if (fokusZurück || fokusImMenü) {
    zeitraummenü.querySelector('summary')?.focus({ preventScroll: true });
  }
}

function setzeInformationenOffen(offen, fokusZurück = false) {
  if (!infobereich || !infoknopf) return;
  const fokusImBereich = infobereich.contains(document.activeElement);
  if (offen) schließeZeitraum();
  infobereich.hidden = !offen;
  infoknopf.setAttribute('aria-expanded', String(offen));
  if (offen) {
    infoschliessen?.focus({ preventScroll: true });
  } else if (fokusZurück || fokusImBereich) {
    infoknopf.focus({ preventScroll: true });
  }
}

listenumschalter?.addEventListener('click', ereignis => {
  if (!istMobileAnsicht()) return;
  // Ein Ziehen erzeugt auf Touchgeräten zusätzlich einen Klick. Tastaturklicks
  // (detail === 0) bleiben auch unmittelbar nach einer Geste bedienbar.
  if (ereignis.detail !== 0 && Date.now() < klickUnterdrücktBis) {
    ereignis.preventDefault();
    return;
  }
  setzeFahrzeuglisteOffen(!mobileListeOffen);
});

listenumschalter?.addEventListener('pointerdown', ereignis => {
  if (!istMobileAnsicht() || ereignis.isPrimary === false || ereignis.button !== 0) return;
  listenbewegung = { kennung: ereignis.pointerId, startY: ereignis.clientY, verschoben: false };
  listenumschalter.setPointerCapture(ereignis.pointerId);
});

listenumschalter?.addEventListener('pointermove', ereignis => {
  if (!listenbewegung || listenbewegung.kennung !== ereignis.pointerId) return;
  if (Math.abs(ereignis.clientY - listenbewegung.startY) >= 8) {
    listenbewegung.verschoben = true;
    if (ereignis.cancelable) ereignis.preventDefault();
  }
});

listenumschalter?.addEventListener('pointerup', ereignis => {
  if (!listenbewegung || listenbewegung.kennung !== ereignis.pointerId) return;
  const verschiebung = ereignis.clientY - listenbewegung.startY;
  const wurdeVerschoben = listenbewegung.verschoben || Math.abs(verschiebung) >= 8;
  listenbewegung = null;
  if (listenumschalter.hasPointerCapture(ereignis.pointerId)) {
    listenumschalter.releasePointerCapture(ereignis.pointerId);
  }
  if (!wurdeVerschoben) return;
  klickUnterdrücktBis = Date.now() + 700;
  if (ereignis.cancelable) ereignis.preventDefault();
  if (Math.abs(verschiebung) >= 40) setzeFahrzeuglisteOffen(verschiebung < 0);
});

function verwerfeListenbewegung(ereignis) {
  if (listenbewegung?.kennung === ereignis.pointerId) listenbewegung = null;
}

listenumschalter?.addEventListener('pointercancel', verwerfeListenbewegung);
listenumschalter?.addEventListener('lostpointercapture', verwerfeListenbewegung);

infoknopf?.addEventListener('click', () => {
  setzeInformationenOffen(Boolean(infobereich?.hidden), true);
});
infoschliessen?.addEventListener('click', () => setzeInformationenOffen(false, true));

zeitraummenü?.addEventListener('toggle', () => {
  if (zeitraummenü.open && infobereich && !infobereich.hidden) setzeInformationenOffen(false);
});

document.addEventListener('click', ereignis => {
  if (infobereich && !infobereich.hidden
      && !infobereich.contains(ereignis.target) && !infoknopf?.contains(ereignis.target)) {
    setzeInformationenOffen(false);
  }
  if (zeitraummenü?.open && !zeitraummenü.contains(ereignis.target)) schließeZeitraum();
});

document.addEventListener('keydown', ereignis => {
  if (ereignis.key !== 'Escape') return;
  if (infobereich && !infobereich.hidden) {
    ereignis.preventDefault();
    setzeInformationenOffen(false, true);
  } else if (zeitraummenü?.open) {
    ereignis.preventDefault();
    schließeZeitraum(true);
  } else if (istMobileAnsicht() && mobileListeOffen
      && fahrzeugbereich?.contains(document.activeElement)) {
    ereignis.preventDefault();
    setzeFahrzeuglisteOffen(false);
  }
});

function ändereBildschirmgröße() {
  listenbewegung = null;
  aktualisiereListenansicht();
  // Die Karte übernimmt die Größe der Arbeitsfläche; das Blatt liegt darüber.
  if (typeof aktualisiereKartengroesse === 'function') aktualisiereKartengroesse();
}

if (mobilAbfrage?.addEventListener) {
  mobilAbfrage.addEventListener('change', ändereBildschirmgröße);
} else if (mobilAbfrage?.addListener) {
  mobilAbfrage.addListener(ändereBildschirmgröße);
} else {
  window.addEventListener('resize', ändereBildschirmgröße);
}

aktualisiereListenansicht();

// © 2026 Erik Schauer, do1ffe@darc.de
