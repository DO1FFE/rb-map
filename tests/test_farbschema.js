'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const skript = fs.readFileSync(path.join(__dirname, '../static/farbschema.js'), 'utf8');

function umgebung(optionen = {}) {
  const zustand = {
    wert: optionen.gespeichert ?? null, schreibvorgänge: [], fensterereignisse: {},
    dokumentereignisse: {}, systemereignisse: {}, schalterereignisse: {},
    schalter: { attribute: {}, title: '' }, farbe: null
  };
  zustand.schalter.setAttribute = (name, wert) => { zustand.schalter.attribute[name] = wert; };
  zustand.schalter.addEventListener = (name, funktion) => { zustand.schalterereignisse[name] = funktion; };
  const speicher = {
    getItem(schlüssel) {
      assert.equal(schlüssel, 'rb-farbschema');
      if (optionen.lesefehler) throw new Error('Speicher gesperrt');
      return zustand.wert;
    },
    setItem(schlüssel, wert) {
      assert.equal(schlüssel, 'rb-farbschema');
      if (optionen.schreibfehler) throw new Error('Kein Speicherplatz');
      zustand.wert = wert;
      zustand.schreibvorgänge.push(wert);
    }
  };
  const systemabfrage = { matches: Boolean(optionen.systemDunkel) };
  if (optionen.alteSystemabfrage) {
    systemabfrage.addListener = funktion => { zustand.systemereignisse.change = funktion; };
  } else {
    systemabfrage.addEventListener = (name, funktion) => { zustand.systemereignisse[name] = funktion; };
  }
  const dokument = {
    documentElement: { dataset: {}, style: {} }, readyState: optionen.sofortBereit ? 'complete' : 'loading',
    querySelector(auswahl) {
      assert.equal(auswahl, 'meta[name="theme-color"]');
      return { setAttribute(name, wert) { assert.equal(name, 'content'); zustand.farbe = wert; } };
    },
    getElementById(kennung) {
      assert.equal(kennung, 'farbschemaschalter');
      return optionen.ohneSchalter ? null : zustand.schalter;
    },
    addEventListener(name, funktion, einstellungen) {
      assert.equal(einstellungen.once, true);
      zustand.dokumentereignisse[name] = funktion;
    }
  };
  const fenster = {
    get localStorage() {
      if (optionen.speicherzugriffGesperrt) throw new Error('Speicherzugriff gesperrt');
      return speicher;
    },
    addEventListener(name, funktion) { zustand.fensterereignisse[name] = funktion; }
  };
  if (!optionen.ohneSystemabfrage) {
    fenster.matchMedia = abfrage => {
      assert.equal(abfrage, '(prefers-color-scheme: dark)');
      return systemabfrage;
    };
  }
  vm.runInNewContext(skript, { window: fenster, document: dokument });
  zustand.wurzel = dokument.documentElement;
  zustand.bereit = () => zustand.dokumentereignisse.DOMContentLoaded?.();
  zustand.klicken = () => zustand.schalterereignisse.click();
  zustand.systemWechseln = dunkel => {
    systemabfrage.matches = dunkel;
    zustand.systemereignisse.change?.({ matches: dunkel });
  };
  zustand.tabÄnderung = (wert, schlüssel = 'rb-farbschema', bereich = speicher) => {
    zustand.fensterereignisse.storage({ key: schlüssel, newValue: wert, storageArea: bereich });
  };
  return zustand;
}

test('Die Systemdarstellung und Browserfarbe stehen schon vor DOMContentLoaded fest', () => {
  for (const dunkel of [false, true]) {
    const prüfung = umgebung({ systemDunkel: dunkel });
    assert.equal(prüfung.wurzel.dataset.farbschema, dunkel ? 'dunkel' : 'hell');
    assert.equal(prüfung.wurzel.style.colorScheme, dunkel ? 'dark' : 'light');
    assert.equal(prüfung.farbe, dunkel ? '#111b20' : '#f4f6f3');
    assert.equal(prüfung.schalterereignisse.click, undefined);
    prüfung.bereit();
    assert.equal(prüfung.schalter.attribute['aria-checked'], String(dunkel));
    assert.equal(prüfung.schalter.title, dunkel ? 'Helle Darstellung einschalten' : 'Dunkle Darstellung einschalten');
    assert.deepEqual(prüfung.schreibvorgänge, []);
  }
});

test('Eine gespeicherte Wahl hat Vorrang vor späteren Systemwechseln', () => {
  for (const farbschema of ['hell', 'dunkel']) {
    const prüfung = umgebung({ gespeichert: farbschema, systemDunkel: farbschema === 'hell' });
    prüfung.bereit();
    prüfung.systemWechseln(false);
    prüfung.systemWechseln(true);
    assert.equal(prüfung.wurzel.dataset.farbschema, farbschema);
    assert.deepEqual(prüfung.schreibvorgänge, []);
  }
});

test('Ohne gültige gespeicherte Wahl folgt die Darstellung auch später dem System', () => {
  for (const gespeichert of [null, '', 'dark', 'Dunkel', 'ungültig']) {
    const prüfung = umgebung({ gespeichert });
    prüfung.bereit();
    prüfung.systemWechseln(true);
    assert.equal(prüfung.wurzel.dataset.farbschema, 'dunkel');
    assert.equal(prüfung.schalter.attribute['aria-checked'], 'true');
    prüfung.systemWechseln(false);
    assert.equal(prüfung.wurzel.dataset.farbschema, 'hell');
  }
});

test('Der Schalter speichert beide Richtungen und erhält die Wahl beim nächsten Aufruf', () => {
  const prüfung = umgebung({ sofortBereit: true });
  prüfung.klicken();
  assert.equal(prüfung.wert, 'dunkel');
  assert.equal(prüfung.wurzel.dataset.farbschema, 'dunkel');
  assert.equal(prüfung.schalter.attribute['aria-checked'], 'true');
  assert.equal(umgebung({ gespeichert: prüfung.wert }).wurzel.dataset.farbschema, 'dunkel');
  prüfung.systemWechseln(true);
  prüfung.systemWechseln(false);
  assert.equal(prüfung.wurzel.dataset.farbschema, 'dunkel');
  prüfung.klicken();
  assert.equal(prüfung.wert, 'hell');
  assert.equal(prüfung.schalter.attribute['aria-checked'], 'false');
  assert.deepEqual(prüfung.schreibvorgänge, ['dunkel', 'hell']);
});

test('Gesperrter oder voller Browserspeicher verhindert den Schalter nicht', () => {
  for (const fehler of ['speicherzugriffGesperrt', 'lesefehler', 'schreibfehler']) {
    const prüfung = umgebung({ [fehler]: true, systemDunkel: true });
    prüfung.bereit();
    assert.equal(prüfung.wurzel.dataset.farbschema, 'dunkel');
    prüfung.klicken();
    assert.equal(prüfung.wurzel.dataset.farbschema, 'hell');
    prüfung.systemWechseln(false);
    prüfung.systemWechseln(true);
    assert.equal(prüfung.wurzel.dataset.farbschema, 'hell');
  }
});

test('Andere Tabs übernehmen die Wahl und nach Löschen wieder die Systempräferenz', () => {
  const prüfung = umgebung({ systemDunkel: true });
  prüfung.bereit();
  prüfung.tabÄnderung('hell');
  assert.equal(prüfung.wurzel.dataset.farbschema, 'hell');
  assert.equal(prüfung.schalter.attribute['aria-checked'], 'false');
  prüfung.systemWechseln(false);
  prüfung.systemWechseln(true);
  assert.equal(prüfung.wurzel.dataset.farbschema, 'hell');
  prüfung.tabÄnderung(null);
  assert.equal(prüfung.wurzel.dataset.farbschema, 'dunkel');
  prüfung.tabÄnderung('hell');
  prüfung.tabÄnderung(null, null);
  assert.equal(prüfung.wurzel.dataset.farbschema, 'dunkel');
  prüfung.tabÄnderung('hell');
  prüfung.tabÄnderung('ungültig');
  assert.equal(prüfung.wurzel.dataset.farbschema, 'dunkel');
  assert.deepEqual(prüfung.schreibvorgänge, []);
});

test('Fremde Speicherschlüssel und Sitzungsspeicher verändern die Darstellung nicht', () => {
  const prüfung = umgebung({ gespeichert: 'hell' });
  prüfung.tabÄnderung('dunkel', 'fremde-einstellung');
  prüfung.tabÄnderung('dunkel', 'rb-farbschema', {});
  prüfung.tabÄnderung(null, null, {});
  assert.equal(prüfung.wurzel.dataset.farbschema, 'hell');
});

test('Ältere Systemabfragen und fehlende optionale Browserfunktionen bleiben bedienbar', () => {
  const ältereAbfrage = umgebung({ alteSystemabfrage: true, ohneSchalter: true });
  ältereAbfrage.bereit();
  ältereAbfrage.systemWechseln(true);
  assert.equal(ältereAbfrage.wurzel.dataset.farbschema, 'dunkel');
  const ohneAbfrage = umgebung({ ohneSystemabfrage: true, sofortBereit: true });
  assert.equal(ohneAbfrage.wurzel.dataset.farbschema, 'hell');
  ohneAbfrage.klicken();
  assert.equal(ohneAbfrage.wurzel.dataset.farbschema, 'dunkel');
});

// © 2026 Erik Schauer, do1ffe@darc.de
