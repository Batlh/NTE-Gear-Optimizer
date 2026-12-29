# Spieldaten aktualisieren

Revision 1 · 2026-12-29 · Builder · Offline-Datenwerkzeug

Research liefert UTF-8/TSV-Dateien mit MANIFEST.tsv (Name, Bytes, SHA256). Originalquellen bleiben unverändert. Review liefert eine JSON-Freigabe vom Format NTE_DATENFREIGABE, Version 1: Basis-Kataloghash, Liefermanifesthash und Dateizahl, Patch/Paket-/Regelstandkennung, neue Kennungen und Profile, Erläuterungen der Zusatzangaben und erwartete Zahlen. data/game_updates/approval.json ist die angenommene echte Freigabe. Künstliche Testlieferungen sind kein Spieldatenstand und werden nicht ausgeliefert.

Als Basis dient ein vorhandenes Quellpaket-ZIP oder ein Assetordner mit catalog.json, console/console_geometry.json, character_ark_types.json und inventory/catalogue_evidence.json. Dadurch bleiben Masken, Typquellen und Altbestand eindeutig gebunden; es werden keine Daten aus einer anderen installierten App geraten.

Zuerst prüfen:

```text
python tools/update_game_data.py check --base BASIS.zip --source LIEFERUNG --approval FREIGABE.json --questions FRAGEN_AN_REVIEW.md
```

Der Prüflauf ändert keine Eingabedatei und erzeugt kein Paket. Nur die ausdrücklich benannte Fragen-Datei wird geschrieben. Leer bedeutet bereit. Bei Fragen: gesammelt an Review geben; keine Kennung, Zahl oder Übersetzung schätzen. Eine vorhandene Fragen-Datei wird nicht überschrieben; neue Revision verwenden. Ohne --questions erscheinen Fragen nur in der Ausgabe. Fehlende Fakten bleiben unbekannt. Ungültig ausgefüllte Zahlen, unbekannte Einheiten/Kennungen und widersprüchliche jüngste Zeilen werden gemeldet.

Danach bauen:

```text
python tools/update_game_data.py build --base BASIS.zip --source LIEFERUNG --approval FREIGABE.json --output NEUES_PAKET
```

Der Ausgabeordner muss neu sein. Enthalten sind alle vier erzeugten Assets, Payload, Zahlenbilanz, Änderungsliste, lesbarer DATENBERICHT.md, Freigabe und unveränderte Quellkopien samt Manifest. Ergänzungslieferungen sind erlaubt: fehlende Kennungen bleiben erhalten. Zuerst werden Stat-Aliasse vereinheitlicht, dann die jüngsten Zielzeilen gewählt. Bekannte neuere Fakten werden durch ältere Lieferzeilen nicht zurückgesetzt. Ohne Datum bleibt die Angabe unbekannt; bei freigegebenen neuen Fakten wird kein Datum erfunden. Vorhandene Quellcodes für Zusatzangaben werden nur dann lexical an freigegebene Texte angebunden, wenn die Zuordnung eindeutig ist.

Prüfen: Stimmen erwartete Zahlen, neue Kennungen, neue/alte Werte, Quellen, unbekannte Felder und nicht in der Lieferung enthaltene Objekte? Zwei Builds müssen gleiche Bytes ergeben. Danach erzeugte Assets gemeinsam übernehmen, nicht von Hand nachbearbeiten. Tests führen Datenwahl, Konsole, Ark-Filter, Inventar-Export/-Import und Vergleich mit unverändertem Rechenkern aus. Browser-/Android-Oberflächenprüfungen laufen ausschließlich in CI. Schriftenprüfung beim Webbau meldet fehlende Zeichen; keine stillen Ersatznamen. Release und Veröffentlichung brauchen eine gesonderte Freigabe.

Optionale Felder: source_names ordnet Quellenkennungen lesbare Namen zu; units erlaubt ausdrücklich bestätigte zusätzliche Einheiten; legacy_source_patch benennt den alten Quellenstand. Eine einzelne neue Zahl oder ein neuer Name erfordert keine neue App-Regel. Eine neue Berechnungsregel gehört dagegen nicht in einen Datenupdate-Lauf.


## Ergänzungen Phase 2D-5

Doppelte Objektkennungen mit anderem Inhalt sind Rückfragen. Seteffekte haben die zusammengesetzte Kennung SetID, Threshold und Field. Zahlen müssen endlich sein. Typangaben einer Konsole werden gegen die gesperrten Felder der vorhandenen Maske geprüft. Ein einzelner fehlerhafter Ark-Typ beeinträchtigt in der App nur den zugehörigen Charakter. Ältere Lieferzeilen überschreiben bekannte jüngere Werte nicht; leere Felder löschen Bekanntes nicht. Widersprüche bei gleichem Datum werden gesammelt gemeldet. Die Obergrenze eines Zielbereichs gehört zur Zahlenbilanz.

Ein ausdrücklich gewünschtes Leeren wird in der Freigabe mit `entfernte_werte` angegeben: Liste von Objekten mit `table`, `id` und `field` (alle Strings). Beispiel: `{"table":"characters","id":"SYNTHETIC_CHARACTER","field":"MasterATK"}`. Bei guide_targets lautet die ID `BuildProfileID/StatID`. Das ist Teil der Review-Freigabe, nicht des Inventar-, Vergleichs- oder Planformats. Die jüngste freigegebene Zeile enthält im benannten Feld einen leeren Wert.

Optional bestätigt `vorhandene_werte_unveraendert: true`, dass vorhandene Spielwerte und Zuordnungen gleich bleiben. Das Werkzeug prüft die Behauptung selbst. Reine Ergänzungen und Namen sind möglich; eine geänderte alte Zahl führt zur Frage. Nur bei bestätigter Gleichwertigkeit werden frühere Paket-/Payload-Stempel als gleichwertig im Katalog geführt. Die App behandelt sie dann als aktuell, ohne Stücke oder Herkunft umzuschreiben. Ohne dieses Feld gilt unverändert der exakte aktuelle Stempel. Der echte aktuelle 1.6-Nachbau bleibt bytegleich; bei diesem App-Update ist kein erneutes Übernehmen nötig.

`names.tsv` ist optional. Schlüssel sind ObjectKind (ARK/SET/CHARACTER), ObjectID und Language. DisplayName kommt unverändert aus der Quelle; SourceObjectID, SourceID, RetrievedAtUTC, EvidenceClass, SourcePatch und DataStatus tragen die Herkunft. Unterschiedliche Namen je Schlüssel sind Rückfragen. Fehlende Namen sind kein Fehler: englischer Rückfall statt erfundener Übersetzung. Die App liefert bis zur angenommenen Research-Namenlieferung ausschließlich vorhandene englische Namen. Künstliche deutsche Namen bleiben Testdaten. Nur vorhandene Sprachen mit vollständiger Abdeckung durch beide bestehenden Schriften werden angeboten.

Unbekannte Zusatztabellen werden unverändert mitkopiert und als noch nicht verwendet genannt. Der Bericht zeigt Änderungen zuerst und nur geänderte Felder mit Alt/Neu; unveränderte Objekte werden gezählt. Am Ende werden Katalog und Ark-Typen durch dieselben reinen Lader wie in der App geprüft. Kein grafischer App-Start ist Teil des Offline-Werkzeugs.

### Änderungsliste Revision 0 → 1

Tabellenübergreifende Schutzregeln, explizite Leerungsfreigabe, geprüfte gleichwertige Datenstände, Namenstabelle und kurzer Bericht dokumentiert. Keine Änderung an öffentlichen gespeicherten Nutzdatenformaten.


## Angenommene Lieferung 1.6B

Der Quellordner data/patch_1_6B_r1/source enthält die freigegebenen öffentlichen Dateien und das originale Manifest. Das private Research-CHANGELOG wird nicht ausgeliefert. Der vollständige Bau erfolgt gegen alle 24 Originaldateien und die unveränderte Freigabe; CI erzeugt für die 23 öffentlichen Dateien ein eigenes Manifest. Nur die beiden manifestabhängigen Payload-Kennungen werden beim CI-Vergleich getrennt gegen die Freigabe geprüft. Alle übrigen Asset-Inhalte müssen identisch sein. Die 2D-5-Testbasis bleibt unverändert erhalten. Ältere gültige Ark- und Set-Kennungen sind auch für Namen zugelassen; unbekannte Kennungen und eine falsche Objektart bleiben Rückfragen.

132 angenommene Namen (Deutsch/Englisch), zwei zusätzliche Arks mit Werten ausschließlich für die gelieferte Stufe 80. Keine Hochrechnung. Bestehende Spielwerte und die 192 Ziele bleiben unverändert. Der vorherige Datenstand ist ausdrücklich gleichwertig: keine erneute Übernahme und keine Änderung gespeicherter Nutzdaten. Der bestehende abgeleitete Prüf-Cache darf nach vollständiger Prüfung erneuert werden (Nutzerentscheidung zu 2D-5b); seine Zeigerdatei ist keine Nutzdatenänderung.
