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
echo Kreislauf - Container- und Auftragsverwaltung
echo Im Browser oeffnen: http://127.0.0.1:8000
echo Beenden mit Strg+C. Dieses Fenster geoeffnet lassen.
echo.
".venv\Scripts\python.exe" run.py --demo
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo Der Start ist fehlgeschlagen. Bitte die Fehlermeldung oben pruefen.
echo Voraussetzung: Python ab Version 3.11 und Internet fuer die erste Installation.
pause
exit /b 1
