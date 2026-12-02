# Kreislauf Auftragsautomatisierung

Ein eigenständiges lokales Projekt mit **Python FastAPI, JavaScript und SQLite**. Es prüft abgeschlossene Containeraufträge, bereitet Rechnungsvorschläge vor und überträgt manuell freigegebene Entwürfe an einen lokalen Business-Central-Testempfänger.

Das Projekt hat eine eigene Oberfläche, eine eigene Datenbank und eine eigene Startdatei. Es übernimmt keine Daten aus der bisherigen Containerverwaltung. Der gesamte Ordner kann unabhängig von ihr verwendet werden. Node.js und ein Frontend-Build sind nicht erforderlich.

Im übergeordneten Projekt liegt zusätzlich eine [GitHub-Pages-Vorführung](../GITHUB_HOCHLADEN.txt) beider Anwendungen. Dort läuft diese Oberfläche als Browser-Demo mit lokalen Beispieldaten. Die tägliche Hintergrundausführung bleibt Teil der hier beschriebenen Python-Version.

## Start unter Windows

Voraussetzung: **Python ab Version 3.11**. Bei der ersten Einrichtung wird Internet für die Python-Pakete benötigt.

1. Im Ordner dieses Projekts `start.cmd` doppelklicken.
2. **http://127.0.0.1:8001** im Browser öffnen.
3. Das Startfenster während der Nutzung geöffnet lassen. Mit `Strg+C` beenden.

Der Port 8001 erlaubt die parallele Nutzung der bisherigen Containerverwaltung auf Port 8000.

Alternativ in PowerShell aus diesem Projektordner:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Weitere Starts benötigen nur den letzten Befehl. Eine Aktivierung der virtuellen Umgebung ist nicht erforderlich.

Für einen anderen Port oder automatische Neustarts bei Codeänderungen:

```powershell
.\.venv\Scripts\python.exe run.py --port 8002 --reload
```

## Enthaltene Funktionen

- Abrechnungsliste mit Suche und Filtern nach Prüfstatus
- Aufträge anlegen und bearbeiten
- Tarife je Containergröße und Abfallart anlegen und bearbeiten
- Drei Beispielpauschalen pro Auftrag: Containerstellung, Abholung und Entsorgung
- Automatische Prüfung von Kundenname, Kundennummer, Leistungszeitraum, Tarif, Preisen und Leistungsnummern
- Ein Rechnungsvorschlag pro Auftrag mit drei Positionen, Nettosumme und sichtbarem Prüfergebnis
- Manuelle Freigabe vor jeder Übertragung
- Übergabepaket als JSON ansehen und herunterladen
- Lokaler Testempfänger mit gespeicherten Entwürfen und Empfangsbelegen
- Einmaligen Verbindungsfehler simulieren und eine Übertragung wiederholen
- Schutz gegen doppelte Vorschläge und doppelte Demo-Belege
- Konfigurierbarer täglicher Prüflauf in deutscher Ortszeit
- Protokoll für Prüfungen, Änderungen, Freigaben und Übertragungen
- Persistente SQLite-Datenbank und responsive Oberfläche

## Erste Vorführung

Beim ersten Start entstehen zehn fiktive Aufträge und neun Demo-Tarife. Acht Aufträge sind abgeschlossen. Nach **Jetzt prüfen** sind davon **fünf Vorschläge zur Freigabe bereit** und **drei haben Klärungsbedarf**. Zwei noch offene Aufträge werden übersprungen.

1. In **Abrechnung** auf **Jetzt prüfen** klicken. Die Kennzahlen ändern sich auf fünf gültige Vorschläge und drei Klärungsfälle.
2. Noch einmal **Jetzt prüfen** ausführen. Es entstehen keine Duplikate.
3. Den Filter **Klärungsbedarf** wählen und **Tischlerei Morgenrot** öffnen.
4. **Auftrag bearbeiten** wählen, die Kundennummer `10005` ergänzen und speichern.
5. Im Detailfenster **Erneut prüfen** wählen. Der Auftrag ist nun zur Freigabe bereit.
6. Die drei vorbereiteten Positionen und die Übergabedaten ansehen. Mit **JSON herunterladen** lässt sich das Paket speichern.
7. **Vorschlag freigeben** und anschließend **In Demo übertragen** wählen.
8. **Demo-Beleg ansehen** öffnen. Der Entwurf ist zusätzlich im Bereich **Demo-Empfänger** sichtbar.

Die weiteren Klärungsfälle lassen sich ebenfalls beheben:

| Auftrag | Fehlende Angabe | Korrektur |
| --- | --- | --- |
| Tischlerei Morgenrot | Kundennummer | Im Auftrag beispielsweise `10005` eintragen |
| Metallbau Ruhrbogen | Entsorgungspreis für 30 m³ Metallschrott | Unter Tarife & Leistungen einen Beispielpreis ergänzen; auch `0,00 €` ist gültig |
| Privatkunde Sommer | Abholdatum | Im Auftrag ein Abholdatum ab dem Lieferdatum ergänzen |

Die anfänglichen Leistungszeiträume liegen vor dem **3. Dezember 2026** und sind für das Bewerbungsgespräch passend angelegt. Bei einer späteren Neueinrichtung dient der dann aktuelle Tag als Bezugspunkt. Gespeicherte Beispieldaten werden bei Neustarts weder neu angelegt noch automatisch verschoben. Die Status sind bewusst fiktiv, damit die Abrechnung schon vor dem Gespräch ausprobiert werden kann.

## Fehlerfall vorführen

1. Unter **Demo-Empfänger** die Option **Nächsten Fehler simulieren** aktivieren.
2. Einen weiteren gültigen Vorschlag freigeben und übertragen.
3. Die Übertragung schlägt einmal fehl. Der Vorschlag bleibt freigegeben, und das Protokoll erhält einen Fehler.
4. Die Übertragung erneut starten. Es entsteht genau ein Demo-Beleg.

Die Fehlersimulation gilt für die nächste neue Übertragung. Ein bereits vorhandener Beleg wird bei einer identischen Wiederholung zurückgegeben.

## Täglicher Zeitplan

Auf der Abrechnungsseite **Zeitplan bearbeiten** öffnen, eine Uhrzeit auswählen und **Tägliche Prüfung aktivieren** einschalten. Der Zeitplan ist bei der ersten Einrichtung pausiert.

Der Hintergrunddienst prüft die Fälligkeit etwa alle 20 Sekunden. Ein geplanter Lauf verarbeitet dieselben Regeln wie **Jetzt prüfen**. Er erzeugt Vorschläge und Klärungsfälle; Freigaben und Übertragungen bleiben manuelle Schritte.

Der Python-Server muss laufen. Nach einem Neustart wird ein noch nicht ausgeführter Lauf des aktuellen Tages nachgeholt, wenn dessen Uhrzeit bereits verstrichen ist. Frühere Tage werden nicht einzeln nachgeholt. Jeder Kalendertag wird höchstens einmal durch den Zeitplan verarbeitet. Ein manueller Lauf ist zusätzlich möglich. Die Oberfläche aktualisiert sich bei sichtbarer Seite etwa alle 15 Sekunden, solange kein Formular geöffnet ist.

Uhrzeiten und Kalendertage richten sich nach **Europe/Berlin**. Die Speicherung der technischen Zeitstempel erfolgt in UTC.

## Regeln für Freigaben und Änderungen

Der Abrechnungsablauf ist vom Auftragsstatus getrennt:

```text
Ungeprüft → Zur Freigabe → Freigegeben → In Demo übertragen
                ↑
       Klärungsbedarf beheben
```

Ein Klärungsfall erhält noch kein gültiges Übergabepaket. Nach der Korrektur muss die Prüfung erneut ausgeführt werden.

Wird ein Auftrag oder sein Tarif nachträglich geändert, werden noch nicht übertragene Vorschläge als erneut zu prüfen markiert. Eine vorhandene Freigabe entfällt. Preise und Leistungsdaten werden so nicht ungeprüft aus einem alten Vorschlag übertragen. Eine wiederholte Prüfung unveränderter Daten erhält einen bereits freigegebenen Vorschlag.

Nach einer erfolgreichen Demo-Übertragung sind die zugehörigen Auftragsdaten gesperrt. Die gespeicherten Übergabedaten und Beträge bleiben als Nachweis erhalten. Spätere Tarifänderungen verändern diese Belege nicht.

Die Anwendung speichert Geldbeträge intern in ganzen Cent. Ein leeres Preisfeld bedeutet „fehlender Preis“; ein Preis von null ist gültig. Alle Preise sind fiktive Nettopauschalen pro Auftrag. Gewicht, Standtage, Steuerberechnung, Rechnungsversand und buchhalterische Buchung sind nicht Bestandteil dieser Demo.

## Vorbereitung für Business Central

**Aktuell wird keine Verbindung zu Microsoft hergestellt.** Die Anwendung enthält ausschließlich einen lokalen Testempfänger. Es werden keine echten Rechnungen gebucht oder versendet.

Der Baustein `DemoBusinessCentralGateway` ist von Prüfung und Freigabe getrennt. Die Schnittstellenbeschreibung `BusinessCentralGateway` zeigt, welche Aufgabe ein späterer echter Empfänger übernehmen müsste: aus einem freigegebenen Übergabepaket einen Rechnungsentwurf erstellen und dessen Kennung zurückgeben.

Das Übergabepaket besteht aus:

- `header`: Kundennummer, externe Auftragsreferenz, Rechnungsdatum und Währung
- `lines`: Leistungsnummer, Beschreibung, Menge und Nettopreis je Position

Diese Verpackung ist das interne Austauschformat dieses Projekts. Für eine echte Business-Central-Anbindung wird daraus die passende Folge von API-Aufrufen aufgebaut. Das komplette Paket wird nicht unverändert als Standard-API-Anfrage gesendet.

Die Business-Central-API unterstützt das [Anlegen einer Verkaufsrechnung](https://learn.microsoft.com/en-us/dynamics365/business-central/dev-itpro/api-reference/v2.0/api/dynamics_salesinvoice_create) und das [Anlegen von Rechnungspositionen](https://learn.microsoft.com/en-us/dynamics365/business-central/dev-itpro/api-reference/v2.0/api/dynamics_salesinvoiceline_create). Anlegen und Buchen sind getrennte Aktionen.

Für die echte Integration wären mit dem IT-Team unter anderem folgende Arbeiten nötig:

1. Zugang zu einer Business-Central-Testumgebung, Mandant und erforderliche Berechtigungen einrichten.
2. Anmeldung der Anwendung konfigurieren, etwa über [Microsoft Entra und Service-to-Service-Authentifizierung](https://learn.microsoft.com/en-us/dynamics365/business-central/dev-itpro/administration/automation-apis-using-s2s-authentication).
3. Kundennummern und die Demo-Leistungsnummern den tatsächlichen Kunden und eingerichteten Leistungen zuordnen. Die Demo verwendet beispielhaft den Positionstyp `Item`; der passende Typ ist anhand der Einrichtung festzulegen.
4. Den echten Übertragungsbaustein ergänzen und Kopf und Positionen konsistent anlegen.
5. Wiederholungen, Zeitüberschreitungen und Teilerfolge über beide Systeme hinweg behandeln. Die lokale Datenbanktransaktion allein genügt dann nicht mehr: Nach einem unklaren Ergebnis muss zunächst geprüft werden, ob der Entwurf bereits in Business Central existiert.

Die Prüfung auf eine ausgefüllte Kundennummer bestätigt in dieser Version nur deren Vorhandensein. Eine Suche nach einem tatsächlich existierenden Business-Central-Kunden gehört zur späteren Anbindung. Die konkreten Abrechnungsregeln und Preise müssen mit der Fachabteilung abgestimmt werden.

## Projektaufbau

```text
automation_app/
  main.py           API, Oberfläche und Hintergrunddienst
  database.py       SQLite, Einstellungen und Demodaten
  models.py         Prüfung eingehender Daten
  engine.py         Fachliche Prüfung, Vorschläge, Freigabe und Verarbeitung
  integrations.py   Übertragungsbaustein und lokaler Demo-Empfänger
frontend/
  index.html        Oberfläche und Formulare
  styles.css        Darstellung und mobile Ansichten
  app.js            Bedienung und Kommunikation mit Python
tests/
  test_automation.py
scripts/
  browser_smoke.py
run.py
start.cmd
```

## API

Die interaktive Dokumentation ist bei laufendem Server unter **http://127.0.0.1:8001/docs** erreichbar.

| Methode | Pfad | Aufgabe |
| --- | --- | --- |
| GET | `/api/options` | Grundangaben und Statusbezeichnungen |
| GET | `/api/overview` | Kennzahlen und Zeitplanstatus |
| GET / POST | `/api/orders` | Aufträge suchen oder anlegen |
| GET / PUT | `/api/orders/{id}` | Auftrag öffnen oder bearbeiten |
| GET / POST | `/api/tariffs` | Tarife laden oder ergänzen |
| PUT | `/api/tariffs/{id}` | Preise und Leistungsnummern bearbeiten |
| POST | `/api/automation/run` | Alle oder einen Auftrag prüfen |
| GET | `/api/runs` | Letzte 100 Prüfläufe |
| GET | `/api/drafts/{id}` | Vorschlag mit Prüfungen und Verlauf |
| POST | `/api/drafts/{id}/approve` | Vorschlag manuell freigeben |
| POST | `/api/drafts/{id}/transfer` | Freigegebenen Vorschlag in die Demo übertragen |
| GET | `/api/drafts/{id}/package` | Übergabepaket herunterladen |
| GET / PUT | `/api/schedule` | Zeitplan lesen oder ändern |
| GET | `/api/events` | Letzte 200 Protokolleinträge |
| PUT | `/api/demo-settings` | Einmaligen Übertragungsfehler einstellen |
| GET / POST | `/api/demo-business-central/invoices` | Demo-Belege laden oder Testpaket empfangen |

Ein Prüflauf erhält `{}` oder beispielsweise `{"order_id": 1}`. Bearbeitungen, Freigaben und Übertragungen benötigen die geladene `version`. Bei einer veralteten Version antwortet die API mit HTTP 409. Eine bereits erfolgreich ausgeführte Übertragung kann ohne neuen Beleg wiederholt werden.

Die separate Demo-Empfänger-API erhält `{"idempotency_key": "...", "package": {...}}`. Derselbe Schlüssel mit denselben Daten liefert denselben Beleg; derselbe Schlüssel mit anderen Daten wird abgewiesen. Auch dieselbe Auftragsreferenz unter einem anderen Schlüssel erzeugt keinen zweiten Beleg.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/browser_smoke.py
```

Die Browserprüfung verwendet einen bereits installierten Microsoft Edge. Ein zusätzlicher Browserdownload ist nicht erforderlich. Sie startet einen eigenen Server mit temporärer Datenbank und beendet ihn danach. Bildschirmaufnahmen liegen unter `artifacts/`.

Die Tests prüfen unter anderem Geldbeträge, fehlende Daten, wiederholte und parallele Läufe, Freigaberegeln, veraltete Änderungen, tägliche Ausführung, echte Hintergrundverarbeitung, Fehler und Wiederholungen sowie den vollständigen Browserablauf. Die eigenen Demoaufträge werden dabei nicht verändert.

## Datenspeicherung

Die Daten liegen in **`data/automation.db`**. Der Ordner ist von Git ausgeschlossen. Für eine Sicherung den Server beenden und den vollständigen Ordner `data` kopieren.

Eine separate leere Datenbank lässt sich so starten:

```powershell
$env:AUTOMATION_DATABASE_PATH = Join-Path (Get-Location) 'data\eigene-automation.db'
.\.venv\Scripts\python.exe run.py --empty
```

Die Anwendung bindet an `127.0.0.1` und ist für die lokale Vorführung ohne Benutzeranmeldung gedacht. Für den betrieblichen Mehrbenutzereinsatz müssen unter anderem Benutzerrechte, Betrieb, Datensicherung und die echte Systemanbindung ergänzt werden.
