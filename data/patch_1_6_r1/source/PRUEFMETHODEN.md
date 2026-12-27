# Prüfmethoden – Patch 1.6 Nachbesserung

Revision 1 · 2026-12-25

Aufruf: Python verify_patch16.py <delivery-Ordner>. Optional --baseline <1.5-Lieferung>. --selftest-only führt alle 13 Fehlerproben aus. Der Prüfer schreibt keine Dateien; JSON auf stdout, Exit 0 nur bei PASS.

Die gebundene 1.5-Baseline wird über den festen Manifest-Hash und alle darin verzeichneten Dateien geprüft. Alle 27 alten TSV-Dateien müssen bytegleiche Präfixe sein. Neues TSV: UTF-8 ohne BOM, LF, reiner Tab-Split, keine Neuinterpretation als CSV. Quellen-IDs neuer Zeilen müssen in sources.tsv auflösbar sein. Künftige Charaktere/Arks dürfen nicht in operative Tabellen gelangen; e8=Q# muss zeichengenau erhalten sein.

Zusatzregeln gelten für neue Zielwerte nach dem alten 1.5-Präfix: Profilpflicht, keine STAT_CYCLE/STAT_BREAK, keine doppelten Schlüssel aus Profil/Stat/Quelle. stat_aliases.tsv enthält exakt die beiden erlaubten Mappings. Der Prüfer verlangt für e8=Q# alle 20 eindeutigen Kombinationen aus fünf Mixing-Stufen und vier Feldern und vergleicht die gelesenen Zahlen und Einheiten. Nitsa muss genau die fünf belegten Sperrfelder und 20 nutzbare Felder haben. Alte Stat-IDs in unveränderten 1.5-Daten werden nicht nachträglich verändert oder abgewiesen.

Ein gültiger synthetischer Datensatz wird tatsächlich geprüft. Danach werden 13 fehlerhafte Datensätze im Speicher erzeugt und durch dieselbe Validierung geprüft: alte Zeile verändert; unbekannte Quelle; künftiger Charakter; falsche Ark-Schreibweise; fehlendes Profil; beide alten Stat-Aliase je einmal; doppelter Zielwertschlüssel; fehlende Mixing-Stufe; falscher Mixing-Wert; fehlende Sperrzelle; falsche nutzbare Zellanzahl; falsche Aliaszuordnung. Eine Probe gilt nur bei der konkreten erwarteten Fehlerkennung als erkannt. Syntaxfehler gelten nicht als erkannte Mutation.

Grenzen: kein Wahrheitsbeweis sämtlicher Quellen, keine neue Stufenkurve, keine Produkt-/Release-Freigabe. Die Eindeutigkeit prüft nur neue Ziele; die in README erklärte Auswahl des jüngsten Abrufs ist eine Datenverwendungsregel, kein umgesetzter App-Selektor. Herkunftsevidenz und aktuelle Korrekturen bleiben getrennt von historischen Rohbelegen.
