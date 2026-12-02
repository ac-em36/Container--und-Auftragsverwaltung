import functools
import http.server
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build_pages import build


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def main():
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kreislauf-pages-") as temp:
        mount = Path(temp)
        build(mount / "portfolio")
        handler = functools.partial(QuietHandler, directory=str(mount))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                context = browser.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True)
                page = context.new_page()
                errors, failed, api_requests = [], [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("response", lambda response: failed.append(response.url) if response.status >= 400 else None)
                page.on("request", lambda request: api_requests.append(request.url) if "/api/" in request.url else None)
                page.goto(f"http://127.0.0.1:{server.server_port}/portfolio/")
                expect(page.get_by_role("heading", level=1)).to_contain_text("Container planen.")
                page.screenshot(path=str(artifacts / "pages-startseite.png"), full_page=True)
                page.locator('a[href="./containerverwaltung/"]').click()
                expect(page.locator("#nav-count")).to_have_text("16")
                page.get_by_label("Aufträge durchsuchen").fill("Bauwerk")
                expect(page.locator("#result-count")).to_have_text("1")
                page.locator(".order-link").click()
                page.get_by_role("button", name="Bearbeiten", exact=True).click()
                order_form = page.locator("#order-form")
                order_form.get_by_label("Notizen").fill("Vorführung auf GitHub Pages.")
                order_form.get_by_role("button", name="Änderungen speichern").click()
                expect(page.locator("#detail-dialog")).to_be_visible()
                expect(page.locator(".detail-notes")).to_contain_text("Vorführung auf GitHub Pages.")
                for button, status in [("Als gestellt markieren", "Gestellt"), ("Als abgeholt markieren", "Abgeholt"), ("Auftrag abschließen", "Abgeschlossen")]:
                    page.get_by_role("button", name=button, exact=True).click()
                    expect(page.locator("#detail-dialog .status-badge")).to_have_text(status)
                page.get_by_role("button", name="Schließen", exact=True).click()
                with page.expect_download() as downloaded:
                    page.get_by_role("button", name="CSV exportieren").click()
                assert "Bauwerk West" in Path(downloaded.value.path()).read_text(encoding="utf-8-sig")
                page.reload()
                page.get_by_label("Aufträge durchsuchen").fill("Bauwerk")
                expect(page.locator("#result-count")).to_have_text("1")
                expect(page.locator("#order-rows .status-badge")).to_have_text("Abgeschlossen")
                page.get_by_role("button", name="Demo zurücksetzen").click()
                expect(page.locator("#nav-count")).to_have_text("16")
                page.get_by_label("Aufträge durchsuchen").fill("Bauwerk")
                expect(page.locator("#result-count")).to_have_text("1")
                expect(page.locator("#order-rows .status-badge")).to_have_text("Geplant")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

                page.get_by_role("link", name="Projekte", exact=True).click()
                page.locator('a[href="./automatisierung/"]').click()
                expect(page.locator("#unprocessed-count")).to_have_text("8")
                page.get_by_role("button", name="Jetzt prüfen", exact=True).click()
                expect(page.locator("#count-ready")).to_have_text("5")
                expect(page.locator("#count-blocked")).to_have_text("3")
                page.get_by_role("button", name="Jetzt prüfen", exact=True).click()
                expect(page.locator("#run-result")).to_contain_text("0 neue Vorschläge")
                page.get_by_label("Abrechnungsliste durchsuchen").fill("Morgenrot")
                expect(page.locator("#worklist-rows .order-button")).to_have_count(1)
                page.locator("#worklist-rows .order-button").click()
                page.get_by_role("button", name="Auftrag bearbeiten", exact=True).click()
                form = page.locator("#order-form")
                form.get_by_label("Kundennummer", exact=True).fill("10005")
                form.get_by_role("button", name="Auftrag speichern", exact=True).click()
                expect(page.locator("#order-dialog")).not_to_be_visible()
                page.get_by_role("button", name="Erneut prüfen", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("Zur Freigabe")
                page.get_by_role("button", name="Vorschlag freigeben", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("Freigegeben")
                with page.expect_download() as downloaded:
                    page.get_by_role("link", name="JSON herunterladen").click()
                assert '"customerNumber": "10005"' in Path(downloaded.value.path()).read_text(encoding="utf-8")
                page.get_by_role("button", name="In Demo übertragen", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("In Demo übertragen")
                page.get_by_role("button", name="Demo-Beleg ansehen", exact=True).click()
                expect(page.locator("#receipt-dialog")).to_contain_text("DEMO-RE-00001")
                page.get_by_role("button", name="Schließen", exact=True).click()
                page.get_by_role("link", name="Demo-Empfänger", exact=True).click()
                page.get_by_label("Nächsten Fehler simulieren").check()
                page.get_by_role("link", name="Abrechnung", exact=False).click()
                page.get_by_label("Abrechnungsliste durchsuchen").fill("Bauwerk")
                expect(page.locator("#worklist-rows .order-button")).to_have_count(1)
                page.locator("#worklist-rows .order-button").click()
                page.get_by_role("button", name="Vorschlag freigeben", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("Freigegeben")
                page.get_by_role("button", name="In Demo übertragen", exact=True).click()
                expect(page.locator("#detail-error")).to_contain_text("Simulierter Verbindungsfehler")
                page.get_by_role("button", name="In Demo übertragen", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("In Demo übertragen")
                page.keyboard.press("Escape")
                page.get_by_role("button", name="Zeitplan bearbeiten", exact=True).click()
                schedule = page.locator("#schedule-form")
                schedule.get_by_label("Tägliche Prüfung aktivieren").check()
                schedule.get_by_label("Uhrzeit in Deutschland", exact=True).fill("17:00")
                schedule.get_by_role("button", name="Zeitplan speichern", exact=True).click()
                expect(page.locator("#schedule-status")).to_have_text("Für Demo eingestellt")
                expect(page.locator("#next-run")).to_contain_text("Python-Version")
                page.reload()
                expect(page.locator("#count-transferred")).to_have_text("2")
                expect(page.locator("#schedule-status")).to_have_text("Für Demo eingestellt")
                page.screenshot(path=str(artifacts / "pages-automatisierung-handy.png"), full_page=True)
                for width in (320, 390, 768, 1600):
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"Overflow: {width}"
                page.get_by_role("button", name="Demo zurücksetzen").click()
                expect(page.locator("#unprocessed-count")).to_have_text("8")
                expect(page.locator("#count-transferred")).to_have_text("0")
                assert not errors, errors
                assert not failed, failed
                assert not api_requests, api_requests
                browser.close()
                print("GitHub-Pages-Pruefung bestanden: beide Demos auf Repository-Unterpfad, Handy, Filter, Status, Export, Pruefung, Korrektur, Freigabe, Uebertragung, Fehlerfall, Zeitplan, Speicherung und Reset. Keine Backend-Anfragen.")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
