# Handytest Phase 2A

Revision 0 · 2026-11-26 · Status: Testanleitung · löst keine frühere Datei ab

Die APK ist eine automatisch mit einem Debug-Zertifikat signierte Test-App. Erst nach dem
Review auf dem eigenen Gerät testen. Es werden keine Eingaben gespeichert;
beim Schließen gehen sie verloren. Die App braucht keine Internetverbindung.

Die Zahlen unten sind absichtlich einfache Testzahlen, keine Charakterwerte.
Die erwarteten Ergebnisse stammen aus den abgenommenen Kernpfadfällen und
OPB-10. Nicht den eigenen Spielstand auf diese Beispielzahlen ändern.

## Gemeinsame Auswahl

1. Charakter Elyms wählen, Profil „Eigener Wertevergleich“. Ark darf unbekannt
   bleiben: Hier werden eingegebene Gesamtwerte verglichen, keine Ark-Kurve.
2. Leistungstyp Schaden, Skalierung ANG. Krit und Bruch jeweils „nein“,
   Zyklusreaktion „keine“. Weiter.
3. Unter aktuelle Werte den Gesamtwert 100 eintragen. In der Gruppe Boni
   ausdrücklich „kein Bonus (0)“ drücken. Weiter.
4. Unter aktuelles/neues Teil in Skalierung und Boni jeweils ausdrücklich „kein Bonus (0)“
   drücken. Dann nur die unten genannten Felder ändern. Ein leeres Feld ist
   kein Nullwert. Die beiden Prozent-Skalierungsfelder bleiben ausdrücklich 0.

## Drei Vergleiche

| Fall | Eingaben | Erwartung | Vertragsquelle |
|---|---|---|---|
| 1 | aktuelles Teil: skalierender flacher Wert 10; neues Teil: 20 | Besser; Verhältnis 1,100000000; Gesamtänderung +10 | KP01_UNUSED_BAD_MASTER / unveränderter OPB-05-Faktorpfad, 100 → 110 |
| 2 | Zur Auswahl zurück. Krit „ja“. Aktuell Krit-Rate 50, Krit-Schaden 100. aktuelles/neues Teil: flacher Wert jeweils 10; Krit-Rate 0 → 10; Krit-Schaden 0 → 0. | Besser; Verhältnis 1,066666667 | KP04_CRIT_WEIGHT |
| 3 | Wieder Krit „nein“. Aktuell Gesamtwert 100. aktuelles Teil flacher Wert 100; neues Teil 0. Alle Bonusfelder ausdrücklich 0. | Schlechter; Verhältnis 0,000000000; kein Fehlerdialog | KP04_AFTER_ZERO |

Zusätzlich prüfen: Vor/Zurück behält Werte. Ein geleertes relevantes Bonusfeld
zeigt ein unbestimmtes Ergebnis und eine konkrete Hilfe; bekannte Teilwerte
und Änderungen bleiben sichtbar. Ein nicht relevantes Krit-Feld darf bei
Krit „nein“ nicht als Pflichtfeld erscheinen. Ark unter Lv80 zeigt einen
unbekannten Grundwert, keine geschätzte Kurve. Guide 1.4 ist für 1.5 ungeprüft.

Bitte Gerät/Android-Version, Lesbarkeit und die drei sichtbaren Ergebnisse
notieren. Dieser Handytest ist noch kein durch den Builder erbrachter Beleg.


## Ergänzung 2A-1: Tausenderpunkt und Ergebnisansicht

Im Feld „Gesamt-ANG mit aktuellem Teil“ absichtlich `2.560` eingeben.
Direkt an diesem Feld muss stehen: „Bitte ohne Tausenderpunkt eingeben,
z. B. 2560 – oder Komma für Nachkommastellen“. Es darf nicht als 2,56
übernommen werden. Bekannte Teileänderungen bleiben im Ergebnis sichtbar.
Mit `2560` korrigieren. Dezimalzahlen mit Komma, z. B. `1,5`;
auch `1.5` wird mit einer konkreten Komma-Hilfe abgewiesen.

Das Ergebnis beginnt mit Urteil, Verhältnis und geänderten Werten. „Einzelwerte
anzeigen“ öffnet die Details; „Auch Nullen und unveränderte Werte anzeigen“
macht alle gespeicherten Eingaben sichtbar. Bei einem unbestimmten Ergebnis
bleiben relevante Nullwerte, fehlende Angaben und Eingabehilfen bereits in der
Zusammenfassung sichtbar. Ein-/Ausklappen darf das Urteil nicht ändern.
Die normale App zeigt keine Schrift-Testzeile.

## Ergänzung 2A-2

Die alte Debug-App einmal deinstallieren: Die neue Test-APK verwendet den
festen Projektschlüssel. Künftige Test-APKs sollen sich darüber installieren
lassen. Keine gespeicherten Nutzerdaten vorhanden; Eingaben gelten je Sitzung.

- Kurzer Tipp ins Feld: Tastatur bleibt offen, Feld sichtbar über der Tastatur.
- Komma erreichbar; „Fertig“ schließt die Tastatur; Wischen scrollt weiterhin.
- Jede Auswahlliste öffnen, nach unten wischen und letzten Eintrag wählen.
  Alle Einträge müssen erreichbar sein, die Liste bleibt im Bildschirm.
  „Abbrechen“ behält die bisherige Wahl. Charaktere sind nach Namen sortiert.
- Absichtlich in Schritt 2 „kein Bonus (0)“ weglassen: „Was fehlt“ steht oben.
  „Zu Schritt 2“ führt zurück, bisherige Eingaben bleiben erhalten.
- 2,560 zeigt „übernommen als 2,56“; 2 560 zeigt „übernommen als 2560“;
  1 5 erhält Feldhilfe und wird nicht zu 15.
- Kiwi statt altem Platzhalter als App-Symbol prüfen.
- Die drei bisherigen Vergleichsfälle erneut prüfen. Samsung-Tastatur und
  Gerätesystem notieren; Emulator-Ergebnis ersetzt diesen Gerätetest nicht.


## Ergänzung 2A-3

- Das signierte Test-Update über 2A-2 installieren, ohne die App zu deinstallieren.
- ANG und Krit wählen. In Schritt 3 auch das unterste Feldpaar antippen und ausfüllen.
- Bei offener Tastatur nacheinander nach unten, nach oben und links/rechts wechseln.
  Die Tastatur bleibt offen, und jeder Wert landet im gewählten Feld. Dasselbe
  Feld zweimal kurz antippen; danach weitertippen. Mit Samsung-Tastatur prüfen.
- Einseitige Feldhilfe auslösen: Beide Eingabefelder bleiben oben bündig.
- Ark-Level mit und ohne gewählte Ark: 80,8 / 80.8 / 80 8 / 80ü8 / 80😝8 /
  0 / 81 / -1 / abc müssen eine unmittelbare Hilfe zeigen. 080 / 80 / 1 und
  leer sind zulässig. Ein ungültiges Level sperrt keine unabhängige Rechnung.
- In ein normales Zahlenfeld 25😝60 einfügen: Hilfe, keine Übernahme, kein Absturz.
- Debug öffnen, Touch-Diagnose aktivieren, einige Eingaben machen und einen
  Bericht exportieren. Nach dem Datenschutzhinweis das System-Teilen-Menü oder
  „In Downloads speichern“ benutzen. Die lesbare Datei muss Eingaben, Auswahl,
  Fokus/Tastatur, Touch-Verbraucher und das Ergebnis enthalten. Kein automatischer
  Versand. „Protokoll leeren“ muss zunächst eine Rückfrage zeigen.

### Dauern im Debug-Bericht (Ergänzung)

- Auf dem Samsung in Schritt 1 die zeitweise träge Auswahl mehrfach benutzen,
  anschließend zwei Berichte exportieren. Der zweite enthält auch die abgeschlossene
  Dauer des ersten Exports. Im Bericht stehen die langsamsten 10 Vorgänge in ms;
  über 100 ms wird LANGSAM markiert. Noch nichts optimieren.
- Gemessen werden Seitenaufbau je Schritt, Listenaufbereitung/-aufbau/-öffnung,
  Berechnung und Export. Touch-Zeit beginnt bei Zustellung an die App und endet
  am ersten GL-Bildwechsel nach einer beobachteten Reaktion. Das ist eine
  Näherung und keine Messung der physischen Anzeige auf dem Gerät.


## Ergänzung 2A-4

- Signiertes Test-Update über 2A-3 installieren, ohne Deinstallation. Display auf
  120 Hz stellen; Samsung-Tastatur und Energiesparmodus im Bericht notieren.
- In allen vier Schritten und jeder Auswahlliste langsam und schnell scrollen.
  Beginnt die Bewegung beim ersten Fingerzug? Ist sie „flüssig wie das Rad“?
  Ja/nein und die betroffene Stelle notieren. CI-Emulator ersetzt diesen Test nicht.
- Knöpfe/Felder kurz antippen, dann auf einem Feld wischen: sofort sichtbare
  Rückmeldung, beim Wischen kein Fokus und keine Tastatur. Weiter/Zurück und
  „kein Bonus (0)“ mehrfach benutzen; Werte und Feldhilfen müssen erhalten bleiben.
- Unterstes Feld bei offener Tastatur erreichen; es steht knapp darüber, ohne
  große Leerfläche. Zwischen links/rechts/oben/unten wechseln. Tastatur schließen:
  zusätzlicher Platz verschwindet. Touch-Diagnose muss das endgültige Feld nennen.
- Kiwi-Kopf, vier Schritte, markierte Auswahl, Ergebnis-Karten und aufklappbare
  Einzelwerte prüfen. Bei „Unentscheidbar“ bleiben „Was fehlt“, bekannte Werte
  und Erklärungen sichtbar. Umlaute, Pfeile und Häkchen lesbar?
- Anschließend den standardmäßig gewählten Kurzbericht exportieren. Er enthält
  Scroll-Bildzeiten, getrennte Tipp-Rückmeldung/Aktion und die langsamsten zehn
  Vorgänge. Unter 200 KB ist das Ziel; „Vollständig“ bleibt auswählbar.
- Bildrate am Gerät: Median mindestens 96 % der tatsächlich aktiven Frequenz
  (bei 120 Hz mindestens 115 fps), unter 2 % verpasste Bilder. Angaben sind
  GL-Bildwechsel-Näherungen, keine Messung physischer Pixel. Frequenzwechsel
  und nicht belastbare Werte werden als ungeprüft ausgewiesen.

## Ergänzung 2A-5

- Signiertes Test-Update über den installierten 2A-5-Schritt-1-Stand (oder 2A-4) installieren, ohne Deinstallation.
- Je zehn normale Tipps auf Weiter, „kein Bonus (0)“ und eine Auswahl:
  zählen, wie viele beim ersten Mal reagieren (z. B. 10/10).
  Auch 300–400 ms halten und den Finger dabei leicht zittern lassen.
- Auf einem Feld/Knopf über die Systemschwelle wischen: kein Fokus,
  keine Tastatur und keine Knopfaktion; Scrollen folgt dem Finger.
- In den Schritten 1–4 scrollen, auf Aussetzer achten, dann den Kurzbericht
  exportieren. Er enthält je Berührung TAP/SWIPE, Strecke, Dauer und Slop.
- Erste Scroll-Bewegung wird jetzt ab Überschreiten der Systemschwelle gemessen;
  die Zeit ab erster Fingerbewegung bleibt separat im vollständigen Bericht.
- In Schritt 1–4 bei 120 Hz wiederholt hinunter und zurück scrollen. Ziel bleibt
  mindestens 115 fps Median und unter 2 % verpasste Bilder. Display-Abfragen
  dürfen während einer Geste nicht vorkommen. Der vollständige Bericht enthält
  gepufferte Bildzeiten sowie Widget-/Canvas-Zahlen je angezeigter Seite;
  der Kurzbericht fasst sie zusammen. Die CPU-Bilddaten bleiben im aktuellen
  Lauf im Speicher: Den vollständigen Bericht vor dem Schließen exportieren
  (Zusammenfassungen für 100 Gesten, Rohbilder für die letzten 5 Gesten). Frequenzwechsel bleiben als ungeprüft markiert.
- Kiwi links und Titel/Untertitel daneben gemeinsam mittig prüfen.
- Der Samsung-Schritt-1-Test vom 2026-11-28 ist bestanden; dieser neue Build
  braucht nach dem Review die Scroll-/Update-Gegenprobe auf demselben Gerät.


## Ergänzung 2A-6

- Erst nach Review: signiertes Update über 2A-5 installieren, nicht deinstallieren.
- Normalmodus: je fünf Wischgesten in Schritt 1–4 und in zwei Listen
  durchführen, darunter die Ark-Auswahl mit echten Daten. Diese zeigt derzeit
  bereits alle 51 Arks, weil die Charakter-Typzuordnung fehlt. Nicht mit den
  300 synthetischen Ark-Zeilen des Belastungstests verwechseln.
  Ziel am Samsung bleibt: mindestens 115 fps bei 120 Hz, unter 2 % verpasste
  Bilder und p95 höchstens 10 ms. Ergebnisse der CI ersetzen das nicht.
- Ark-Liste: alle Arks mit Typ, alte Daten sichtbar als „1.4 ungeprüft“.
  Es gibt noch keinen Charakter-Typfilter. Letzten Eintrag auswählen und
  abbrechen prüfen; nach Scrollen darf kein anderer Eintrag gewählt werden.
- „Alte Daten ansehen“: Ark-Levelwerte, Sets, Module und Kassetten sind reine
  Referenzen. Quellen, genaue Werte und Hinweise durchscrollen. Nichts daraus
  wird automatisch in Eingaben oder Berechnung übernommen.
- Debug → Belastungstest (nur Test-Build): 300 Ark-Zeilen und 100 Teile-Zeilen
  bis zum letzten Eintrag durchscrollen. Diese Einträge sind keine Spieldaten.
  Zusatzfelder an/aus: Schritt 3 enthält drei Feldgruppen. Danach dieselben
  fünf Gesten je Schritt/Liste im Belastungsmodus wiederholen; echte Eingaben
  müssen gleich bleiben. Ziel: höchstens 1 Prozentpunkt mehr verpasste Bilder
  als im Normalmodus.
- Dezimalfelder: Zahlentastatur mit Vorzeichen/Dezimalfunktion. Der sichtbare
  Kommaknopf neben dem Feld muss auch bei fehlender Kommataste funktionieren.
  1,5 und -1,5 eingeben; 2.560 muss sichtbar bleiben und Hilfe zu Tausenderpunkten
  zeigen, niemals still 2,56 ergeben. Auch Einfügen von 1.5 prüfen (Komma-Hilfe).
- Ark-Level: ganze Zahl, 80 gültig. 80,8 / 80.8 / 80 8 / 80ü8 / Emoji als
  eingefügter Text erzeugen einen Hinweis direkt am Feld, auch ohne gewählte Ark.
- Bei offener Tastatur zwischen Zahlenfeldern wechseln: kein Schließen/Flackern.
  Den vollständigen Bericht mit getrennten GC-, Eingabe-, Clock-, Layout-/Textur-
  und nicht zugeordneten Zeiten vor dem Beenden exportieren. Keine Optimierung
  aus einzelnen AVDSwiftShader-Bildraten als Samsung-Erfolg übernehmen.

- Vollständigen Bericht für Normal- und Belastungsblock getrennt exportieren.
  Für eine gezielte Prüfung einer Seite/Liste direkt nach deren fünf Gesten
  exportieren: Nur die letzten fünf Gesten behalten Rohbildprofile; ältere
  Gesten bleiben als Zusammenfassungen erhalten. Vor dem Beenden exportieren.


## Ergänzung 2A-7 – Schritt 1

- Nach Review als Update über 2A-6 installieren, nicht deinstallieren.
- Die zusätzlichen Komma-Knöpfe neben Zahlenfeldern sind entfernt.
- Komma und Punkt sind Dezimalzeichen. 1,5 / 1.5 / -1.5 eingeben.
  Bei 2.560 steht noch während der Eingabe „übernommen als 2,56“; nach Fertig
  bzw. Feldwechsel muss das Feld 2,56 anzeigen. Keine Tausendertrennzeichen.
- 1.234.567 und 1,2.3 müssen direkt am betroffenen Feld einen Hinweis zeigen.
  Andere bekannte Werte/Deltas dürfen deshalb nicht verschwinden.
- Leer lassen bleibt unbekannt, nicht still0. Ark-Level bleibt eine Ganzzahl;
  Dezimalzeichen/Emoji beim Level bleiben feldlokale Hinweise.
- 1.05 langsam tippen: keine Null darf beim Tippen verschwinden. Nach Fertig1,05.
- Zwischen Feldern bei geöffneter Samsung-Tastatur wechseln; kein Flackern und
  kein verlorener erster Tastendruck. Rohdaten bei Startfehlern vollständig sichern.
- Dieser Abschnitt behauptet noch keinen Erfolg der späteren Bildtakt-/GPU-
  Varianten. Schalter-Kombinationen werden mit dem vollständigen2A7-Stand ergänzt.


## Phase 2A-7 Schritt 1b – Eingabe-Diagnose (H02 noch offen)

Erst nach Review auf dem Samsung prüfen. Der korrigierte native Eingabepfad hält den vollständigen Feldtext und
die Auswahl im Android-Editor; Kivy bleibt die sichtbare Oberfläche. Die
Ereignisspur protokolliert weiterhin die tatsächlichen IME-Aufrufe. Der
Samsung-Mehrfachtipp ist erst nach dem Gerätetest als behoben nachgewiesen. In einem Feld für einen aktuellen Bonus nacheinander:
1. `1.5` zügig über die Samsung-Taste `.-` tippen.
2. Nach dem Punkt kurz warten, dann die nächste Ziffer tippen.
3. Den vorläufigen Punkt über dieselbe Taste durch Minus ersetzen.
4. `2560.`, `.6`, `-.5` tippen und jeweils das Feld verlassen/Fertig drücken.
5. Einen negativen Teilwert prüfen: Feldhinweis, keine unmögliche Rechnung.

Danach im Debug-Menü **Vollständigen Bericht** wählen und die Berichtsdatei
exportieren. Nur dieser enthält die gesamte rohe InputConnection-/SDL-Spur.
Aktuelle Gesamtboni mit ungeklärter Vorzeichenregel zeigen bei Minus
„Vorzeichen ungeprüft“. Noch keine Messung der Varianten aus Schritt 2–4.


### Zusätzliche H02-Gegenprobe: bereits gefülltes Feld

Erst nach Review mit dem dafür gehashten neuen Build testen:
- Einen aktuellen Bonus auf 15 setzen, Fertig, dasselbe Feld erneut öffnen.
- Am Ende 6 anhängen, wieder mit vorhandenem Wert einen Punkt und eine
  weitere Ziffer anhängen; Anzeige und beabsichtigte Eingabe vergleichen.
- Eine vorhandene Ziffer löschen und einen markierten Bereich ersetzen.
- Den Cursor mitten in die Zahl setzen und dort Punkt/Ziffer einfügen.
- Zwischen zwei unterschiedlich gefüllten Feldern wechseln; Änderungen
  dürfen weder im falschen Feld noch doppelt erscheinen.

Für den Samsung-Befund zusätzlich das zügige und das verzögerte Tippen mit der Samsung-Taste für Punkt/Minus
prüfen, einschließlich des absichtlichen Wechsels Punkt zu Minus. Danach
**Vollständigen Bericht** exportieren. Beim normalen Weitertippen soll der Punkt stehen bleiben. Der absichtliche
Wechsel vom Punkt zum Minus muss ebenfalls funktionieren. Performance-Varianten 2–4 sind noch
nicht Bestandteil dieses Eingabe-Zwischenstands.


## Phase 2A-7 Schritte 2–4 – aktueller Varianten-Teststand

Dieser Abschnitt ergänzt die historischen Eingabe-Zwischenstände oben.
Erst nach Review; Paket/Hash laut Lieferung, keine Release-Freigabe.

### Eingabe zuerst

Als Update installieren, nicht deinstallieren. Samsung-Taste Punkt/Minus:
zehnmal zügig 1.5, Punkt mit Pause, Punkt absichtlich durch Minus ersetzen.
Kein stilles 15, sichtbarer Text entspricht der beabsichtigten Eingabe.
Ein mit 15 befülltes Feld schließen/erneut fokussieren, NICHT erst leeren:
6 anhängen, Punkt+6 anhängen, löschen, markieren/ersetzen, Cursor in die Mitte.
Zwischen zwei befüllten Feldern bei offener Tastatur wechseln. Keine verlorene,
doppelte oder im falschen Feld landende Eingabe, kein Tastaturflackern.
2560. →2560, .6 →0,6, -.5 →-0,5 bei erlaubtem aktuellem Bonus;
2.560 bedeutet sichtbar 2,56, kein Tausendertrennzeichen. Negativer Teilwert
bleibt Feldhinweis; offener Gesamtbonus erlaubt mit „Vorzeichen ungeprüft“.
Den Vollbericht unmittelbar nach diesem Block exportieren.

### Eine Sitzung für die Varianten

Debug → „Bildtakt und Grafik (A/B-Test)“. Alle sechs Schalter sind anfangs AUS.
Das Menü lässt sich scrollen. Kein Neustart zwischen den Kombinationen:

1. Alle AUS (Baseline).
2. Nur „Bildtakt nur über VSync“ AN.
3. Alle AUS, nur „GPU-Warten messen“ AN.
4. Alle AUS, nur „Deckender Hintergrund“ AN.
5. Alle AUS, nur „Scissor statt Stencil“ AN.
6. Alle AUS, nur „Einfache Flächen“ AN.
7. Alle AUS, nur „Unsichtbares nicht zeichnen“ AN.
8. VSync + deckender Hintergrund + Scissor + einfache Flächen + unsichtbares
   nicht zeichnen AN, GPU-Messung AUS.
9. Dieselbe Kombination mit GPU-Messung AN.
10. Zum Schluss alle AUS und die Baseline erneut messen.

Pro Kombination je etwa 5 abwechselnde Wischgesten in Schritt 2, Schritt 4 und
in der normalen Ark-Auswahl. Vor Beginn jeweils kurz warten, bis die Liste
ruhig ist. Mit gleichen Werten und vergleichbarer Strecke arbeiten. Keine
Belastungs-Testliste als Ersatz für die normale Ark-Auswahl verwenden.
Bei Schritt 4 auch einmal ein normales berechenbares Ergebnis verwenden.

Nach jeder Kombination „5 Sekunden Ruhe messen“ wählen und danach mindestens
8 Sekunden nicht tippen. Das Ergebnis kommt in den Bericht. Das Display bleibt
wach. Die App darf keine dauernde 120 Hz-Neuzeichnung ohne Änderung erzwingen.
VSync ist nur wirksam, wenn ein aktueller GL-Kontext und SwapInterval 1 geprüft
wurden; sonst bleibt die Begrenzung erhalten und der Status UNVERIFIED.

GPU-Messung verändert den Takt absichtlich. Ihre glFinish-Wandzeit zeigt
Warten auf vorherige GPU-Arbeit, keine reine GPU-Laufzeit. CPU/GPU-Vergleich
deshalb mit und ohne Schalter beurteilen, GPU-Messung nicht als Optimierung.
Der deckende Hintergrund betrifft modale Überlagerungen; die normalen Seiten
haben bereits einen deckenden Hintergrund. Ohne sichtbare Überlagerung ist
für diesen einzelnen Schalter keine Wirkung behauptet.

### Sicht- und Bedienkontrolle

Kopf/Fuß bleiben sichtbar, kein Listeninhalt außerhalb des Ausschnitts.
Zahlenfelder, Cursor, Markierung und gedrückter Knopf bleiben erkennbar.
Ark-Liste bis zum Anfang/Ende scrollen, eindeutigen Eintrag auswählen:
Name/Typ und gewählte Ark müssen passen. Beim Rückschalten keine verschobenen
Elemente, verschwundenen Flächen oder veränderten Eingaben/Ergebnisse.
Bei Grafikfehler alle Varianten AUS und den vollständigen Bericht exportieren;
Kombination, Bereich und sichtbaren Fehler notieren. Keine Messung verwerfen.

### Bericht und Messgrenzen

Nach der ganzen Sitzung Debug → Berichtsart „Vollständig“ → exportieren.
Der Kurzbericht bleibt Standard. Vollbericht enthält Kombination/Bereich,
Gestenzahl, fps, verpasste Bilder (Median/p90), p95-Bildabstand und exklusive
Zeitaufteilung samt nicht zugeordnetem Rest; GPU-Warten getrennt.
p95 wird als Median und Maximum der einzelnen Gesten-p95 ausgewiesen, nicht
als erfundener gepoolter p95. Die Sitzung hält getrennt256 kompakte Zusammenfassungen für A/B-Gruppen,
100 Gestendetails und die jüngsten5 Rohprofile; bei längerer Sitzung zwischendurch exportieren. Der Bericht weist
verdrängte kompakte Zusammenfassungen ausdrücklich aus.
Windows/Emulator sind Funktionsnachweise, kein Samsung-Leistungsnachweis.
Samsung-Ziele (< 2 % verpasst, p95 ≤ 10 ms) bleiben bis zum Gerätetest UNVERIFIED.
Maßnahmen ohne Wirkung werden erst nach diesem A/B-Bericht bewertet.


## Phase 2A-8 – kurzer Gerätetest nach Review

Status: Builder-Teststand; erst nach unabhängigem Review installieren. Der
vorige 2A-7-Gerätetest ist durchgeführt; das ersetzt diese Nachprüfung nicht.
APK/Hash/versionCode laut aktueller Lieferung. Als Update installieren, nicht
deinstallieren. VSync und sichere Ausblendung außerhalb des Ausschnitts sind
automatisch aktiv; dafür gibt es keine Schalter. Bei unbestätigtem VSync bleibt
die ursprüngliche Begrenzung erhalten. Rundungen und Listenmasken bleiben original.

1. Nach dem Start jeweils etwa fünfmal in den Schritten1–4 und der normalen
   Ark-Liste scrollen. Nach einer kurzen Ruhepause erneut beginnen. Kopf/Fuß,
   Listenränder und Zurückscrollen prüfen; kein fehlender Inhalt. Besonders
   die erste Geste beachten. Startprofile halten die ersten zehn echten Flips.
2. Deutsches Komma in einem Dezimalfeld auf der Samsung-Tastatur suchen und
   1,5 eingeben. Punkt bleibt ebenfalls gültig: zügig1.5, 2.560→sichtbar2,56.
   Ark-Level bleibt ganzzahlig; ungültige Eingabe wird nicht still bereinigt.
3. Aktuelle Zyklusstärke -15: Oberfläche und Eingabeprotokoll müssen denselben
   Hinweis „Vorzeichen ungeprüft“ enthalten. Negativer Teilwert bleibt ungültig.
4. Debug→Grafik-Diagnose: nur GPU-Messung, normalerweise AUS. FünfSekunden
   Ruhe messen, danach mindestens achtSekunden nicht tippen. Bericht prüfen.
5. Vollständigen Bericht exportieren. Bei „Speicher voll“ sofort exportieren;
   die256kompakten Zusammenfassungen bleiben begrenzt, Verdrängung wird gezählt.

GPU-Messung verändert den Takt absichtlich. Emulator-/Windows-Messungen sind
keine erneute Bestätigung der Samsung-Ziele. Neue Werte durch Review vergleichen.


## Phase 2A-9 – Ark-Typfilter und Ende des Ausrollens

Standort D:, Quelle und Typdaten separat dokumentiert. Samsung 2A-8: Komma bleibt trotz hintLocales ausgegraut; abgeschlossen, keine weiteren Versuche. Der harmlose Locale-Hinweis bleibt für andere IMEs; Punkt weiterhin Dezimalzeichen, Parser unverändert.

1. Update über 2A-8 ohne Deinstallation. Adler wählen: 11 Condensate-Arks (Altname Synthesis). „Alle Arks anzeigen“ zeigt alle 51. Ohne Zuordnung bleibt alles sichtbar. Gewählte Ark bei Charakterwechsel erhalten und bei Abweichung markieren, kein Berechnungsverbot.
2. Je drei weite schnelle Würfe in Schritt 1–4 und Ark-Liste, vorwärts/rückwärts. Kompletter Bericht: motion_phases finger_down / inertia / last_200ms; sichtbare Bewegung >=1 px getrennt von unveränderten/subpixel Intervallen; Roh-GL-Bildabstände bleiben sichtbar. Kein 120-Hz-Erfolg allein aus Emulatorwerten.
3. Debug → 5 Sekunden Ruhe messen, nicht berühren: weiterhin 0 Flips. Vollständigen Bericht exportieren. GPU-Warten nur als separate Diagnose, verändert das Timing. Einzelne lange Draw-Spans wiederholen; ohne Geräte-/GPU-Beleg keine Ursachenbehauptung.
4. ADB-Ziele werden aus gemessener Widget-Geometrie der CI bei 1080×2316 abgeleitet und separat geliefert, inklusive Fenster-/Systemleisten-Offset. Falls Gerätedichte/Insets abweichen: neu messen, nicht blind gleiche Pixel tippen. Review bedient das echte Samsung.


## Phase 2A-10 – Schritt 1, Diagnose-Zwischenstand

Noch keine H01-Behebung behauptet. Ausrollen aus 2A-9 bleibt unverändert.
Adler auswählen, Leistungstyp DAMAGE und Skalierung ANG setzen, in Schritt2
Gesamtskalierung 1,52 eingeben; weiter bis Ergebnis. Direkt nach jedem Wechsel
von Schritt3 zu Schritt4 fünf Wischgesten ausführen, hin und zurück. Im Debug-Menü
unter Grafik-Diagnose lässt sich nur für Schritt4 das Ausblenden umschalten.
Vergleichsfolge: AN, AUS, AUS, AN; vor jedem Block Schritt3→4 wechseln.
GPU-Messung dabei AUS lassen. Für diesen Karten-/Texturvergleich die Beobachtung
einschalten; normale Bildraten vorher mit Beobachtung AUS messen. Im Kurzbericht
stehen Phasen je Bereich
(Median/p90), Draw-Spitzen über15ms und deren Zeit seit Touch/Slop,
Seiteneintritt und beobachtete Karten-/Textur-ID-Wechsel. Eine neue Textur-ID
belegt keine Upload-Dauer. Die Geräte-Ursache wurde mit dem 2A-10-Gerätebericht eingegrenzt; für die
Vorwärmung gilt die zusätzliche Erstfahrtprüfung aus Revision 2 unten. Im ersten Diagnose-Commit waren Schritte2–4 noch offen; die folgenden Bedienprüfungen gelten für den fortgeschriebenen Teststand.


### Phase 2A-10 – zusätzliche Bedienprüfungen

Im Android-Testbuild startet „Bildschirm anlassen“ im Debug-Menü AUS.
AN/AUS prüfen: Im Hintergrund ist die Wirkung AUS. Der Sitzungswunsch bleibt
erhalten und wird beim Wiederöffnen wieder wirksam (Revision 2). Bei einem neuen
App-Start gilt AUS. Es wird keine Systemeinstellung verändert.
Android-Zurück schließt zuerst die Tastatur, dann einen Dialog wie Abbrechen;
ohne Dialog geht es von Schritt4→3→2→1 zurück. Eingaben bleiben erhalten.
Nur in Schritt1 ohne offenen Dialog gilt das Android-Standardverhalten.
Die Referenzziele in ADB_TARGETS_2A10.tsv stammen aus dem isolierten AVD
(1080×2316,420dpi); am Samsung zuerst mit F02–F08 abgleichen.


## Phase 2A-10 Revision 2 – Vorwärmen, Resume und Diagnosekosten

Teststand, keine Release-Freigabe. Bildschirm anlassen startet weiter AUS.
AN bleibt als Wunsch während einer Pause erhalten; die Wirkung ist im Hintergrund
AUS und wird bei der Rückkehr wieder AN. Die Anzeige nennt einen ausstehenden
Wechsel oder einen ungeprüften Zustand, statt vorzeitig AN zu behaupten.
Prüfen: an → Hintergrund → Vordergrund → wieder an; danach aus. Native Nachweise
nutzen tatsächlich das Window-Flag0x80; der Test darf nur beobachten und nicht die
Aktion wiederholen, bis ein gewünschtes Ergebnis erscheint.

Karten-/Texturbeobachtung startet AUS. Normale Bildratenmessung damit durchführen.
Für die Gegenprobe die App frisch starten, dann die Beobachtung einschalten,
bevor Schritt 4 erstmals betreten wird. Anschließend vollständig nach unten und
zurück scrollen. Vorwärmkosten
beim Eintritt sowie etwaige Draw-Spitzen stehen im Kurzbericht. Mit BeobachtungAN
werden Karten und GL-Namen erfasst; diese Diagnose kostet selbst Bildzeit. AN/AUS
werden im Bericht nicht zusammengemittelt. Bei ausgeschalteter Beobachtung dürfen
deren Aufrufzähler nicht wachsen; Phasen-/Draw-Zeiten bleiben erfasst.

Geräteziel nach Review: keine Draw-Spitze über15ms und keine erste GL-Namensvergabe
während der Gesten nach dem ersten Betreten. Windows/AVD liefern nur relative
Gegenproben, keinen Samsung-PASS. Das Ausrollen und die Kernberechnung dürfen nicht
verschlechtert werden. Der neue Samsung-Daumen-/ADB-Test wird erst nach Review
durch den Nutzer bzw. Review ausgeführt, nicht lokal durch den Builder.


## Phase 2C-1 – Einstellungen und Vergleiche (noch am Gerät zu prüfen)

Teststand, keine Release-Freigabe. Update ohne Deinstallation über 2A-10.
1. Zahnrad in jedem Schritt öffnen. Bildschirm anlassen AN, App beenden und
   neu starten: AN und tatsächliche Wirkung prüfen; AUS wieder normal.
2. Charakter/Ark/Level, Leistungsart/Zweig, aktuelle Werte und beide Teile
   eingeben. Nach Übernahme beenden/force-stop, neu starten: alle Eingaben und
   zuletzt besuchter Schritt wieder da; Ergebnis neu berechnet.
3. Vergleich unter Namen speichern, Liste mit Charakter/Datum öffnen, laden,
   umbenennen. Gleicher Name verlangt Überschreibbestätigung. Löschen abbrechen
   und erst dann ausdrücklich bestätigen.
4. Einen und alle Vergleiche als JSON exportieren (Downloads/Teilen).
   Eine Kopie mit geändertem Spielwert ohne neue Prüfsumme über Systemauswahl
   importieren: geladen, sichtbar verändert, kein Rechenverbot. Nach erneutem
   Export und Neustart weiter markiert. Erst eigenes Bearbeiten und Speichern
   entfernt die Markierung. Ungültige IDs/Zahlen werden je Datensatz abgewiesen.
5. Zurück: Tastatur schließen, Dialog schließen, vorheriger Schritt. In
   Schritt 1 erster Druck Hinweis, zweiter innerhalb 2 s beendet; nach 2 s
   beginnt das Zählen erneut. Aktueller Stand bleibt gespeichert.
6. Diagnose Karten-/Texturbeobachtung in Grafik-Diagnose und Skalierung erst
   nach Leistungstyp Schaden anhand des aktuellen Zustands treffen. ADB-Ziele
   sind gemessen, Emulatorwerte sind keine Samsung-Koordinatengarantie.
7. Keine Netzwerk- oder Speicherberechtigungsabfrage. Datendateien bleiben
   im app-eigenen Speicher; Exporte erfolgen nur auf ausdrückliche Aktion.


## Phase 2C-2 – Inventar und dauerhaft gespeicherte Vergleiche

Status: Teststand für Review; Samsung-Prüfung noch ausstehend. Die CI ersetzt
keinen Gerätetest mit nativer Samsung-Bildfrequenz.

1. Über das Zahnrad Module, Kassetten und Arks erfassen. Unbekannte Angaben
   ausdrücklich unbekannt lassen; Modul-Hauptwerte ANG und LP getrennt prüfen.
   Punkt ist Dezimalzeichen. Negative Werte erhalten einen Hinweis am Feld.
2. Nach Speichern App beenden und neu starten: Stück und seine feste Kennung
   bleiben erhalten. Ausgerüstet/mehrere geplante Vergleiche getrennt anlegen.
   Erwachen A1–A6 am Charakterkontext, nicht im Ark-Formular bearbeiten.
3. In Schritt 3 ein Stück in aktuelles Teil und neues Teil übernehmen.
   Charakter-Gesamtwerte in Schritt 2 bleiben beide Male unverändert.
   Nicht übernehmbare Werte werden genannt; unbekannt wird niemals still 0.
4. Stück anschließend bearbeiten: Vergleich zeigt „Inventarstück geändert“;
   alter Schnappschuss bleibt bis ausdrücklicher neuer Übernahme erhalten.
   Archivieren zeigt „Stück entfernt“, Werte bleiben; Wiederherstellen testen.
   Endgültig löschen nur nach Bestätigung mit Liste der betroffenen Vergleiche.
5. Inventar als JSON exportieren und eine Kopie mit geändertem Wert importieren:
   je Konflikt ersetzen / eigene Kopie / überspringen wählen. Eine defekte Zeile
   darf andere Stücke nicht sperren. Vergleichsdatei und Inventardatei nicht
   verwechseln; klare Fehlermeldung bei falscher Dateiart erwarten.
6. Über 2000 Datensätze auf mehrere Exporte aufteilen, nie still kürzen.
   Liste mit mindestens 2000 Stücken öffnen und in beide Richtungen scrollen;
   Kurzbericht mit Bildfrequenz, verpassten Bildern, p95 und Draw-Spitzen teilen.
   Ziel am Gerät: native Bildfrequenz, keine Draw-Spitze über 15 ms.
7. Geänderte Prüfsumme: gültige Stücke als „verändert“ laden, nach Neustart weiter
   kennzeichnen. Anderer gültiger Datenstempel: mit aktuellem Paket rechnen und
   „anderer Datenstand – Ergebnis vorläufig“ dauerhaft anzeigen. Normales
   Bearbeiten entfernt diesen Datenstandhinweis nicht. Nur ausdrücklich
   bestätigte Übernahme ändert den Stempel. Kein Rechenverbot aus dem Stempel.
8. Vergleiche im alten Format 2 importieren und im Format 3 mit Dateiart
   NTE_COMPARISONS exportieren. Bildschirm-anlassen und lesbare Kopfzeile prüfen.


## Phase 2C-2b – Inventarleistung

Bekannt offen: Das Inventar-Scrollziel ist in der Windows-CI noch nicht
erreicht. Eine experimentelle Vorzeichnung der Zeilen wurde nach schlechteren
Messwerten verworfen; diese Testfassung nutzt die Originaldarstellung mit
festem Zeilenpool. Der Samsung-Test darf erst nach Review beginnen.

Nur nach Review-Freigabe installieren; Update ohne Deinstallation, Signatur bleibt gleich.
Die Datei INVENTAR_TEST_2000_SYNTHETISCH.json enthält ausschließlich synthetische Teststücke, keine eigenen Drops. Über Einstellungen → Inventar → Inventar importieren laden; die importierten Stücke sind an ihren SYNTHETIC-Quellen erkennbar. Ein unverändert erneuter Import wird übersprungen; nichts wird still ersetzt.

- Start mit leerem Inventar und nach dem Import vergleichen; erste Altdatei-Ladung wird weiterhin voll geprüft, der nächste normale Schreibvorgang legt den beschleunigten eigenen Prüfstand an.
- Modul-, Kassetten- und Ark-Liste öffnen; erste Anzeige und erste Wischgeste getrennt beobachten. In beide Richtungen scrollen und vor/nach Umkehr ein Stück öffnen: ID und Inhalt müssen zur getippten Zeile gehören.
- Kleine und schnelle Wischbewegungen, Ausrollen bis Stillstand, Hintergrund/Rückkehr, anschließend Stück öffnen. Keine neuen Zeichnungs-/Textfehler oder versehentliche Auswahl während Wischgesten.
- Kurzbericht exportieren: Liste, Finger-Phase, Draw-Spitzen und Datenmenge angeben. CI-Werte ersetzen keine Messung der tatsächlichen Samsung-Anzeige.


## Phase 2C-3 - Import und Rueckmeldung

Nur nach Review-Freigabe installieren; Update ohne Deinstallation. Keine Release-Freigabe.
Der Samsung-Daumentest von 2C-2b ist laut Review Rev1 bestanden; dessen alte offenen Scrollmarken oben sind historische Vergleichswerte.

- Vergleiche und Inventar importieren: Fortschritt muss sichtbar bleiben. Waehrend der Pruefung Abbrechen tippen: kein Vergleich/Stueck darf uebernommen werden, ein vorheriger Datenstand bleibt erhalten. Sobald die atomare Speicherung beginnt, ist Abbrechen gesperrt.
- Synthetische Mischdatei INVENTAR_TEST_2000_SYNTHETISCH.json importieren; Dauer, Mengen und eventuellen Abbruch im Kurzbericht pruefen. Ziel auf Windows-CI <= 5 s; Samsung separat messen, AVD nur relativ.
- Ergebnis: Summenzeile uebernommen/markiert/abgewiesen/uebersprungen, darunter Details je Stueck, Taste Schliessen. Gleiche Datei erneut: keine Duplikate, uebersprungene Stuecke zaehlen.
- Charakter, Build, Ark, Leistungsart, Skalierung und Inventarlisten oeffnen: sofortiges sichtbares Dialoggeruest, danach Zeilen; beim schnellen Schliessen darf keine spaete Liste wieder erscheinen.
- Veraenderten Vergleich laden: ein dauerhafter Warnhinweis, keine doppelte alte Warnzeile. Debug-Berichtkopf nennt die Phase aus dem installierten Build.
- Inventarwerte mit Nachkommastellen werden mit Komma angezeigt; kanonische Exportwerte bleiben unveraendert. Einen alten eigenen Inventarstand voll pruefen lassen: neue Cache-Generation, alte Generation und .bak erhalten, Nutzdaten bytegleich.
- ADB_TARGETS_2C3.tsv: Samsung-Zeilen sind historische Referenzen von 2C-2b, keine neu verifizierten 2C-3-Treffer. Zustand und Bildschirmmasse beachten; nicht blind skalieren.


## Phase 2C-3b — Import einmal prüfen und lesbare Tasten

Nur nach Review-Freigabe installieren, Update ohne Deinstallation. Keine Release-Freigabe.

- Dieselbe synthetische2000er-Datei wie in2C-3 importieren: Fortschritt steigt, Phasen nennen Schritt1von2/Schritt2von2; beim Lesen zunächst „Lese Datei …“. Keine zweite vollständige Stückprüfung. Ziel auf Samsung höchstens15s, angestrebt10s; tatsächliche Zeit und Prüfzähler aus dem Bericht erfassen.
- Während der Stückprüfung abbrechen: keine teilweise Übernahme. Dann vollständig importieren und dieselbe Datei erneut importieren. Der unveränderte Import überspringt alle Stücke, zeigt kein „Speichere“ und verändert keine eigenen Dateien.
- In Schritt3 sind „Aktuelles Teil – aus Inventar“ und „Neues Teil – aus Inventar“ zweizeilig vollständig lesbar. Beide treffen ihr eigenes Ziel, auch mit größerer Systemschrift1,3. Keine Überlagerung mit Nachbartasten. Weitere Kernpfadtasten prüfen.
- Kurzbericht nach vielen Aktionen exportieren: eigener Abschnitt „Auswahlzeiten“ mit Öffnen-bis-Zeilen-bereit, auch wenn die Auswahl nicht mehr in den letzten300 Ereignissen liegt. Importphasen, Dauer, Mengen und Abbruch bleiben erhalten.
- Bei erstmaliger längerer Inventarprüfung erscheint nach etwa1s „Inventar wird geprüft …“, der Vergleich bleibt bedienbar; Hinweis verschwindet nach Abschluss. Reines App-Update ohne Format-/Regeländerung behält den gültigen Cache.
- ADB-Ziele werden als CI-/AVD- oder historische Samsung-Referenz getrennt gekennzeichnet. Keine Windows-/AVD-Messung gilt als Samsung-Nachweis.


## Web 2B-1 — späterer iPhone-Test

Noch keine Veröffentlichung oder Vorschauadresse. Erst nach Freigabe und einer
separat vereinbarten Adresse auf iPhone/iPad testen; CI-WebKit ersetzt den
Gerätetest nicht. Das Webpaket speichert keine Eingaben und bietet kein Inventar.

1. Bei 375×667,390×844,430×932 (CSS-Pixel) Auswahl, aktuelle Werte, aktuelles/neues
   Teil und Ergebnis durchgehen. Zurück/Weiter müssen Werte erhalten.
2. Punkt/Komma, unvollständige Eingaben und ausdrücklich gewählte Null prüfen.
   Fehlend darf nicht still Null werden. Hilfe muss beim betroffenen Feld stehen.
3. Systemschrift130%, breite Ark-/Profilnamen, Suche und Scrollen prüfen.
   Tasten müssen mindestens44CSS-Pixel groß sein, kein waagerechtes Scrollen.
4. Nach erstem vollständigem Laden erneut offline öffnen. Kalt-/Warmstart messen;
   fehlender Rechenkern muss Ladefehler mit Wiederholen zeigen, keine leere Seite.
5. Bei unbestimmtem Ergebnis Hinweise und bekannte Werte/Deltas lesen.
   Debug-Bericht herunterladen; Kopieren als Rückfall prüfen. Keine Übertragung.
6. Netzprotokoll und iOS-Version dem Review geben. Keine Freigabe allein aus CI.


## Web 2B-2 — späterer iPhone-Test nach eigener Freigabe

Noch keine Vorschauadresse/Veröffentlichung. CI-WebKit ersetzt den Gerätetest nicht.

1. Eingabe und benannten Vergleich sichern, Tab neu laden: Werte und Namen bleiben. Benennen, laden, umbenennen und löschen prüfen. Die Anzeige zur dauerhaften Speicherung ist eine Browser-API-Antwort, keine Garantie; JSON bleibt die eigentliche Sicherung.
2. Benannten Vergleich und Inventar als JSON herunterladen. Bei mehreren Inventarteilen jeden Teil einzeln mit eigener Taste laden. App-/Web-Versionsfeld darf sich unterscheiden; fachlicher Zustand/Herkunft bleiben wie in der Review-Entscheidung.
3. Vergleiche importieren: bewusst neue Kopien/IDs und Namenssuffixe. Inventar importieren: identische Stücke überspringen, bei geändertem Inhalt derselben ID ersetzen/kopieren/überspringen je Stück. Nicht strukturell gültige Dateien/Stücke müssen verständlich abgewiesen werden; veränderte oder alte Stände erhalten Hinweise.
4. 2.000er-Testdatei mit steigenden Phasen importieren. Während der Prüfung abbrechen: keine Übernahme. Während des atomaren Speicherns ist die Abbruchtaste deaktiviert. Erneut vollständig importieren und unverändert wiederholen: kein zweites Speichern. Zeit aus Debug-Bericht erfassen.
5. Inventar suchen und durch 2.000 Einträge scrollen. Modul/Kassette/Ark unbekannt erfassen, ungültige Zahlen am Feld korrigieren, bearbeiten, archivieren, wiederherstellen und endgültiges Löschen ausdrücklich bestätigen. Betroffene Vergleiche müssen dabei genannt werden; ihre gespeicherten Werte bleiben erhalten.
6. Aktuelles/neues Teil aus Inventar wählen: nur dessen Teilwerte ändern, niemals die aktuellen Gesamtwerte. Fehlende Beiträge bleiben unbekannt. Komma-Anzeige und Nachkommastellen prüfen.
7. Mit großer Schrift1,3 alle neuen Ansichten/Knöpfe prüfen. Fehlender oder voller Browserspeicher darf den Vergleich nicht sperren; verständlicher Hinweis und JSON-Export bleiben verfügbar. Keine echten Browserdaten ohne separate Zustimmung für den Test löschen.
8. Nach dem ersten Laden offline starten. Bei verlorenem App-Cache und wieder verfügbarem Netz muss dieselbe Version nachgeladen werden. Bei fehlender Datei ohne Netz verständliche Meldung mit Wiederholen; kein stiller Mischstand.

## Konsole 2D-1 (nach Review, kein Builder-Gerätetest)

- Update ohne Deinstallation: vorhandene Vergleiche und Inventar bleiben erhalten.
- Inventar → Konsole planen; Charakter wählen, Typ als Bild prüfen, manuell umstellen.
- Modulform mit Zeichnung erfassen; unbekannter Typ wird ergänzt, Widerspruch bleibt nur Hinweis.
- Modul tippen und leuchtendes belegbares Feld wählen; aus Liste halten und ziehen; gesetztes Modul verschieben.
- Gesperrtes/belegtes Feld oder außerhalb: kurze Erklärung, alter Platz bleibt erhalten.
- Zweiter Finger, Home, Bildschirm aus und Zurück während Ziehen: kein Verlust oder doppeltes Stück.
- Plan umbenennen/kopieren, App neu starten; archivierte/geänderte/gelöschte Stücke prüfen.
- Stat-Summen sind nur Modulwerte, keine Set-Effekte und kein Konsolenbonus. Kein Urteil.
- 2000 Stücke scrollen/ziehen: Kurzbericht mit Gesten, Ablehnungsgründen, Draw und Reaktionszeiten sichern.
- Unbekannte Charaktere oder Guidefehler: Typ manuell wählen, keine Sperre.
- Pläne haben in diesem Stand noch keinen Export/Import.


## Konsole 2D-1b — nach Review, Gerätetest noch offen

- Ecke mit Lücke oben links und beide Zickzackformen durch Tippen setzen; jedes leuchtende Feld muss wirklich vom Modul belegt werden. Mit gewähltem Modul öffnet ein Tipp ins Raster kein fremdes Modulmenü.
- Gesetztes Modul auswählen und überlappend versetzen; beim Ziehen im Raster bleibt die angefasste Stelle unter dem Finger. Aus der Liste liegt die Vorschau über dem Finger. Einen Platz bis zu einem Feld daneben, auch diagonal, einrasten lassen.
- Erstes und letztes sichtbares Listenstück lange halten, nicht bewegen, loslassen: nur gewählt, nicht gesetzt.
- Benachbarte Module durch ihre Umrisse auch ohne Farbe unterscheiden; gewähltes Modul und „im Plan“ in der Liste prüfen.
- Nach Scrollen/Filter Modulmenü öffnen, entfernen und zurück: Liste und Filter bleiben. Bei 412 dp Rasterfelder mindestens 60 dp; große Schrift1,3 prüfen.
- Fehlende Plan-Datei mit Sicherung sowie neuere Planversion: deutscher Hinweis ohne Dateipfad, Rückweg zur Konsole, keine Änderung an der neueren Datei.
- Update ohne Deinstallation und alle offenen Abbruch-/Tempo-Prüfungen aus 2D-1 bleiben erforderlich. Kein Gerätetest durch den Builder.

## Phase 2D-1c – Raster und Abbruch
Teststand, keine Release-Freigabe. Update ohne Deinstallation über 2D-1b.
- Konsole in Hoch-/Querformat öffnen und Fenstergröße ändern: Plan, Auswahl und Filter bleiben; Raster, Bedienelemente und mindestens eine Listenzeile erreichbar.
- Gesetztes Modul mindestens ein Feld ziehen, Finger halten und Home bzw. Bildschirm aus; ohne vorheriges Loslassen zurückkehren: alter Platz, nichts gespeichert. Dasselbe aus der Liste.
- „Leeren bestätigen“ halten und Bildschirm ausschalten: löst nicht aus. Anschließend normal tippen/ziehen: sofortige Reaktion.
- Modul A wählen und B im Raster ziehen: B bewegt sich. Auf freiem Feld ziehen: nichts versetzt. Erneut auf gewählte Listenzeile tippen: abgewählt. Zurück beendet Markierungen.
- Menü öffnen/zurück, Modul entfernen/umbenennen: bestehende Ansicht wird aufgefrischt, Ziel unter100ms am Samsung noch zu messen.
- Neuen Filter aus Listenmitte wählen: Liste oben; ohne Wechsel bleibt Listenstelle. Keine stehengebliebenen Druckränder.

## Phase 2D-2 – nach Review, kein Builder-Gerätetest

Teststand, keine Release-Freigabe. Die folgenden Punkte ersetzen für diesen Stand die frühere Einschränkung „Pläne ohne Export/Import“.
- Update ohne Deinstallation: Vergleiche, Inventar und Pläne bleiben erhalten.
- Plan mit Samsung-Tastatur umbenennen: vorhandenen Text ersetzen, löschen, einfügen, Umlaute, übernehmen und abbrechen; Neustart prüfen.
- Vergleich mit eindeutigem künstlichem Namen speichern; Kurzbericht und vollständigen Bericht exportieren: weder Plan- noch Vergleichsname darf darin stehen. Zahlenfelder bleiben vollständig diagnostizierbar.
- Nach neuem, kopiertem, gelöschtem oder geöffnetem Plan und nach Verlassen darf keine Auswahl bleiben.
- Querformat: Raster und Liste nebeneinander; Hochformat unverändert. Auffrischen nach Entfernen mit 2.024 Stücken: Ziel unter 100 ms bis zum Bild am Samsung, CI-Rechenzeit ist kein Gerätebeleg.
- Einen oder alle Pläne exportieren. Für andere Geräte das Inventar zusätzlich exportieren. Import übernimmt neue Pläne, überspringt identische und erstellt bei anderem Inhalt gleicher ID Kopien. Geöffneter Plan bleibt geöffnet.
- Fehlende/archivierte/geänderte Module, unbekannte Charaktere oder ungültige Platzierung: Hinweise prüfen, keine Sperre der übrigen App.
- App ↔ Web Plan-Dateien austauschen. Dateigrenzen: 5 MiB, 1.000 Pläne, Tiefe 20; kein stilles Kürzen und kein Überschreiben.
- Web: Tippen, Maus-/Fingerziehen, Tastatur mit Pfeilen/Enter/Escape; Abbruch bei Fokus-/Tabwechsel setzt nichts. Vergleich/Inventar/Pläne in zwei Tabs: alter Tab darf neueren Stand nicht überschreiben, Hinweis fordert Neuladen.
- Web offline neu öffnen, Schrift/Zoom 200 %, 320/412/900/1280 px und 2.000 Stücke prüfen. WebKit-Fälle ohne echte Abbruch-API bleiben ausdrücklich OPEN bis realem Gerätetest.

## Phase 2D-3 – Gerätetest nach Review

Noch kein Samsung-Nachweis für diesen Stand. Test-APK nur nach Review installieren,
als Update ohne Deinstallation. Nitsa, Exe, Daffodill Erwachen 2+/A3/A5 und e8=Q#
prüfen; unbekannte Werte sperren keine unabhängigen Eingaben. Zyklusstärke aus
Modul/Kassette übernehmen und in der Konsolensumme gegenprüfen. Richtwerte nach
Profil, Quelle und Datum lesen. Alte Stücke bleiben bis zur ausdrücklichen
Datenstand-Übernahme vorläufig; Archiv und Schnappschüsse nach Übernahme prüfen.
Web: Eingaben und Konsole mit 2.000 Stücken, Raster/Listensicht, Scrollposition,
Fokus, zweiter Tab, große Importergebnisse und verständliche Hinweise prüfen.
Alte App-Versionen kennen neue 1.6-Kennungen eventuell nicht. In gemischten Dateien
bleiben bekannte Datensätze erhalten. Exporte werden nicht rückwärts umgeschrieben.


## Phase 2D-4 – nach dem Review, nur mit Testkopien

Die Test-APK als Update installieren; App nicht deinstallieren. Version, Prüfsumme
und Zertifikat stehen im Ergebnisbericht der Lieferung. Keine Release-Freigabe.

1. Nach Datenwechsel mit rund 2.000 Stücken Inventar dreimal öffnen. Erster Lauf
   darf vollständig prüfen; zweiter/dritter am Samsung unter 1 s als Ziel.
   Bericht mit Ladezeiten sichern. Werte und Datenstand bleiben dabei gleich.
2. „Alle auf aktuellen Datenstand übernehmen“ bestätigen: „Wird übernommen …“
   muss sofort erscheinen; danach echte Stückzahl. Bei keinem fremden Datenstand
   fehlt die Taste. Fehler dürfen keine teilweise übernommenen Werte hinterlassen.
3. Hauptseite ohne Hinweis und mit 3/12/1.000 gespeicherten fremden Vergleichen:
   keine Liste von Namen oder große leere Fläche über der Eingabe. Fremde Stände
   stehen bei den gespeicherten Vergleichen. Offener fremder Vergleich warnt einmal.
   „Nicht gespeichert“ bleibt sichtbar; weitere Meldungen unter „Hinweise“.
4. Module nach Form, Seltenheit, Stufe, ANG/LP unterscheiden. Arks nach Namen
   (Suche e8=Q#), Kassetten nach Set und Hauptwert. Unbekanntes ist als solches
   beschriftet. Ein bloßer INV-V06-Hinweis erzeugt kein Warnzeichen in der Liste;
   alle Einzelhinweise bleiben beim Stück erreichbar. Nebenwert-Hinweise nennen
   Nummer und Wertart; doppelte Sätze entfallen.
5. Guide-Karte: Zero ohne Profil mit richtigen Profilspalten, mit Profil nur Ziel.
   Akane Rin, Nitsa, Chaos, Zankou und Daffodill ansehen. Tausenderpunkt, Bereiche,
   alle Zusatzangaben und lesbare Quelle/Datum; Hinweise zu Leistungszweigen nur
   unter Hinweise. Bei großer Schrift/schmaler Ansicht Profile untereinander.
   Wechseln und neu berechnen darf keine alte Zeile hinterlassen. Bilder sichern.
6. Konsole und Listen dürfen gegenüber 2D-3 nicht träger sein; Kurzbericht mit
   denselben Gesten und Mengen beilegen. Keine Optimierung aus bloßer Vermutung.

Web-Gegenprobe (Bereitstellung nur nach eigener Freigabe): Module und Inventar
mit Tastatur, Pos1/Ende/Pfeilen auch am 1.000./2.000. Eintrag erreichen, wählen
und im Raster setzen. Fokus bleibt beim Nachladen. Planaktionen nach Neu/Öffnen
geschlossen. Neue Version bei offener Eingabe: Hinweis fordert alle NTE-Tabs zu
schließen; kein automatisches Neuladen und kein Eingabeverlust.

Neuere Kennungen: nur künstliche Testbestände verwenden. Ab 2D-4 bleiben im
eigenen Bestand unbekannte Stücke/Vergleiche/letzter Stand unverändert erhalten,
inaktiv und gezählt; andere Einträge bleiben nutzbar. Mit später bekanntem Katalog
erscheinen sie wieder. Fremder Dateiimport weist Unbekanntes weiterhin ab.
Ältere Teststände wie 2D-2 bleiben unverändert und haben diesen Schutz NICHT;
niemals echte Bestände absichtlich damit überschreiben.


## Phase 2D-5 – nach dem Review, keine Release-Freigabe

Nur den angenommenen Teststand über die vorhandene App installieren, nicht deinstallieren. Vorher JSON-Sicherungen erstellen. Der Builder hat diesen Gerätetest nicht ausgeführt.

1. Inventar: Module, Kassetten und Arks öffnen, auch über „Aktuelles Teil – aus Inventar“, „Neues Teil – aus Inventar“ und „Konsole planen“. Form links, Typ II/III/IV, Seltenheit/Stufe, Haupt- und Nebenwerte prüfen. Fehlende Angaben bleiben erkennbar und bearbeitbar. Prozentzeichen steht genau einmal am Zahlenwert. Bei Arks stehen Typ, Grund-ANG und Mixing dabei.
2. Zwei gleiche Stücke sind über „Nr.“ unterscheidbar und getrennt wählbar. Ausgerüstete Träger stehen grün dabei; nur geplante Zuordnungen erscheinen nicht als getragen. Typfilter wechseln, Stück öffnen/zurück, Filter bleibt. „Alle“ zeigt auch unvollständige Stücke.
3. Spielnamen: Bis zur angenommenen Namenlieferung enthält dieser Stand die vorhandenen englischen Namen. Deutsch ist die Ausgangseinstellung mit englischem Rückfall; das Sprachmenü bietet nur tatsächlich vorhandene und vollständig darstellbare Sprachen. Keine deutschen Übersetzungen erwarten, die nicht geliefert wurden. Künstliche Namen aus den CI-Bildern sind keine Spieldaten und nicht im Testpaket.
4. Zero und Daffodill: bei 411 dp sowie Schrift1,0/1,1/1,15 die Profile nebeneinander, soweit nichts abgeschnitten wird. Wörter werden nicht mitten im Wort getrennt. Lange Hinweise und Werte bleiben sichtbar. Bei320px Footer und Navigation prüfen.
5. Alten Vergleich öffnen: der einzeilige Datenstandhinweis ist antippbar und führt zur ausdrücklichen Übernahmebestätigung. Bearbeiten allein entfernt ihn nicht. Aktueller bzw. ausdrücklich gleichwertiger Stand erzeugt keinen erneuten Übernahmehinweis.
6. Mit dem synthetischen2000erInventar öffnen, scrollen, Filter wechseln und Konsole nutzen. Kurzbericht mit Größe, Schriftmaßstab, Liste und Geste exportieren. Übernahme2000 im Kurzbericht auf Dauer/Anzahl prüfen. Windows-CI-Werte sind keine Samsung-Messung; am Gerät separat beurteilen.
7. Browser nach gesonderter Nutzerfreigabe: dieselben Karten und Filter; nur per Tastatur das1000.Modul erreichen, danach einen Filter benutzen; dezent dargestellte englische Zweitnamen, falls ein gelieferter anderer Name vorhanden ist. Kein Hoster und keine Veröffentlichung durch diesen Build.

Gerätestatus: **PENDING_DEVICE – nach Review durch den Nutzer.** Keine Ergebnisse vorwegnehmen.


## Phase 2D-5b – nur nach Review und eigener Gerätefreigabe

Status: PENDING_DEVICE. Der Builder installiert und prüft nicht am Samsung.

1. Update über den bisherigen Stand; vorher künstliche Testbestände exportieren. Vorherigen Stand öffnen: keine neue Datenstandmeldung, Kennungen und Werte unverändert. Ein erneuerter interner Prüf-Cache ist erlaubt.
2. Spielnamen zwischen Deutsch und Englisch umstellen. Beide neuen Arks bei Akane Rin beziehungsweise Blackbird wählen, im Inventar speichern und erneut öffnen. Werte nur für Stufe 80 erwarten. e8=Q# unverändert; Real Music und Echte Musik ohne Anführungszeichen.
3. Lange Namen von Arks und Kassetten bei 411 dp sowie Schrift 1,0/1,1/1,3 vollständig lesen; auch aus dem Vergleich und der Konsole wählen.
4. Web erst gesondert freigeben: Karten folgen ihrem Inhalt; mindestens zwei beziehungsweise drei vollständige Module bei normaler Schrift in 412×860 beziehungsweise 1280×800. Bei großer Schrift mindestens eines beziehungsweise zwei. 2.000 Stücke scrollen und das tausendste per Tastatur erreichen.
5. Künstliches Inventar, Vergleiche und Pläne exportieren/importieren, Sprachen umstellen und neu öffnen. Identisches Inventar/identische Pläne erneut importieren: keine Änderung. Vergleichsimport erzeugt wie bisher eine Kopie Name (2); Original bleibt erhalten.


## Phase 2D-5c – nur nach Review und gesonderter Gerätefreigabe

Status: PENDING_DEVICE. Der Builder hat nicht am Samsung geprüft und erteilt keine Release-Freigabe. Vor dem Update künstliche Testbestände sichern; nicht deinstallieren.

1. Version im Debugbericht muss Phase 2D-5c und den gelieferten Commit nennen. Vorhandenes Inventar aus 2D-5b öffnen: keine neue Datenstandmeldung, Stücke und Prüfsummen unverändert. Der abgeleitete Prüf-Cache darf erneuert werden.
2. Mit demselben künstlichen Bestand Module am Anfang und in der Mitte setzen und entfernen. Raster und Zeile müssen gemeinsam den neuen Zustand zeigen. Bericht exportieren; die neuen Fensterbild-Zeiten sind keine gemessenen Displayzeiten des Geräts.
3. Bei langen deutschen Texten in der Mitte dasselbe Modul setzen/entfernen, dann eines darüber und darunter. Karte unter dem Finger und oberste Zeile bleiben erhalten. Bei 411 dp Schrift 1,0/1,1/1,15/1,3 prüfen; keine abgeschnittenen Texte, falschen Formen, Farben oder Reste beim Zurückscrollen.
4. Arks und Kassetten mit langen Namen: Stück in der Mitte öffnen, zurück zur Liste, weiter- und zurückscrollen. Dieselbe Zeile bleibt sichtbar; alle Werte und Träger gehören zum richtigen Stück.
5. Mit 2.000 künstlichen Modulen Inventar und Konsole öffnen, gleich Typ III, IV, II und Alle antippen. Listen sind sofort vollständig. Während Vorbereitung scrollen, zurückgehen, Zahlenfeld bearbeiten und App schließen/erneut öffnen. Nichts fehlt, kein Einfrieren und keine falsche alte Filteranzeige.
6. Laden, Kartenvorbereitung und Nutzerwartezeit werden getrennt berichtet. Ziel später am Gerät: ab dem zweiten Start höchstens 600 ms Nutzerwartezeit. Gleich lange Wischer am Anfang und in der Mitte; Fingerphase und Ausrollen getrennt auswerten. Richtwert Mitte höchstens 3 % unter 2D-4. Geräteziele hier noch nicht vorwegnehmen.
7. Ark-Anzeige direkt unter der Auswahl: geprüfte Stufe-80-Werte; unter 80 keine erfundenen Zwischenwerte; ohne Stufe entsprechender Hinweis, ohne Ark keine Zeile. Alte Arks zeigen den Prüfhinweis statt alter Werte als aktuelle. Unzulässige Stufe zeigt nur den Feldhinweis; Tastatur bleibt offen. Deutsch und Englisch für Spielnamen prüfen.
8. Neuer Vergleich in den Einstellungen: ungespeicherte Eingaben lösen Rückfrage aus. Abbrechen behält alles, Speichern und neu starten erhält den benannten alten Vergleich, ohne Speichern startet leer. Neuer Vergleich ist auf aktuellem Datenstand, alte Vergleiche behalten ihren eigenen Hinweis. Inventar und Pläne bleiben erhalten.
9. Web nur nach gesonderter Freigabe: Zeilen 100 und 600, mit 2.000 Modulen auch 1.000, bei 320/412 px und großer Schrift. Wählen, Setzen, Verschieben, Entfernen und Drehung dürfen die oberste Kennung nicht ändern (höchstens 2 px Abstand).
10. Nach erstem und zweitem Import mit mindestens 20 Ergebniszeilen: Liste aktiv, dreimal Pfeil abwärts, Tab zu Schließen, Umschalt+Tab zurück zur Liste, nochmals Umschalt+Tab zu Schließen, Tab zur selben Zeile, Enter zu Einzelansicht/Zurück, Enter zurück zur selben Zeile. Der Fokus bleibt im Dialog.

Messwerte und Gerätebericht erst nach tatsächlichem Test eintragen. Keine Veröffentlichung durch diesen Auftrag.


## Phase 2D-5d – ausstehender Samsung-Gegentest

Kein Gerätetest durch Builder in dieser Nacht. Die CI-Bilder zeigen ausgegebene Bilder, keine echte Displayzeit.
Nach Review: Update ohne Deinstallation; vollständige Modulliste (700/2.000 künstliche Module), Setzen/Entfernen an Anfang und Mitte; Filter während Kartenvorbereitung; erneutes Öffnen ohne Mess-Neuaufbau. Neu beginnen mit unverändert gespeichertem, geändertem und leerem Vergleich; Hinweis auf den gespeicherten Namen und Seitenanfang prüfen. Ark-Werte stehen direkt unter der Auswahl; Entfernen zeigt „Entfernt“. Bestehende Namen und Daten bleiben erhalten.

Tempoziele und noch offene Messungen stehen im ERGEBNIS.md der Lieferung; hiermit wird kein Ziel als am Gerät bestanden behauptet.


## Phase 2D-5e – Gegentest erst nach Review

Noch kein Samsung-Test durch den Builder. Die CI misst ausgegebene Fensterbilder,
keine physische Displayzeit. Die Ziele 90 ms, 118 Bilder/s und 600 ms bleiben bis
zum tatsächlichen Gerätebericht UNVERIFIED. Auch ein bestandener Median beim
Öffnen ersetzt nicht das getrennte strenge F02-Ziel je Runde.

1. Update über den bisherigen Teststand ohne Deinstallation; vorhandene Stücke,
   Vergleiche und Pläne bleiben erhalten. Keine echten Namen in exportierte Testberichte übernehmen.
2. Konsole: ein Modul setzen, „Alles leeren“ bestätigen; Raster, Liste, Umrisse,
   Auswahl, Werte und Text „Geleert“ müssen zusammenpassen. Nach Setzen per Ziehen
   wieder leeren. Konsole verlassen und denselben früheren Plan erneut öffnen.
3. Schritt 1: ohne und mit Charakter, Ark ohne/mit Stufe 80, alle Arks, unpassende
   Ark, Ark entfernen und Charakter entfernen. Ark-Auswahl und Warnung bleiben
   sichtbar. Stufe direkt tippen; Werte folgen. Vor/zurück und Vergleich laden.
4. Inventar bei rund 2.026 künstlichen Stücken mehrfach über Einstellungen öffnen.
   Ladezeit und fertiges Menü getrennt beachten. Bei einer Störung bleibt der
   Vergleich bedienbar; keine echten Inventardateien für den Test verändern.
5. Browser nur nach separater Freigabe: bei fehlgeschlagenem Speichern darf kein
   Erfolg erscheinen und nichts geleert werden. „Als JSON sichern“, „Trotzdem neu
   beginnen“ und „Abbrechen“ prüfen. Einen unveränderten gespeicherten Vergleich,
   einen geänderten und einen berechneten Entwurf testen; auch in einem zweiten Tab.
6. Fußzeile „Entfernt“ und Ark-/Warntexte bei Schrift 1,0, 1,1 und 1,15 ansehen.
   Bilder allein gelten nicht als Nachweis, wenn die wirkliche Schriftgröße nicht stimmt.

Erst echte Ergebnisse nachtragen. Keine Veröffentlichung oder Release-Freigabe.
