(() => {
  'use strict';

  const speicherschlüssel = 'rb-farbschema';
  let speicher = null;
  let ausdrücklicheWahl = null;
  let systemabfrage = null;
  let schalter = null;

  function gültigesFarbschema(wert) {
    return wert === 'hell' || wert === 'dunkel' ? wert : null;
  }

  try {
    speicher = window.localStorage;
    ausdrücklicheWahl = gültigesFarbschema(speicher.getItem(speicherschlüssel));
  } catch {
    // Die Darstellung funktioniert auch bei gesperrtem Browserspeicher.
  }

  try {
    if (typeof window.matchMedia === 'function') {
      systemabfrage = window.matchMedia('(prefers-color-scheme: dark)');
    }
  } catch {
    // Ohne Systemauskunft bleibt die helle Darstellung der Ausgangswert.
  }

  function aktualisiereFarbschema() {
    const farbschema = ausdrücklicheWahl || (systemabfrage?.matches ? 'dunkel' : 'hell');
    const dunkel = farbschema === 'dunkel';
    document.documentElement.dataset.farbschema = farbschema;
    document.documentElement.style.colorScheme = dunkel ? 'dark' : 'light';
    document.querySelector('meta[name="theme-color"]')?.setAttribute(
      'content', dunkel ? '#111b20' : '#f4f6f3'
    );
    if (schalter) {
      schalter.setAttribute('aria-checked', String(dunkel));
      schalter.title = dunkel ? 'Helle Darstellung einschalten' : 'Dunkle Darstellung einschalten';
    }
  }

  function verbindeSchalter() {
    schalter = document.getElementById('farbschemaschalter');
    schalter?.addEventListener('click', () => {
      ausdrücklicheWahl = document.documentElement.dataset.farbschema === 'dunkel' ? 'hell' : 'dunkel';
      try {
        speicher?.setItem(speicherschlüssel, ausdrücklicheWahl);
      } catch {
        // Die gewählte Darstellung gilt trotz Speicherfehler für diesen Seitenaufruf.
      }
      aktualisiereFarbschema();
    });
    aktualisiereFarbschema();
  }

  function systemwechsel() {
    if (ausdrücklicheWahl === null) aktualisiereFarbschema();
  }

  if (systemabfrage?.addEventListener) {
    systemabfrage.addEventListener('change', systemwechsel);
  } else if (systemabfrage?.addListener) {
    systemabfrage.addListener(systemwechsel);
  }

  window.addEventListener('storage', ereignis => {
    if (ereignis.key !== speicherschlüssel && ereignis.key !== null) return;
    if (ereignis.storageArea && ereignis.storageArea !== speicher) return;
    ausdrücklicheWahl = ereignis.key === null ? null : gültigesFarbschema(ereignis.newValue);
    aktualisiereFarbschema();
  });

  // Dieses Skript steht vor den Styles: Das erste sichtbare Bild nutzt bereits die Wahl.
  aktualisiereFarbschema();
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', verbindeSchalter, { once: true });
  } else {
    verbindeSchalter();
  }
})();

// © 2026 Erik Schauer, do1ffe@darc.de
