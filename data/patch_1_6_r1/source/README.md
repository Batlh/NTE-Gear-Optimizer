# Patch 1.6 Teil A – Nachbesserung

Revision 1 · 2026-12-25 · PROPOSED_PENDING_REVIEW

Gültige Lieferung nur in diesem delivery-Ordner. Grundlage ist stand_20261225_01/delivery, Manifest FD15CDC6CA5236D9B202B56CA1713649B2E3131824C3E671FC5CB8CADA88F8EB. Maßgeblicher Review: REVIEW_RESEARCH_PATCH16_v029-1.md, Revision 0, SHA-256 E250AA365D48496653771BD95FB3BCEFC6262FDBD8507E3DBB7BE2C7860BDE8E. Der unsuffigierte Vorentwurf gilt nicht.

## Verwendung der Beobachtungen

Je Profil und Wert (BuildProfileID, StatID) gilt die Zeile mit dem jüngsten RetrievedAtUTC. Ältere Zeilen sind Historie, keine zweite gleichzeitig zu erfüllende Zielvorgabe. Pro Profil, Wert und Quelle gibt es nur eine neue Zielwertzeile. Gleiche Zeitstempel mit abweichenden Angaben sind als Konflikt zu prüfen; diese Lieferung erfindet dafür keinen Gewinner. SourcePatch bleibt der tatsächlich belegte Quellenstand; ein neuer Abruf bestätigt nicht automatisch Patch 1.6. Fehlender Team-/Mixing-/Bonuskontext bleibt BASIS_UNVERIFIED.

Die 27 alten 1.5-TSV-Tabellen sind bytegleich als Präfix enthalten. Die neue Nachbesserung korrigiert nur die dahinterstehenden 1.6-Beobachtungen und ergänzt Daten. stat_aliases.tsv enthält genau die zwei von Review M01 entschiedenen Zuordnungen. Neue Zielwerte verwenden die kanonischen _INTENSITY-IDs. Keine Änderung an alten Modul-, Kassetten- oder Inventarstücken und kein Eingriff in die App.

Zankous gemeinsamer Zielwertsatz ist beiden vorhandenen Profilen zugewiesen. Seine zwei Prioritätslisten bleiben ungeklärt zugeordnet. BUILD_DAFFODILL_A2_A3_A5 ist ein Profilvorschlag für Awakening 2+ mit Slots A3 und A5; kein stiller Eingriff in ein bestehendes Profilregister. ID_VORSCHLAE.tsv führt ihn.

Für e8=Q# stehen alle fünf Mixing-Stufen mit je vier beobachteten Werten bereit. Mental- und Psyche-Schaden sind getrennt. Krit-Schaden wirkt laut Quelle 25 Sekunden nach Mental-Schaden; keine Panelwirkung behauptet. Nitsas fünf gesperrte Rasterfelder und 20 nutzbare Felder wurden im Icy-Browser selbst gelesen und stimmen mit Review überein. Die übrigen 26 Geometrien behalten ihre bisherige Provenienz.

Nitsas Guide-ANG 676 ist sehr wahrscheinlich Stufe 80. Die Exe-Gegenprobe stammt aus Review L02; sie belegt keine Nitsa-Stufenkurve. MasterATK, MasterHP, MasterDEF und die exakten Level-/Aufstiegsbestandteile bleiben leer. LP und VER sind UNVERIFIED.

## Quellen, Prüfung und historische Artefakte

CORRECTION_EVIDENCE.json dokumentiert eigene neue Lesungen, Zeitqualifikation und Review-Abgleich. CORRECTIONS.tsv führt die Datenkorrekturen. CURRENT_INPUT_HASHES.tsv prüft den tatsächlichen -1-Reviewpfad und den Vorgängerstand einschließlich aller 57 Manifestdateien. input_hashes.tsv erhält die historische 1.5-Tabelle als Präfix und ergänzt aktuelle Bindungen; Windows unterscheidet INPUT_HASHES.tsv und input_hashes.tsv nicht.

numeric_source_evidence.json und verify_patch15_REV_2.py sind historische 1.5-Artefakte. numeric_evidence.json, A1A2_ERRATUM_UNITS.json, A3A4_*.json, A5A6_snapshot_type_comparison.json und patch16_field_evidence.json sind unveränderte Beobachtungen der ersten 1.6-Lieferung. Deren damalige Lücken und Zugangslagen sind Historie; maßgeblich sind die aktuellen TSVs, CORRECTION_EVIDENCE.json und ABSCHLUSSBERICHT.md. NGA_ACCESS.json protokolliert den früheren Zugang vor Nutzerfreigabe; NGA_QQ_NACHPRUEFUNG.md den später erfolgreich gelesenen Stand. Keine noch bestehende Gastsperre behaupten.

Aktueller Prüfer: verify_patch16.py, Revision 1; VALIDATION_REPORT.json. Er prüft Daten und Fehlerproben, keine Release-Freigabe. MANIFEST.tsv enthält alle Lieferdateien außer sich selbst, Sidecar und Chat-Ausgabe. Deren eigener Hash steht ausschließlich im Chat. Keine Nutzerbilder, Guide-Texte oder Grafiken im Paket. Keine Produktumsetzung, Teil B nicht begonnen. Eine Lücke sperrt nur die betroffene Angabe.
