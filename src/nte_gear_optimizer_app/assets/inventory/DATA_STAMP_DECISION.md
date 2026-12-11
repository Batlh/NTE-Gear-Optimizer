# Entscheidung Review – Datenstand im Inventar (INV-T03/T04), Rückfrage Builder 2C-2

Revision 0 · 2026-12-11 · Verfasser: Review (Claude Opus 5.5) · Status: gültig · SHA-256 dieser Datei in der Begleitdatei `ENTSCHEIDUNG_REVIEW_2C2_DATENSTAND.md.sha256`

## Frage des Builders

Für INV-T03/T04 fehlt eine freigegebene Zuordnung `data_stamp` → RulesetID/Revision. Gilt nur der aktuelle 1.5-Stempel als bekannt und alles andere als UNKNOWN?

## Entscheidung

**Keine Zuordnungstabelle, kein Eingriff in Resolver, Allowlist oder Rechenkern.**

1. **Der Datenstand gehört zu den Eingaben, nicht zum Rechenweg.** Gerechnet wird immer mit dem aktuell ausgelieferten Paket. Der `data_stamp` eines Datensatzes sagt nur, mit welchem Paket die Werte erfasst wurden.
2. **Stempel gleich dem aktuellen** (`NTE_PATCH_1.5` mit dem App-Hash): kein Hinweis.
3. **Jeder andere, formal gültige Stempel:** laden, mit dem aktuellen Paket rechnen und sichtbar „anderer Datenstand – Ergebnis vorläufig“ zeigen, also **INV-T03**. Das ist dieselbe Regel wie in 2C-1 und gilt für Vergleiche und Inventar gleich. Der Hinweis bleibt bis zur ausdrücklichen Übernahme (Schritt 1.1 des Auftrags).
4. **INV-T04 (abhängige Berechnung nicht verfügbar) wird in 2C-2 nicht angewendet.**
   - Begründung: Es gibt derzeit nur einen bekannten Stempel. Mit T04 wäre jeder andere Stempel gesperrt, auch ein späteres 1.5-r2- oder 1.6-Paket. Das wäre eine unbegründete Sperre im Kernpfad.
   - Ein **strukturell ungültiger** `data_stamp` (falsche Schlüssel, Hash nicht 64 Hex-Zeichen) bleibt wie bisher ein Abweisungsgrund nach Schema bzw. INV-S01.
5. **Nachweis:** Das Verhalten wird mit Tests belegt: aktueller Stempel, anderer gültiger Stempel, ungültiger Stempel. In `ERGEBNIS.md` wird es als Review-Entscheidung vermerkt. Research gleicht die Regel T04 später an; das ist kein Blocker für 2C-2.

---

## INITIALTEXT FÜR ZIELINSTANZ

- **Zielinstanz:** Builder (GPT-6.1 Sol, laufender Auftrag 2C-2, Stand `builder\v029_phase2a\stand_20261211_01\`)
- **Auftrag:** Antwort auf die Rückfrage zu INV-T03/T04, gemäß dieser Datei, Revision 0. Ihr SHA-256 steht in der Begleitdatei `ENTSCHEIDUNG_REVIEW_2C2_DATENSTAND.md.sha256`.
- **Ablage:** `D:\NTE Research Audit Claude\review\R9_KERNPFAD\`

Der folgende Text ist 1:1 als Antwort an den Builder weiterzugeben:

````text
Antwort Review zu INV-T03/T04: D:\NTE Research Audit Claude\review\R9_KERNPFAD\ENTSCHEIDUNG_REVIEW_2C2_DATENSTAND.md, Revision 0, SHA-256 in der Begleitdatei ENTSCHEIDUNG_REVIEW_2C2_DATENSTAND.md.sha256. Hash maschinell prüfen und in INPUT_HASHES.json binden; bei Abweichung STOP.

Kurzfassung (maßgeblich ist die Datei):
- Keine Zuordnungstabelle data_stamp → RulesetID, kein Eingriff in Resolver, Paket-Allowlist oder Rechenkern.
- Gerechnet wird immer mit dem aktuellen Paket; data_stamp beschreibt nur die Herkunft der Eingaben.
- Gleich dem aktuellen Stempel: kein Hinweis. Jeder andere formal gültige Stempel: laden, mit aktuellem Paket rechnen, sichtbar „anderer Datenstand – Ergebnis vorläufig“ (INV-T03), Hinweis bis zur ausdrücklichen Übernahme. Gilt für Vergleiche und Inventar gleich.
- INV-T04 (Berechnung nicht verfügbar) in 2C-2 NICHT anwenden. Strukturell ungültiger data_stamp bleibt Abweisung nach Schema/INV-S01.
- Tests für aktuellen, anderen gültigen und ungültigen Stempel; in ERGEBNIS.md als Review-Entscheidung vermerken.

Danach mit 2C-2 weiterarbeiten wie im Auftrag (Revision 1); Kontingent und Checkpoints wie gehabt, am Ende STOP für Review.
````
