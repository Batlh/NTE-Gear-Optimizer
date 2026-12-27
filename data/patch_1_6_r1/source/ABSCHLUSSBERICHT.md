# Abschlussbericht – Patch 1.6 Teil A, Nachbesserung

Revision 1 · 2026-12-25 · Lieferung zur unabhängigen Prüfung

Maßgeblich ist REVIEW_RESEARCH_PATCH16_v029-1.md, Revision 0, SHA-256 E250AA365D48496653771BD95FB3BCEFC6262FDBD8507E3DBB7BE2C7860BDE8E. Die Eingangsprüfung bestätigt diese Datei sowie das Vorgängermanifest FD15CDC6CA5236D9B202B56CA1713649B2E3131824C3E671FC5CB8CADA88F8EB und alle 57 dort gelisteten Dateien. Der alte Stand bleibt unverändert. Kein Eingriff in App, Builder oder Review.

## Erledigte Findings

M01: Die 14 ursprünglich neuen Zielwertzeilen mit STAT_CYCLE oder STAT_BREAK verwenden jetzt die jeweiligen _INTENSITY-Kennungen. Die anschließende Profilzuordnung vervielfacht Zankous gemeinsame Beobachtung für beide Profile. stat_aliases.tsv enthält genau zwei entschiedene Zuordnungen mit Review-Beleg; alte 1.5-Zeilen bleiben unverändert.

M02: Prydwen wurde gezielt selbst gelesen. Alle Mixing-Zahlen stimmen mit der Review-Tabelle überein. Zwölf neue Zeilen für e8=Q# Mixing II–IV ergänzen I und V; nun stehen alle fünf Stufen mit jeweils vier getrennten Feldern bereit. P16-A1A2-G04 ist geschlossen. Keine Interpolation, keine Panelwirkung abgeleitet.

M03: Nitsa wurde im Icy-Veins-Konsolenwerkzeug selbst ausgewählt. Die gerenderten Zellmerkmale und das sichtbare Raster bestätigen (1,1);(3,4);(4,3);(4,4);(5,5), also fünf gesperrte und 20 nutzbare Felder. Stimmt mit Review überein. P16-A1A2-G02 ist geschlossen. Dies ist eine Guide-Beobachtung, keine Spielgegenprobe; der erlaubte Ersatzbeleg wurde nicht benötigt.

M04: Zankous sieben gemeinsame Zielwerte sind sowohl BUILD_ZANKOU_MAIN_DPS als auch BUILD_ZANKOU_SUB_DPS zugeordnet. Daffodills sieben Werte der Variante Awakening 2+ mit A3/A5 sind dem neuen Vorschlag BUILD_DAFFODILL_A2_A3_A5 zugeordnet. Keine neue Zielwertzeile hat eine leere Profilkennung. Die Zuordnung von Zankous zwei Prioritätslisten bleibt offen.

L01: README legt fest: je Profil und Stat gilt der jüngste Abruf; ältere Beobachtungen sind Historie. Der Prüfer erzwingt eindeutige neue Schlüssel aus Profil, Stat und Quelle. Es handelt sich um eine Datenregel, nicht um bereits geändertes App-Verhalten.

L02: Nitsas ANG 676 wird als Guide-Angabe mit sehr wahrscheinlicher Stufe 80 geführt. Die Exe-Gegenprobe stammt aus Review: gleiche Guide-Zahl 676 und QQ-Bestandteile 85 + 336 + 255 bei Stufe 80 mit vollem Aufstieg. Keine eigene erneute Exe-Erhebung in diesem Lauf. Diese Analogie bestätigt weder Nitsas konkrete Aufstiegsstufe noch eine Stufenkurve. MasterATK, MasterHP und MasterDEF bleiben leer; LP und VER bleiben UNVERIFIED.

L03: Dieser Bericht beschreibt nur den aktuellen Stand. NGA war nach Nutzerfreigabe lesbar; die verlinkte QQ-Liste endet bei Elyms und enthält keinen identifizierten Nitsa-Masterdatensatz. Im Nachbesserungslauf kein neuer NGA-/QQ-Abruf. Die Wunschliste enthält nur noch einen optionalen Nitsa-Attributbeleg. Alte Zugangsbeobachtungen bleiben als historische Rohbelege gekennzeichnet.

## Prüfergebnis

verify_patch16.py Revision 1: PASS, keine Baseline-Bindungsfehler, keine Datenfehler. Alle 27 alten 1.5-TSV-Tabellen sind bytegleiche Präfixe. Alle 13 tatsächlichen Fehlerproben werden mit ihren erwarteten Fehlerkennungen erkannt. 228 Zielwertzeilen insgesamt: 36 historische 1.5-Zeilen und 192 neue Beobachtungs-/Profilzeilen. FINAL_AUDIT.json bestätigt zusätzlich die unveränderten 57 Vorgängerdateien, Quellenbeleg-Hashes, die drei korrigierten Profilbindungen, leere Nitsa-Masterfelder und unveränderte Konflikt- und Komponentenbestände. Die neuen eigenen Lesungen widersprechen dem Review nicht.

Zwei geerbte Belegverweise aus source_observations.tsv beziehen sich auf die historische 1.5-README bzw. die damalige input_hashes.tsv. Der zusätzliche Audit hat zunächst gegen die heutigen gleichnamigen Dateien geprüft und deshalb angehalten. Die beiden erwarteten Hashes stimmen exakt mit der bereits gebundenen 1.5-Baseline überein. EVIDENCE_RESOLUTION.tsv dokumentiert die tatsächlichen Pfade; keine alte Beobachtungszeile wurde dafür verändert. Die übrigen Belegdateien werden direkt im neuen Lieferordner geprüft.

Die Prüfung beweist Struktur und die festgelegten Datenregeln, nicht die Wahrheit sämtlicher übernommenen Quellen. Es wurde keine Produktbewertung oder Release-Freigabe vorgenommen. Der App-Fehler A01 ist ausdrücklich Builder-Scope und hier nicht umgesetzt.

## Verbleibende Lücken und Nutzerfragen

Nitsas exakte Grundwerte und Level-/Aufstiegsbestandteile, vollständige Ark-Levelreihen, ungebundener Guide-Kontext sowie die schon dokumentierten übrigen Lücken bleiben offen. Zankous Prioritätszuordnung bleibt offen; Mint hat weiterhin eine unvollständige Prioritätsliste. Die übernommenen 1.5-Zahlen behalten ihren alten Quellenstand, sofern keine neue Beobachtung danebensteht. Eine Lücke sperrt nur die betroffene Angabe. Keine neue Nutzerentscheidung für diesen Korrekturlauf nötig.

Teil B wurde nicht begonnen. Keine Werte für Ellie, The Flower Theater oder Sinclair erhoben. Kein Produktcode, keine Nutzerbilder oder Guide-Grafiken in der Lieferung. Kontingent während dieses Laufs zuletzt 78 % verfügbar; kein Reset.

STOP WAITING_FOR_REVIEW
