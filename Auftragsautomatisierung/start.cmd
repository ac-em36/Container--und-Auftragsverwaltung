@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 goto failed
echo.
echo Kreislauf Auftragsautomatisierung
echo Browser: http://127.0.0.1:8001
echo Lokale Simulation ohne Verbindung zu Microsoft Business Central.
echo Beenden mit Strg+C. Dieses Fenster geoeffnet lassen.
echo.
".venv\Scripts\python.exe" run.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Start fehlgeschlagen. Bitte die Meldung oben pruefen.
echo Voraussetzung: Python ab 3.11 und Internet bei der ersten Einrichtung.
pause
exit /b 1
