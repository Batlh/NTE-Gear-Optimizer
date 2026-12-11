# Entscheidung Review – Inventarübernahme nur in „aktuelles Teil“ und „neues Teil“, Rückfrage Builder 2C-2

Revision 0 · 2026-12-11 · Verfasser: Review (Claude Opus 5.5) · Status: gültig · SHA-256 dieser Datei in der Begleitdatei `ENTSCHEIDUNG_REVIEW_2C2_UEBERNAHME.md.sha256`

## Frage des Builders

Soll die Inventarübernahme ausschließlich „aktuelles Teil“ und „neues Teil“ bedienen? Einzelne Teilwerte dürfen die Gesamtwerte des Charakters nicht ersetzen.

## Entscheidung

**Ja.** Die Rückfrage ist berechtigt; mein Auftrag war hier falsch formuliert.

- In Schritt 4 von `AUFTRAG_BUILDER_v029_PHASE2C2.md` (Revision 1) gilt „aus Inventar wählen“ **nur** für **X (aktuelles Teil)** und **Y (neues Teil)**.
- Die Gruppe „aktuell“, also die Gesamtwerte des Charakters, wird **nie** aus dem Inventar befüllt. Sie bleibt reine Eingabe.
- Diese Entscheidung ersetzt in Schritt 4 die Formulierung „neben aktuell, X und Y“. Der übrige Schritt 4 gilt unverändert: Referenz, Prüfsumme, Schnappschuss, eindeutige Stat→Feld-Zuordnung, „nicht übernehmbar“ und „Inventarstück geändert“.
- **Tests:** Übernahme in X und in Y. Die Gesamtwerte bleiben bei jeder Übernahme unverändert.

---

## INITIALTEXT FÜR ZIELINSTANZ

- **Zielinstanz:** Builder (GPT-6.1 Sol, laufender Auftrag 2C-2, Stand `builder\v029_phase2a\stand_20261211_01\`)
- **Auftrag:** Antwort auf die Rückfrage zur Inventarübernahme, gemäß dieser Datei, Revision 0. Ihr SHA-256 steht in der Begleitdatei `ENTSCHEIDUNG_REVIEW_2C2_UEBERNAHME.md.sha256`.
- **Ablage:** `D:\NTE Research Audit Claude\review\R9_KERNPFAD\`

Der folgende Text ist 1:1 als Antwort an den Builder weiterzugeben:

````text
Antwort Review zur Inventarübernahme: D:\NTE Research Audit Claude\review\R9_KERNPFAD\ENTSCHEIDUNG_REVIEW_2C2_UEBERNAHME.md, Revision 0, SHA-256 in der Begleitdatei ENTSCHEIDUNG_REVIEW_2C2_UEBERNAHME.md.sha256. Hash maschinell prüfen und in INPUT_HASHES.json binden; bei Abweichung STOP.

Kurzfassung (maßgeblich ist die Datei): Ja. „Aus Inventar wählen“ nur für X (aktuelles Teil) und Y (neues Teil). Die Gesamtwerte des Charakters („aktuell“) werden nie aus dem Inventar befüllt. Das ersetzt in Schritt 4 die Formulierung „neben aktuell, X und Y“; der Rest von Schritt 4 bleibt. Tests: Übernahme in X und Y, Gesamtwerte bleiben jeweils unverändert.

Danach mit 2C-2 weiterarbeiten wie im Auftrag (Revision 1); Kontingent und Checkpoints wie gehabt, am Ende STOP für Review.
````
