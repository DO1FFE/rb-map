(() => {
  'use strict';
  const liste = document.getElementById('fahrtzielliste');
  const hinweis = document.getElementById('aktualisierungshinweis');
  const neuzielschalter = document.getElementById('neuzielschalter');
  const zielanzahl = document.getElementById('zielanzahl');
  const zielanzahltext = document.getElementById('zielanzahltext');
  const zielüberschrift = document.getElementById('zielüberschrift');
  const ziellisteleer = document.getElementById('ziellisteleer');
  const neuziellisteleer = document.getElementById('neuziellisteleer');
  const filterspeicherschlüssel = 'rb-nur-neue-ziele';
  const einträge = new Map(Array.from(liste.children, element => [element.dataset.ziel, {
    element, liniensignatur: JSON.stringify(Array.from(element.querySelectorAll('.linieneintrag'),
      zeile => [zeile.dataset.linie, zeile.dataset.empfangen || null, zeile.dataset.maximum || null]))
  }]));
  let laufenderAbruf = null;
  let nurNeueZiele = false;
  try {
    nurNeueZiele = window.localStorage.getItem(filterspeicherschlüssel) === 'true';
  } catch {
    // Bei gesperrtem Browserspeicher bleibt der Filter weiterhin bedienbar.
  }
  let serverzeit = Date.parse(liste.dataset.serverzeit);
  let zeitanker = performance.now();
  const maximumsignaturen = new WeakMap();
  const zeitformat = new Intl.DateTimeFormat('de-DE', {
    timeZone: 'Europe/Berlin', day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
  });

  function formatiereEmpfangszeit(wert) {
    const teile = Object.fromEntries(zeitformat.formatToParts(new Date(wert))
      .map(teil => [teil.type, teil.value]));
    return `${teile.day}.${teile.month}.${teile.year}, ${teile.hour}:${teile.minute}:${teile.second} Uhr`;
  }

  function gültigeEmpfangszeit(wert) {
    return wert === null || (typeof wert === 'string'
      && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(wert)
      && Number.isFinite(Date.parse(wert)));
  }

  function aktualisiereZielfilter() {
    const schalterstellung = String(nurNeueZiele);
    if (neuzielschalter.getAttribute('aria-checked') !== schalterstellung) {
      neuzielschalter.setAttribute('aria-checked', schalterstellung);
      neuzielschalter.querySelector('.neufilter-zustand').textContent = nurNeueZiele ? 'Ein' : 'Aus';
    }
    let sichtbar = 0;
    let fokusAusgeblendet = false;
    const fokus = document.activeElement;
    for (const { element } of einträge.values()) {
      const ausblenden = nurNeueZiele && !element.classList.contains('ziel-neu');
      if (ausblenden && !element.hidden && element.contains(fokus)) fokusAusgeblendet = true;
      element.hidden = ausblenden;
      if (!ausblenden) sichtbar += 1;
    }
    const gesamt = einträge.size;
    const anzahltext = nurNeueZiele
      ? `von ${gesamt} ${gesamt === 1 ? 'Fahrtziel' : 'Fahrtzielen'}`
      : gesamt === 1 ? 'Fahrtziel' : 'Fahrtziele';
    const überschrift = nurNeueZiele ? 'Neue Ziele auf einen Blick' : 'Alle Ziele auf einen Blick';
    // Unveränderte Zähler nicht sekündlich erneut an Hilfstechnologien melden.
    if (zielanzahl.textContent !== String(sichtbar)) zielanzahl.textContent = String(sichtbar);
    if (zielanzahltext.textContent !== anzahltext) zielanzahltext.textContent = anzahltext;
    if (zielüberschrift.textContent !== überschrift) zielüberschrift.textContent = überschrift;
    liste.hidden = sichtbar === 0;
    ziellisteleer.hidden = gesamt !== 0;
    neuziellisteleer.hidden = !nurNeueZiele || gesamt === 0 || sichtbar !== 0;
    // Läuft das gerade bediente Ziel ab, bleibt die Tastaturbedienung erreichbar.
    if (fokusAusgeblendet) neuzielschalter.focus({ preventScroll: true });
  }

  let fristtimer;
  function aktualisiereNeumarkierungen() {
    // Die Geräteuhr beeinflusst die 24-Stunden-Frist nicht. Auch bei einem
    // ausgefallenen Abruf läuft die letzte belegte Serverzeit stetig weiter.
    window.clearTimeout(fristtimer);
    let nächsteFrist = Infinity;
    const jetzt = serverzeit + Math.max(0, performance.now() - zeitanker);
    for (const { element } of einträge.values()) {
      const empfang = element.dataset.ersterEmpfang;
      const alter = jetzt - Date.parse(empfang);
      const einmaligVon = Date.parse(element.dataset.einmaligVon);
      const einmaligBis = Date.parse(element.dataset.einmaligBis);
      for (const frist of [Date.parse(empfang), Date.parse(empfang) + 86400000, einmaligVon, einmaligBis]) {
        if (frist > jetzt && frist < nächsteFrist) nächsteFrist = frist;
      }
      const einmalig = Number.isFinite(einmaligVon) && einmaligBis - einmaligVon === 86400000
        && jetzt >= einmaligVon && jetzt < einmaligBis;
      const neu = einmalig || (Number.isFinite(alter) && alter >= 0 && alter < 86400000);
      element.classList.toggle('ziel-neu', neu);
      const marke = element.querySelector('.zielneumarke');
      marke.hidden = !neu;
      // Nachmarkieren behauptet keinen bislang unbekannten ersten Empfang.
      const titel = einmalig
        ? `Einmalig als neu markiert bis: ${formatiereEmpfangszeit(element.dataset.einmaligBis)}`
        : empfang ? `Erstmals empfangen: ${formatiereEmpfangszeit(empfang)}` : '';
      if (titel && marke.title !== titel) marke.title = titel;
      else if (!titel) marke.removeAttribute('title');
    }
    aktualisiereZielfilter();
    if (Number.isFinite(nächsteFrist)) {
      fristtimer = window.setTimeout(aktualisiereNeumarkierungen, Math.min(2147483647, Math.ceil(nächsteFrist - jetzt)));
    }
  }

  function setzeErstenEmpfang(element, empfang) {
    const wert = empfang || '';
    if (element.dataset.ersterEmpfang === wert) return;
    element.dataset.ersterEmpfang = wert;
  }

  function setzeEinmaligeMarkierung(element, markierung) {
    const von = markierung?.von || '';
    const bis = markierung?.bis || '';
    if (element.dataset.einmaligVon !== von) element.dataset.einmaligVon = von;
    if (element.dataset.einmaligBis !== bis) element.dataset.einmaligBis = bis;
  }

  function aktualisiereAbfahrtsmaximum(element, wert, linien, empfangszeiten) {
    const anzeige = element.querySelector('.abfahrtsmaximum');
    if (!anzeige) return;
    const signatur = JSON.stringify([wert, linien.map(linie => [linie, empfangszeiten[linie]])]);
    if (maximumsignaturen.get(anzeige) === signatur) return;
    const inhalt = document.createDocumentFragment();
    if (wert !== null) {
      const kopf = document.createElement('span');
      kopf.className = 'maximumwert';
      kopf.textContent = `Höchster Wert: ${wert} ${wert === '1' ? 'Minute' : 'Minuten'}`;
      inhalt.appendChild(kopf);
      for (const linie of linien) {
        const zeile = document.createElement('span');
        zeile.className = 'maximumlinie';
        zeile.dataset.linie = linie;
        zeile.textContent = `Linie ${linie} · `;
        const empfang = empfangszeiten[linie];
        if (empfang !== null) {
          zeile.appendChild(document.createTextNode('Zuletzt gemeldet: '));
          const zeit = document.createElement('time');
          zeit.dateTime = empfang;
          zeit.textContent = formatiereEmpfangszeit(empfang);
          zeile.appendChild(zeit);
        } else {
          zeile.appendChild(document.createTextNode('Letzter Empfang noch unbekannt'));
        }
        inhalt.append(document.createTextNode(' '), zeile);
      }
      if (linien.length === 0) {
        const leer = document.createElement('span');
        leer.className = 'maximumleer';
        leer.textContent = 'Linie noch unbekannt';
        inhalt.append(document.createTextNode(' '), leer);
      }
    }
    anzeige.replaceChildren(inhalt);
    anzeige.hidden = wert === null;
    maximumsignaturen.set(anzeige, signatur);
  }

  function erstelleZieleintrag(ziel) {
    const element = document.createElement('li');
    element.dataset.ziel = ziel;
    const details = document.createElement('details');
    details.className = 'zieldetails';
    const name = document.createElement('summary');
    name.className = 'zielname';
    const beschriftung = document.createElement('span');
    beschriftung.className = 'zielbeschriftung';
    beschriftung.textContent = ziel;
    if (ziel === 'Abfahrt in … Minuten') {
      const maximum = document.createElement('small');
      maximum.className = 'abfahrtsmaximum';
      maximum.hidden = true;
      beschriftung.appendChild(maximum);
    }
    const neumarke = document.createElement('span');
    neumarke.className = 'zielneumarke';
    neumarke.textContent = 'Neu · 24h';
    neumarke.hidden = true;
    name.append(beschriftung, neumarke);
    const inhalt = document.createElement('div');
    inhalt.className = 'zieldetails-inhalt';
    const erklärung = document.createElement('p');
    erklärung.className = 'linienhinweis';
    erklärung.textContent = ziel === 'Abfahrt in … Minuten'
      ? 'Eigener höchster Minutenwert je Linie. Die letzte Meldung mit diesem Wert steht jeweils dabei; neueste zuerst.'
      : 'Gemeldete Linien, dauerhaft gesammelt. Zuletzt gemeldete Linie zuerst.';
    const linienliste = document.createElement('div');
    linienliste.className = 'linienliste';
    linienliste.setAttribute('role', 'list');
    linienliste.setAttribute('aria-label', 'Gespeicherte Linien');
    const leer = document.createElement('p');
    leer.className = 'linienleer';
    leer.textContent = 'Noch keine Linie zu diesem Ziel gespeichert.';
    inhalt.append(erklärung, linienliste, leer);
    details.append(name, inhalt);
    element.appendChild(details);
    return { element, liniensignatur: null };
  }

  function aktualisiereEinträge(daten) {
    const fokus = document.activeElement;
    const zielnamen = new Set(daten.ziele);
    let nächstePosition = liste.firstElementChild;
    for (const ziel of daten.ziele) {
      let eintrag = einträge.get(ziel);
      if (!eintrag) {
        eintrag = erstelleZieleintrag(ziel);
        einträge.set(ziel, eintrag);
      }
      setzeErstenEmpfang(eintrag.element, daten.erster_empfang_je_ziel[ziel]);
      setzeEinmaligeMarkierung(eintrag.element, daten.einmalige_markierung_je_ziel[ziel]);
      if (ziel === 'Abfahrt in … Minuten') {
        aktualisiereAbfahrtsmaximum(eintrag.element, daten.höchste_abfahrtsminuten,
          daten.linien_zum_abfahrtsmaximum, daten.letzter_empfang_je_maximumlinie);
      }
      const linien = daten.linien_je_ziel[ziel];
      const empfangszeiten = daten.letzter_empfang_je_ziellinie[ziel];
      const abfahrtsgruppe = ziel === 'Abfahrt in … Minuten';
      const neu = JSON.stringify(linien.map(linie => abfahrtsgruppe
        ? [linie, daten.abfahrtsmaximum_je_linie[linie].empfangen_um, daten.abfahrtsmaximum_je_linie[linie].minuten]
        : [linie, empfangszeiten[linie], null]));
      if (neu !== eintrag.liniensignatur) {
        const linienliste = eintrag.element.querySelector('.linienliste');
        const inhalt = document.createDocumentFragment();
        for (const linie of linien) {
          const maximum = abfahrtsgruppe ? daten.abfahrtsmaximum_je_linie[linie] : null;
          const empfang = abfahrtsgruppe ? maximum.empfangen_um : empfangszeiten[linie];
          const zeile = document.createElement('div');
          zeile.className = 'linieneintrag';
          zeile.setAttribute('role', 'listitem');
          zeile.dataset.linie = linie;
          zeile.dataset.empfangen = empfang || '';
          if (abfahrtsgruppe) zeile.dataset.maximum = maximum.minuten ?? '';
          const marke = document.createElement('span');
          marke.className = 'linienmarke';
          marke.textContent = linie;
          zeile.appendChild(marke);
          if (abfahrtsgruppe) {
            const höchstwert = document.createElement('p');
            höchstwert.className = 'linienmaximum';
            höchstwert.textContent = maximum.minuten === null ? 'Höchster Minutenwert noch unbekannt.'
              : `Höchster Wert: ${maximum.minuten} ${maximum.minuten === '1' ? 'Minute' : 'Minuten'}`;
            zeile.appendChild(höchstwert);
          }
          const empfangshinweis = document.createElement('p');
          empfangshinweis.className = 'linienempfang';
          if (empfang !== null) {
            empfangshinweis.textContent = abfahrtsgruppe ? 'Zuletzt mit diesem Wert gemeldet: ' : 'Zuletzt gemeldet: ';
            const zeit = document.createElement('time');
            zeit.dateTime = empfang;
            zeit.textContent = formatiereEmpfangszeit(empfang);
            empfangshinweis.appendChild(zeit);
          } else {
            empfangshinweis.textContent = 'Letzter Empfang noch unbekannt.';
          }
          zeile.appendChild(empfangshinweis);
          inhalt.appendChild(zeile);
        }
        linienliste.replaceChildren(inhalt);
        linienliste.hidden = linien.length === 0;
        eintrag.element.querySelector('.linienleer').hidden = linien.length !== 0;
        eintrag.liniensignatur = neu;
      }
      // Bestehende Details und Zusammenfassungen behalten ihren offenen Zustand.
      // Neue Ziele werden an der passenden Stelle ergänzt, ohne Nachbarn neu aufzubauen.
      if (eintrag.element !== nächstePosition) liste.insertBefore(eintrag.element, nächstePosition);
      nächstePosition = eintrag.element.nextElementSibling;
    }
    for (const [ziel, eintrag] of einträge) {
      if (!zielnamen.has(ziel)) {
        eintrag.element.remove();
        einträge.delete(ziel);
      }
    }
    if (fokus instanceof HTMLElement && liste.contains(fokus) && document.activeElement !== fokus) {
      fokus.focus({ preventScroll: true });
    }
  }

  function zeigeMeldung(kennung, text) {
    const element = document.getElementById(kennung);
    element.textContent = text;
    element.hidden = !text;
  }

  async function aktualisiereFahrtziele() {
    if (document.visibilityState !== 'visible' || laufenderAbruf) return;
    const steuerung = new AbortController();
    laufenderAbruf = steuerung;
    const zeitlimit = window.setTimeout(() => steuerung.abort(), 8000);
    try {
      const antwort = await fetch('/api/fahrtziele', { cache: 'no-store', signal: steuerung.signal });
      if (!antwort.ok) throw new Error('Fahrtziele konnten nicht geladen werden');
      const daten = await antwort.json();
      if (!Array.isArray(daten.ziele) || !daten.ziele.every(ziel => typeof ziel === 'string')
          || !daten.status || !Number.isFinite(Date.parse(daten.status.serverzeit))
          || typeof daten.dauerhaft !== 'boolean') throw new Error('Ungültige Fahrtzielliste');
      if (!daten.erster_empfang_je_ziel || typeof daten.erster_empfang_je_ziel !== 'object'
          || Array.isArray(daten.erster_empfang_je_ziel)
          || Object.keys(daten.erster_empfang_je_ziel).length !== daten.ziele.length
          || !daten.ziele.every(ziel => Object.hasOwn(daten.erster_empfang_je_ziel, ziel)
            && gültigeEmpfangszeit(daten.erster_empfang_je_ziel[ziel]))) {
        throw new Error('Ungültige erste Empfangszeiten');
      }
      const einmaligeMarkierungen = daten.einmalige_markierung_je_ziel;
      if (!einmaligeMarkierungen || typeof einmaligeMarkierungen !== 'object'
          || Array.isArray(einmaligeMarkierungen)
          || Object.keys(einmaligeMarkierungen).length !== daten.ziele.length
          || !daten.ziele.every(ziel => {
            if (!Object.hasOwn(einmaligeMarkierungen, ziel)) return false;
            const markierung = einmaligeMarkierungen[ziel];
            return markierung === null || (typeof markierung === 'object'
              && !Array.isArray(markierung) && Object.keys(markierung).length === 2
              && typeof markierung.von === 'string' && gültigeEmpfangszeit(markierung.von)
              && typeof markierung.bis === 'string' && gültigeEmpfangszeit(markierung.bis)
              && Date.parse(markierung.bis) - Date.parse(markierung.von) === 86400000);
          })) {
        throw new Error('Ungültige einmalige Markierungsfristen');
      }
      if (daten.höchste_abfahrtsminuten !== null && (typeof daten.höchste_abfahrtsminuten !== 'string'
          || !/^(?:0|[1-9][0-9]*)$/.test(daten.höchste_abfahrtsminuten))) {
        throw new Error('Ungültiger höchster Minutenwert');
      }
      if (!Array.isArray(daten.linien_zum_abfahrtsmaximum)
          || !daten.linien_zum_abfahrtsmaximum.every(linie => typeof linie === 'string' && linie.trim())
          || new Set(daten.linien_zum_abfahrtsmaximum).size !== daten.linien_zum_abfahrtsmaximum.length
          || (daten.höchste_abfahrtsminuten === null && daten.linien_zum_abfahrtsmaximum.length !== 0)) {
        throw new Error('Ungültige Linien zum höchsten Minutenwert');
      }
      if (!daten.letzter_empfang_je_maximumlinie || typeof daten.letzter_empfang_je_maximumlinie !== 'object'
          || Array.isArray(daten.letzter_empfang_je_maximumlinie)
          || Object.keys(daten.letzter_empfang_je_maximumlinie).length !== daten.linien_zum_abfahrtsmaximum.length
          || !daten.linien_zum_abfahrtsmaximum.every(linie => Object.hasOwn(daten.letzter_empfang_je_maximumlinie, linie)
            && gültigeEmpfangszeit(daten.letzter_empfang_je_maximumlinie[linie]))) {
        throw new Error('Ungültige Empfangszeiten zum höchsten Minutenwert');
      }
      if (!daten.linien_je_ziel || typeof daten.linien_je_ziel !== 'object'
          || Array.isArray(daten.linien_je_ziel) || new Set(daten.ziele).size !== daten.ziele.length
          || !daten.ziele.every(ziel => Object.hasOwn(daten.linien_je_ziel, ziel)
            && Array.isArray(daten.linien_je_ziel[ziel])
            && daten.linien_je_ziel[ziel].every(linie => typeof linie === 'string' && linie.trim())
            && new Set(daten.linien_je_ziel[ziel]).size === daten.linien_je_ziel[ziel].length)) {
        throw new Error('Ungültige Linienzuordnung');
      }
      if (!daten.letzter_empfang_je_ziellinie || typeof daten.letzter_empfang_je_ziellinie !== 'object'
          || Array.isArray(daten.letzter_empfang_je_ziellinie)
          || !daten.ziele.every(ziel => Object.hasOwn(daten.letzter_empfang_je_ziellinie, ziel)
            && daten.letzter_empfang_je_ziellinie[ziel]
            && typeof daten.letzter_empfang_je_ziellinie[ziel] === 'object'
            && !Array.isArray(daten.letzter_empfang_je_ziellinie[ziel])
            && daten.linien_je_ziel[ziel].every(linie => Object.hasOwn(daten.letzter_empfang_je_ziellinie[ziel], linie)
              && gültigeEmpfangszeit(daten.letzter_empfang_je_ziellinie[ziel][linie])))) {
        throw new Error('Ungültige Empfangszeiten');
      }
      const abfahrtslinien = Object.hasOwn(daten.linien_je_ziel, 'Abfahrt in … Minuten')
        ? daten.linien_je_ziel['Abfahrt in … Minuten'] : [];
      const linienmaxima = daten.abfahrtsmaximum_je_linie;
      if (!linienmaxima || typeof linienmaxima !== 'object' || Array.isArray(linienmaxima)
          || Object.keys(linienmaxima).length !== abfahrtslinien.length
          || !abfahrtslinien.every(linie => {
            if (!Object.hasOwn(linienmaxima, linie)) return false;
            const maximum = linienmaxima[linie];
            return maximum && typeof maximum === 'object' && !Array.isArray(maximum)
              && Object.hasOwn(maximum, 'minuten') && Object.hasOwn(maximum, 'empfangen_um')
              && (maximum.minuten === null || (typeof maximum.minuten === 'string'
                && /^(?:0|[1-9][0-9]*)$/.test(maximum.minuten)))
              && gültigeEmpfangszeit(maximum.empfangen_um)
              && (maximum.minuten !== null || maximum.empfangen_um === null);
          })) {
        throw new Error('Ungültige Höchstwerte je Linie');
      }
      serverzeit = Date.parse(daten.status.serverzeit);
      zeitanker = performance.now();
      liste.dataset.serverzeit = daten.status.serverzeit;
      aktualisiereEinträge(daten);
      aktualisiereNeumarkierungen();
      const zeit = document.getElementById('zielstand');
      zeit.dateTime = daten.status.serverzeit;
      zeit.textContent = new Date(daten.status.serverzeit).toLocaleString('de-DE', {
        timeZone: 'Europe/Berlin', day: '2-digit', month: '2-digit', year: 'numeric',
        hour: '2-digit', minute: '2-digit', second: '2-digit'
      }) + ' Uhr';
      zeigeMeldung('zielverbindung', daten.status.verbunden && daten.status.abonniert ? ''
        : 'Datenverbindung unterbrochen. Bereits gespeicherte Ziele bleiben erhalten.');
      zeigeMeldung('zielspeicherstatus', daten.status.speicherfehler
        ? 'Der dauerhafte Speicher meldet eine Störung. Neue Ziele und Linien sind möglicherweise noch nicht gesichert.'
        : daten.dauerhaft ? '' : 'Die dauerhafte Speicherung ist deaktiviert. Ziele und Linien bleiben nur während der Laufzeit erhalten.');
      hinweis.textContent = 'Die Anzeige aktualisiert sich alle 30 Sekunden.';
    } catch {
      if (document.visibilityState === 'visible') {
        hinweis.textContent = 'Aktualisierung unterbrochen. Der vorhandene Stand bleibt sichtbar; der Abruf wird erneut versucht.';
      }
    } finally {
      window.clearTimeout(zeitlimit);
      laufenderAbruf = null;
    }
  }

  neuzielschalter.addEventListener('click', () => {
    nurNeueZiele = !nurNeueZiele;
    try {
      window.localStorage.setItem(filterspeicherschlüssel, String(nurNeueZiele));
    } catch {
      // Auch ohne Speicherberechtigung gilt die Auswahl für die offene Seite.
    }
    aktualisiereNeumarkierungen();
  });
  aktualisiereNeumarkierungen();
  neuzielschalter.hidden = false;
  window.setInterval(aktualisiereFahrtziele, 30000);
  document.addEventListener('visibilitychange', () => {
    aktualisiereNeumarkierungen();
    if (document.visibilityState === 'visible') aktualisiereFahrtziele();
    else laufenderAbruf?.abort();
  });
  window.addEventListener('pageshow', ereignis => {
    aktualisiereNeumarkierungen();
    if (ereignis.persisted) aktualisiereFahrtziele();
  });
  window.addEventListener('pagehide', () => laufenderAbruf?.abort());
})();

// © 2026 Erik Schauer, do1ffe@darc.de
