# Kreislauf · Container- und Auftragsverwaltung

Ein lokal lauffähiges Portfolio-Projekt für die Bewerbung als Junior-Softwareentwickler bei einem Entsorgungsunternehmen. Mitarbeitende können Containeraufträge planen, bearbeiten und bis zum Abschluss verfolgen.

Das Projekt verwendet **JavaScript, HTML/CSS, Python FastAPI und SQLite**. Das Frontend kommt ohne React, Node.js, CDN oder Build-Schritt aus. Ein einzelner Python-Server liefert Oberfläche und API aus.

## Beide Projekte auf GitHub Pages vorführen

Dieses Repository enthält zusätzlich die eigenständige [Auftragsautomatisierung](Auftragsautomatisierung/README.md). Der Ordner `docs` enthält eine gemeinsame Startseite und bedienbare Browser-Demos beider Projekte für GitHub Pages und die Vorführung auf dem Handy.

Die Browser-Demos laufen ohne Python-Server. Änderungen werden im jeweiligen Browser gespeichert. Prüfläufe und Übertragungen sind simuliert; der tägliche Hintergrunddienst gehört zur Python-Version. Die Demo zeigt diesen Unterschied ausdrücklich an.

Für die Veröffentlichung die [Schritt-für-Schritt-Anleitung](GITHUB_HOCHLADEN.txt) verwenden: ein leeres öffentliches Repository anlegen, `github_hochladen.cmd` starten und anschließend GitHub Pages auf **main / docs** einstellen. Es wird keine zusätzliche Hosting-Plattform benötigt.

Die statischen Dateien lassen sich auch direkt neu bauen und lokal ansehen:

```powershell
python scripts/build_pages.py
python -m http.server 8080 --directory docs --bind 127.0.0.1
```

Anschließend `http://127.0.0.1:8080` öffnen. Der Build verwendet ausschließlich fiktive Beispielvorlagen aus dem Quellcode, keine Inhalte der lokalen Datenbanken. Zum Prüfen beider Browser-Demos ohne Backend dient `python scripts/pages_smoke.py` mit installierten Entwicklungsabhängigkeiten und Microsoft Edge.

## Unter Windows starten

Voraussetzung: **Python 3.11 oder neuer**. Beim ersten Einrichten wird Internet für die Python-Pakete benötigt.

**Einfachste Variante:** Im Projektordner `start.cmd` doppelklicken. Danach im Browser **http://127.0.0.1:8000** öffnen. Das Konsolenfenster bleibt während der Nutzung geöffnet. Zum Beenden `Strg+C` drücken.

Alternativ in PowerShell im Projektordner:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py --demo
```

Eine Aktivierung der virtuellen Umgebung und eine Änderung der PowerShell-Ausführungsrichtlinie sind nicht nötig.

Für spätere Starts genügt:

```powershell
.\.venv\Scripts\python.exe run.py --demo
```

Falls Port 8000 belegt ist:

```powershell
.\.venv\Scripts\python.exe run.py --demo --port 8001
```

Dann **http://127.0.0.1:8001** öffnen. Mit `--reload` startet der Server nach Python-Codeänderungen automatisch neu. Nach Änderungen am Frontend die Browserseite neu laden.

## Funktionen

- Auftragsübersicht mit Kennzahlen, nächsten Terminen und Seitenaufteilung
- Aufträge mit Kunde, Ansprechperson, Telefon, Einsatzort und Notizen anlegen und bearbeiten
- Containergrößen: 3, 5, 7, 10, 20, 30 und 40 m³
- Sechs beispielhafte Abfallarten, darunter Bauschutt und Grünschnitt
- Liefer- und Abholdatum mit Prüfung der zeitlichen Reihenfolge
- Statusablauf und protokollierte Änderungen
- Suche nach Kunde, Ort, Adresse, Auftragsnummer und Abfallart, auch mit Umlauten
- Kombinierbare Filter für Status, Größe, heutige Lieferungen, heutige Abholungen und überfällige Termine
- CSV-Export aller zum Filter passenden Aufträge, einschließlich weiterer Ergebnisseiten
- Responsive Oberfläche mit Tastaturbedienung; auf kleinen Bildschirmen lässt sich die Tabelle seitlich scrollen
- Dauerhafte Speicherung in einer lokalen SQLite-Datei

## Status und fachliche Regeln

```text
Geplant → Gestellt → Abgeholt → Abgeschlossen
   └──→ Storniert
```

Neue Aufträge starten als **Geplant**. Über die Auftragsdetails wird jeweils der nächste Schritt ausgelöst. Eine Stornierung ist vor der Auslieferung möglich und muss im Dialog bestätigt werden. Abgeschlossene und stornierte Aufträge bleiben einsehbar; ihre Daten sind anschließend gesperrt.

Lieferung und Abholung dürfen am selben Tag stattfinden. Eine Abholung vor der Lieferung wird sowohl im Browser als auch vom Backend abgewiesen. Vergangene Termine sind zulässig, damit sich bestehende Aufträge erfassen lassen. Die Termine sind geplante Daten; tatsächliche Statusänderungen erhalten Zeitstempel im Verlauf.

„Heute zu erledigen“ zählt geplante Lieferungen und Abholungen bereits gestellter Container am aktuellen Tag. „Überfällig“ bedeutet: Eine geplante Lieferung oder offene Abholung liegt vor dem heutigen Datum. Abgeholte, abgeschlossene und stornierte Aufträge sind davon ausgenommen. „Aktive Aufträge“ umfasst Geplant, Gestellt und Abgeholt. Die Kennzahlen beziehen sich auf alle gespeicherten Aufträge; die Tabelle berücksichtigt die gewählten Filter.

Geschäftstage beziehen sich auf **Europe/Berlin**. Zeitstempel werden in UTC gespeichert und in der Oberfläche in Berliner Zeit angezeigt.

## Beispieldaten und eigene Daten

`--demo` legt beim ersten Start einer leeren Datenbank **16 fiktive Aufträge** an. Für das Vorstellungsgespräch sind die Beispiele auf den **3. Dezember 2026** ausgerichtet: An diesem Tag gibt es drei fällige Lieferungen beziehungsweise Abholungen und weitere offene Termine danach. Einige ältere Beispiele zeigen abgeschlossene Aufträge und überfällige Termine. Bei einer Neueinrichtung nach dem 3. Dezember dient stattdessen der Tag der Einrichtung als Bezugspunkt. Spätere Neustarts behalten alle Daten und legen keine Duplikate an. Eine bereits mit eigenen Aufträgen gefüllte Datenbank wird nicht um Demodaten ergänzt.

Die Daten liegen in **`data/orders.db`**. Dieser Ordner ist von Git ausgeschlossen. Für eine Sicherung den Server beenden und den vollständigen Ordner `data` kopieren.

Für einen separaten, leeren Datenbestand kann ein anderer Dateipfad verwendet werden:

```powershell
$env:DATABASE_PATH = Join-Path (Get-Location) 'data\eigene-auftraege.db'
.\.venv\Scripts\python.exe run.py
```

Die Standorte, Unternehmen, Kontakte und Containergrößen sind Beispieldaten. Es besteht keine Verbindung zu echten Unternehmenssystemen oder einer tatsächlichen Containerverfügbarkeit.

## Aufbau

```text
frontend/
  index.html           Deutsche Oberfläche und Formulare
  styles.css           Layout und responsive Darstellung
  app.js               Bedienung, API-Aufrufe, CSV-Export
backend/
  models.py            Eingabeprüfung und Statusregeln
  database.py          SQLite-Schema, Verbindungen, Demodaten
  main.py              REST-API und Auslieferung des Frontends
tests/
  test_orders.py       Automatisierte API- und Datenbanktests
scripts/
  browser_smoke.py     Browserprüfung mit isolierter Datenbank
run.py                 Lokaler Serverstart
start.cmd              Windows-Startdatei
```

Der Browser lädt und ändert Aufträge über `fetch` und JSON. FastAPI prüft jede Eingabe mit Pydantic und liest bzw. schreibt anschließend SQLite. Oberfläche und API verwenden denselben Ursprung; eine zusätzliche CORS-Konfiguration ist nicht notwendig.

SQL-Werte werden als Parameter übergeben. Änderungen an Auftrag und Verlauf werden in derselben Transaktion gespeichert. Ein Versionszähler verhindert, dass eine veraltete Bearbeitung Änderungen von einem anderen Browser überschreibt: Die API antwortet in diesem Fall mit HTTP 409, und der Benutzer muss den Auftrag neu öffnen.

Kundeneingaben werden für die HTML-Ausgabe maskiert. CSV-Felder werden gequotet, und potenzielle Tabellenformeln erhalten ein vorangestelltes Apostroph. Die API filtert und paginiert bereits auf der Datenbankseite.

## API ausprobieren

Bei laufendem Server ist die interaktive API-Dokumentation unter **http://127.0.0.1:8000/docs** verfügbar. Das OpenAPI-Schema liegt unter `/openapi.json`.

| Methode | Pfad | Aufgabe |
| --- | --- | --- |
| GET | `/api/options` | Containergrößen, Abfallarten, Statusregeln und heutiges Datum |
| GET | `/api/summary` | Kennzahlen und nächste offene Termine |
| GET | `/api/orders` | Aufträge suchen, filtern und seitenweise laden |
| POST | `/api/orders` | Auftrag anlegen |
| GET | `/api/orders/{id}` | Auftrag einschließlich Verlauf öffnen |
| PUT | `/api/orders/{id}` | Auftragsdaten bearbeiten; aktuelle `version` erforderlich |
| PATCH | `/api/orders/{id}/status` | Nächsten Status setzen; aktuelle `version` erforderlich |

Beispiel für die Listenabfrage:

```text
/api/orders?q=Witten&size=7&status=planned&page=1&page_size=8
```

## Tests

Die API-Tests verwenden temporäre Datenbanken und verändern deine eigenen Aufträge nicht.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Die zusätzliche Browserprüfung verwendet einen bereits installierten **Microsoft Edge** im Headless-Modus. Sie startet und beendet ihren eigenen lokalen Server mit separater Testdatenbank:

```powershell
.\.venv\Scripts\python.exe scripts/browser_smoke.py
```

Geprüft werden Filter, Seitenwechsel, Anlegen, Datumsvalidierung, Bearbeiten, Statusablauf, Stornieren, Persistenz, CSV-Export, HTML-Maskierung und Mobilansicht. Screenshots werden unter `artifacts/` abgelegt. Der Ordner ist von Git ausgeschlossen. Der Browserablauf benötigt kein separates Playwright-Browserdownload.

Die direkten Paketversionen sind in `requirements.txt` und `requirements-dev.txt` festgelegt. `requirements-lock.txt` dokumentiert zusätzlich den vollständig geprüften Paketstand der Entwicklungsumgebung unter Windows und Python 3.12.

## Für das Bewerbungsgespräch

Eine kurze Demo lässt sich so aufbauen:

1. Einen Auftrag mit Kunde, Containergröße und Terminen anlegen.
2. Nach dem Kunden suchen und den Auftrag öffnen.
3. Eine Notiz bearbeiten und den Verlauf zeigen.
4. Den Auftrag schrittweise auf Gestellt, Abgeholt und Abgeschlossen setzen.
5. Den CSV-Export und die API-Dokumentation zeigen.

Passende Gesprächsthemen zur Stellenanzeige sind die Zusammenarbeit zwischen JavaScript und Python, REST-Schnittstellen, Datenvalidierung, SQL, Fehlersuche, Tests und die Abstimmung fachlicher Statusregeln mit der Disposition. Eine mögliche spätere Erweiterung wäre eine Schnittstelle zu Business Central; sie ist in dieser Version noch nicht implementiert.

Das Projekt ist eine lokale Demo ohne Anmeldung oder Rollenverwaltung. Der Server bindet deshalb an `127.0.0.1`. Für einen betrieblichen Mehrbenutzerbetrieb wären unter anderem Authentifizierung, Berechtigungen, Backups und ein geregelter Deployment-Prozess zu ergänzen. SQLite eignet sich hier für die kleine lokale Demo; eine Bestandsverwaltung einzelner physischer Container oder Tourenplanung ist nicht enthalten.

Technische Referenzen: [FastAPI – Lifespan](https://fastapi.tiangolo.com/advanced/events/), [FastAPI – StaticFiles](https://fastapi.tiangolo.com/tutorial/static-files/), [Pydantic – Validatoren](https://docs.pydantic.dev/latest/concepts/validators/).
