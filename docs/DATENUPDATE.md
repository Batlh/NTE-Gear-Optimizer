# Spieldaten aktualisieren

Revision 0 · 2026-12-28 · Builder · Offline-Datenwerkzeug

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
