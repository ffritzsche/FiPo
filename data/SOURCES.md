# Datenquellen

| Reihe | Quelle | Anmerkung |
|---|---|---|
| Fed Funds (täglich), Brent-Spotpreis, US-Renditen 2J/10J | FRED (St. Louis Fed), CSV-Export | öffentlich, ohne Schlüssel |
| EZB-Hauptrefinanzierungssatz | EZB, Tabelle „Key ECB interest rates“ | Tagesreihe aus Änderungsterminen |
| Rendite Bundesanleihen 10J | Deutsche Bundesbank (BBSIS, täglich) | Fallback: EZB-Zinsstrukturkurve AAA, dann FRED monatlich |
| Inflation USA | FRED CPIAUCSL (Index), Vorjahresrate berechnet | monatlich |
| Inflation Euroraum | EZB Data Portal ICP/M.U2.N.000000.4.ANR (HVPI, Vorjahresrate) | monatlich |
| EUR/USD | Frankfurter-API (EZB-Referenzkurse) | |
| DAX, S&P 500, Nasdaq, STOXX Europe 600, Gold (Future GC=F), Bitcoin, S&P-500-Umsatz | Yahoo Finance (inoffizielle Chart-API) | **Lizenzhinweis:** Yahoo erlaubt die kommerzielle Weiterverwendung der Daten nicht ohne Weiteres. Für ein verkaufbares Produkt vor Verkauf lizenzierte Quellen prüfen (keine Rechtsberatung). |

Dividendenrendite: dafür wurde keine frei nutzbare Tagesreihen-API gefunden, daher nicht enthalten.
