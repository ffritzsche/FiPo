# FinancePoster

Erzeugt ein Wandposter „Börse und Wirtschaft 2006–2026“ im Look der MLP-Referenzgrafik
(`Reference/`): Aktienindizes, Zinsen, Währungen, Rohstoffe und Krypto als überlagerte Kurven mit
eigener Randskala, dazu ~210 kurze Ereignistexte direkt an der betroffenen Kurve.

## Schnellstart

```bash
pip install -r requirements.txt
python src/main.py --fetch            # Daten laden (einmalig / zur Aktualisierung)
python src/main.py --format all       # A0, A1 und A2 -> output/*.pdf|png|svg
python src/main.py --format A2 --only png
python src/main.py --format A1 --event-lines all   # Variante mit Zeitlinien für alle Ereignisse
python src/main.py --event-lines off               # ohne Zeitlinien
python src/main.py --credits                       # mit Kurator-Nennung im Titelfeld (Text: ui.json "credits")
pytest                                 # Tests
```

Ausgabe: `output/poster_<index>_<sprache>_<format>.{pdf,png,svg}`. Das PDF ist die Vektor-Druckvorlage
(Schriften eingebettet, Seitengröße = Posterformat), PNG mit 100 (A0) / 150 (A1) / 200 dpi (A2).

## Formate und Relevanz

`config/formats.json`: A0 (1189×841 mm), A1 (841×594 mm), A2 (594×420 mm), jeweils Querformat.
Jede Reihe (`config/series.json`) und jedes Ereignis (`config/events/*.json`) hat ein **Relevanz-Level**:
1 = unverzichtbar, 2 = wichtig, 3 = Detail. `series_max_level` / `events_max_level` je Format filtern.
A0/A1 zeigen alle Reihen und Level, A2 nur Level 1–2 (ohne Umsatz, rund 90 Ereignisse). A0 nutzt Maßstab 1,25 statt 1,41, damit mehr Details Platz finden.
Das Level bestimmt außerdem Schriftgröße/Fettdruck (Level 1 fett) und die Platzierungsreihenfolge.

## Darstellung

* **Ereignislinien:** Jedes Ereignis bekommt eine senkrechte Zeitlinie durch alle Blöcke. Sie ist am Ankerpunkt
  kräftig und wird mit Abstand blasser und dünner; weniger relevante Ereignisse sind insgesamt blasser.
  Standard: A0/A1 Level 1–2, A2 Level 1 (`event_lines_max_level` in `formats.json`); `--event-lines all|off`;
  dauerhaft abschalten mit `"event_lines": {"enabled": false}` in `settings.json`.
* **Ausweich-Graphen:** Jedes Ereignis hat eine Liste möglicher Kurven (`anchors`, bevorzugte zuerst). Der Solver
  wählt die Kurve, an der der Text nah und ohne Gedränge Platz findet (Malus je Ausweichrang und je Nachbartext).
* **Textklammern:** Ein dünner Teilrahmen markiert die Seite der Textbox, an der die Verbindungslinie ankommt ([ ] an einer Seite, Linie mit Endhaken oben/unten, L-Form an einer Ecke). Schalter `"event_brackets"` in `settings.json` (Standard an), `--brackets on|off`.
* **Verbindungslinien kreuzen sich nicht** und laufen nicht durch Texte; das Kreuzen fremder Kurven wird vermieden.
  Findet ein Detail-Ereignis (Level 3, auf A2 auch Level 2) keinen sauberen Platz, entfällt es und wird in der
  Konsole unter `UNPLACED` gemeldet; Level 1 wird immer gesetzt.
* **Zinsblock:** oben Inflation USA/Euroraum (eigene Skala, 2-%-Ziel gestrichelt), darunter Leitzinsen und
  10-jährige Renditen auf gemeinsamer Skala; darunter die US-Zinskurve 10J–2J mit eingefärbter Inversion.
  Rot = Euroraum, Schwarz = USA; Rendite gestrichelt. Bitcoin ist deaktiviert (`"enabled": false` in `series.json`).
* **Glossar** im Fuß: `config/i18n/de/glossary.json`; es erscheinen nur Begriffe, die in den gezeigten Texten vorkommen.

* **Ereignisse ohne Stichtag** (Trends): `precision` `year`, `early`, `mid`, `late` oder `turn` (Jahreswende; Datum = 1. Januar des späteren Jahres) – Beschriftung z. B. „Mitte 2017“, ohne senkrechte Zeitlinie.

## Konfiguration

| Datei | Inhalt |
|---|---|
| `config/settings.json` | Sprache, nationaler Index, Format, Theme, Zeitraum, Krisenphasen, Exportformate |
| `config/series.json` | Blöcke und Reihen (Skala, Band, Ticks, Linienstil, Beschriftung, Level) |
| `config/events/global.json` | Globale Ereignisse: Datum, Level, Ankerreihe (`anchor`, `anchor_alt`), `precision` |
| `config/events/national_<id>.json` | Ereignisse des nationalen Index (immer an dessen Kurve) |
| `config/national/<id>.json` | Index-Definition (Yahoo-Symbol, Name, Ereignisdateien) |
| `config/i18n/<sprache>/` | `ui.json` (Titel, Beschriftungen, Anmerkungen), `events.json`, `national_<id>.json`, `glossary.json` |

**Anderen Index** (z. B. FTSE): `config/national/ftse.json` + `config/events/national_ftse.json` +
`config/i18n/de/national_ftse.json` anlegen, dann `--index ftse --fetch`.
**Andere Sprache:** `config/i18n/en/` mit denselben Dateien/Schlüsseln anlegen, dann `--locale en`
(Ereignisse ohne Text werden übersprungen und gemeldet).

## Technik

* `src/data.py` – Downloads (FRED, EZB, Frankfurter, Yahoo), Cache in `data/*.csv`, `_meta.json`;
  fehlschlagende Downloads lassen die vorhandene Datei bestehen, fehlende Reihen werden im Poster ausgelassen.
* `src/layout.py` – Textmessung/Umbruch mit gebündelten Liberation-Fonts (OFL), Belegungsraster mit
  Summed-Area-Table, Platzierung: nächster freier Platz zum Ankerpunkt, Verbindungslinie + Punkt.
* `src/render.py` – Zeichnung in mm-Koordinaten (1 Einheit = 1 mm), Maßstab pro Format.
* `src/theme.py` – Farben und Linienstile: Standard `white`, beige Variante wie die Vorlage mit `--theme paper`.

## Hinweise

* Datenlizenz: siehe `data/SOURCES.md` (Yahoo Finance ist für kommerzielle Nutzung kritisch).
* Gold ist der Future `GC=F` (Schlusskurse), Öl der Brent-Spotpreis (FRED), die Rendite 10J ist die
  US-Treasury-Rendite sowie die Euroraum-AAA-Kurve der EZB.
* Ereignistexte wurden recherchiert und gegen die Datenreihen geprüft; vor dem Verkauf bitte redaktionell prüfen.
