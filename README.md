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
pytest                                 # Tests
```

Ausgabe: `output/poster_<index>_<sprache>_<format>.{pdf,png,svg}`. Das PDF ist die Vektor-Druckvorlage
(Schriften eingebettet, Seitengröße = Posterformat), PNG mit 100 (A0) / 150 (A1) / 200 dpi (A2).

## Formate und Relevanz

`config/formats.json`: A0 (1189×841 mm), A1 (841×594 mm), A2 (594×420 mm), jeweils Querformat.
Jede Reihe (`config/series.json`) und jedes Ereignis (`config/events/*.json`) hat ein **Relevanz-Level**:
1 = unverzichtbar, 2 = wichtig, 3 = Detail. `series_max_level` / `events_max_level` je Format filtern.
A0/A1 zeigen alles (alle Reihen, 211 Ereignisse), A2 nur Level 1–2 (ohne Bitcoin/Umsatz, 88 Ereignisse).
Das Level bestimmt außerdem Schriftgröße/Fettdruck (Level 1 fett) und die Platzierungsreihenfolge.

## Konfiguration

| Datei | Inhalt |
|---|---|
| `config/settings.json` | Sprache, nationaler Index, Format, Theme, Zeitraum, Krisenphasen, Exportformate |
| `config/series.json` | Blöcke und Reihen (Skala, Band, Ticks, Linienstil, Beschriftung, Level) |
| `config/events/global.json` | Globale Ereignisse: Datum, Level, Ankerreihe (`anchor`, `anchor_alt`), `precision` |
| `config/events/national_<id>.json` | Ereignisse des nationalen Index (immer an dessen Kurve) |
| `config/national/<id>.json` | Index-Definition (Yahoo-Symbol, Name, Ereignisdateien) |
| `config/i18n/<sprache>/` | `ui.json` (Titel, Beschriftungen, Anmerkungen), `events.json`, `national_<id>.json` |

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
* `src/theme.py` – Farben und Linienstile (Standard: `paper`, der Referenzlook).

## Hinweise

* Datenlizenz: siehe `data/SOURCES.md` (Yahoo Finance ist für kommerzielle Nutzung kritisch).
* Gold ist der Future `GC=F` (Schlusskurse), Öl der Brent-Spotpreis (FRED), die Rendite 10J ist die
  US-Treasury-Rendite sowie die Euroraum-AAA-Kurve der EZB.
* Ereignistexte wurden recherchiert und gegen die Datenreihen geprüft; vor dem Verkauf bitte redaktionell prüfen.
