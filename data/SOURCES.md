# Datenquellen und Lizenzlage (Stand 01.01.2027, Daten bis 30.12.2026)

Keine Rechtsberatung – vor dem Verkauf mit einer Anwältin/einem Anwalt (Marken-/Urheberrecht) prüfen.

## Aktuell verwendete Quellen

| Reihe | Abruf heute | Rechteinhaber der Daten | Kommerzielle Nutzung |
|---|---|---|---|
| EZB-Leitzins, HVPI, EUR/USD-Referenzkurs | EZB (Data Portal: EXR, HICP – seit 2026 neuer Datenfluss HICP, ältere Werte aus ICP; Leitzinstabelle) | EZB / ESZB | **frei mit Quellenangabe** („Quelle: EZB-Statistiken“), Daten unverändert; gilt nicht für Daten Dritter |
| Rendite Bundesanleihen 10J | Bundesbank (BBSIS, Zinsstrukturkurve 10 Jahre) | Bundesbank / ESZB | **frei mit Quellenangabe** (ESZB-Regel) |
| Fed Funds, US-Renditen 2J/10J, US-VPI, Brent-Spot | FRED (St. Louis Fed) | Fed Board, US-Treasury, BLS, EIA (US-Behörden) | Die Ursprungsdaten der US-Behörden sind gemeinfrei; **FRED selbst** erlaubt aber nur nicht-kommerzielle Nutzung ohne Weiteres → besser direkt bei den Behörden abrufen (siehe unten) |
| DAX, STOXX Europe 600 | Yahoo Finance | ISS STOXX (Deutsche Börse) | **Lizenz nötig**; DAX® und STOXX® sind eingetragene Marken |
| S&P 500, Umsatz S&P 500 | Yahoo Finance | S&P Dow Jones Indices | **Lizenz nötig** (Vervielfältigung nur mit schriftlicher Erlaubnis) |
| Nasdaq Composite | Yahoo Finance | Nasdaq Inc. | **Lizenz nötig** |
| Gold (Future GC=F) | Yahoo Finance | CME (Future) bzw. IBA/LBMA (Gold Price) | **Lizenz nötig** (IBA verlangt Lizenz auch für historische Daten) |
| Bitcoin (deaktiviert) | Yahoo Finance | je nach Börse/Anbieter | Lizenz des Anbieters |

Yahoo Finance selbst erlaubt keine kommerzielle Weiterverwendung; die inoffizielle Chart-API ist zudem nicht vertraglich abgesichert.

## Lizenzfreie Ersatzquellen (gemeinfrei bzw. frei mit Quellenangabe)

| Reihe | Ersatzquelle | Hinweis |
|---|---|---|
| Fed Funds (EFFR) | Federal Reserve H.15 / New York Fed | US-Behördendaten |
| US-Renditen 2J/10J | U.S. Treasury „Daily Treasury Par Yield Curve Rates“ (CSV) | gemeinfrei |
| US-Verbraucherpreise | BLS-API (CPI-U, CUUR0000SA0) | gemeinfrei |
| Brent-Spot | EIA Open Data (RBRTE), kostenloser API-Schlüssel | gemeinfrei |
| EZB, HVPI, EUR/USD, Bund 10J | EZB Data Portal, Bundesbank | wie bisher, Quellenangabe |

## Lizenzpflichtige Reihen – Optionen

1. **Lizenz direkt beim Indexanbieter** (Display-/Derived-Data-Lizenz für Druckprodukte): ISS STOXX (DAX, STOXX 600), S&P DJI, Nasdaq; Gold über ICE Benchmark Administration. Preis hängt vom Anwendungsfall ab – Angebot für „historische Tagesschlusskurse in einem gedruckten Poster, Auflage X“ anfragen.
2. **Datenanbieter mit Weitergaberechten**, z. B. EODHD (kommerzielle Lizenz, schriftliche Freigabe für Weitergabe/Darstellung), Twelve Data (Business-Plan mit Redistribution-Add-on), EODData (kommerzielle Lizenz für Veröffentlichung, auch als Chart). Wichtig: schriftlich bestätigen lassen, dass die Rechte der Indexanbieter für Druckprodukte enthalten sind.
3. **Marke:** Unabhängig von den Zahlen ist zu klären, wie „DAX“, „S&P 500“ usw. auf dem Poster genannt werden dürfen (beschreibende Nennung vs. Verwendung im Produkttitel/Marketing).

## Zahlen aus Zeitungen/Wikipedia nachbauen?

Technisch liefern Wikipedia und Presse nur Jahresschlusskurse, Rekorde und einzelne Tageswerte – für die dichte Tageskurve mit 200-Tage-Linie reicht das nicht. Rechtlich löst es das Problem nicht: Einzelne Kurswerte sind zwar Fakten, aber das systematische Zusammentragen eines wesentlichen Teils einer Datenbank kann das Datenbankherstellerrecht (§ 87b UrhG, EU-Richtlinie 96/9) berühren; Wikipedia-Tabellen stehen unter CC BY-SA, und die Markenfrage bleibt.
