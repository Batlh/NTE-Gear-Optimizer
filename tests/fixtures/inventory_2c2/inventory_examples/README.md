# Synthetische Inventarbeispiele

Revision 1 · 2026-12-11 · Status: TEST_DATA_ONLY · löst Revision0 ab, erhalten als README_REV_1.md.

Alle UUIDs, Stückkombinationen, Zeitstempel und Eingaben in diesen Beispielen sind synthetisch, keine Besitz-/Drop-/Spielbelege und keine Release-Werte. Die Uhrzeit 00:00:00Z ist bewusst ein Testliteral, kein geschätztes Quellen-Abrufdatum. Wo Zahlen einem Quellenpunkt ähneln, macht das die zusammengestellte Probe nicht zu einer Beobachtung. SOURCE-Klasse immer SYNTHETIC. In Produktion niemals zu USER_INPUT/CONFIRMED hochstufen.

Jede nummerierte JSON ist ein vollständiger Inventar-Transport. expectations.json und ../BEISPIEL_ERWARTUNGEN.tsv benennen erwartete Strukturprüfung und lokale Folge. ANNEHMEN bedeutet für diese Tests Struktur/Identität gültig, nicht global als Spielroll bestätigt. Allgemeine Quellen-/Patchlücken gelten zusätzlich. Drei changed_-Beispiele enthalten bewusst eine falsche Prüfsumme, je eines für Modul, Kassette und Ark. Ungültige Datensätze mit ansonsten passendem Hash zeigen: Hash ist kein Gültigkeits- oder Echtheitsnachweis.

Bekannte synthetische Builds für Zuordnungsproben: synthetic-build-1 und synthetic-build-2. Andere Produktzustände werden nicht behauptet. Bei Zuordnungsfehlern bleibt das gültige Stück bestehen. Beispiel31 und35 behalten Typabweichungszuordnungen für PLANNED/EQUIPPED mit Hinweis. Gemeinsamer Kopf wie2C1, kein patch-Kopfwert. Neue size_max_-Proben sind synthetische Grenzgrößenproben, keine Spielwerte.

03_ark nutzt einen bekannten alten Arkpunkt; Beispiel16 absichtlich unbekannte Werte am gültigen Aufstiegsrand, keine Ark-Kurveninterpolation.

Kein Code/ausführbarer Inhalt in der Lieferung. expected-Felder gehören nicht zum exportierbaren Nutzerdatensatz. Byte-Kanonisierungsvektoren in ../CANONICAL_VECTORS.json sind eigene Testbeschreibungen, keine Inventarimporte.
