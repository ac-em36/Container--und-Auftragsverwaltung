import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from automation_app.main import create_app


def main():
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="automation-browser-") as temp:
        server = uvicorn.Server(uvicorn.Config(create_app(Path(temp) / "test.db", start_scheduler=False), log_level="warning"))
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                page = browser.new_page(viewport={"width": 1600, "height": 1050}, accept_downloads=True)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{port}")
                expect(page.locator("#unprocessed-count")).to_have_text("8")
                expect(page.locator("#worklist-rows tr")).to_have_count(8)
                page.get_by_role("button", name="Jetzt prüfen", exact=True).click()
                expect(page.locator("#count-ready")).to_have_text("5")
                expect(page.locator("#count-blocked")).to_have_text("3")
                page.screenshot(path=str(artifacts / "dashboard-desktop.png"), full_page=True)

                page.get_by_role("button", name="Jetzt prüfen", exact=True).click()
                expect(page.locator("#run-result")).to_contain_text("0 neue Vorschläge")
                expect(page.locator("#worklist-rows tr")).to_have_count(8)
                page.locator('[data-billing="blocked"]').click()
                expect(page.locator("#worklist-rows tr")).to_have_count(3)
                page.get_by_label("Abrechnungsliste durchsuchen").fill("Morgenrot")
                expect(page.locator("#worklist-rows tr")).to_have_count(1)
                page.locator("#worklist-rows .order-button").click()
                expect(page.locator("#detail-dialog")).to_be_visible()
                expect(page.locator("#detail-dialog")).to_contain_text("Die Kundennummer fehlt.")
                page.screenshot(path=str(artifacts / "clarification.png"), full_page=True)
                page.get_by_role("button", name="Auftrag bearbeiten", exact=True).click()
                form = page.locator("#order-form")
                form.get_by_label("Kundennummer", exact=True).fill("10005")
                form.get_by_role("button", name="Auftrag speichern", exact=True).click()
                expect(page.locator("#order-dialog")).not_to_be_visible()
                expect(page.locator("#detail-dialog")).to_be_visible()
                page.get_by_role("button", name="Erneut prüfen", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("Zur Freigabe")
                page.get_by_role("button", name="Vorschlag freigeben", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("Freigegeben")
                with page.expect_download() as download_info:
                    page.get_by_role("link", name="JSON herunterladen").click()
                downloaded = Path(download_info.value.path()).read_text(encoding="utf-8")
                assert '"customerNumber": "10005"' in downloaded
                page.get_by_role("button", name="In Demo übertragen", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("In Demo übertragen")
                page.get_by_role("button", name="Demo-Beleg ansehen", exact=True).click()
                expect(page.locator("#receipt-dialog")).to_contain_text("DEMO-RE-00001")
                expect(page.locator("#receipt-dialog")).to_contain_text("10005")
                page.get_by_role("button", name="Schließen", exact=True).click()

                page.get_by_role("link", name="Demo-Empfänger", exact=True).click()
                expect(page.locator("#receipt-rows tr")).to_have_count(1)
                page.get_by_label("Nächsten Fehler simulieren").check()
                expect(page.locator("#fail-next")).to_be_enabled()
                page.get_by_role("link", name="Abrechnung", exact=False).click()
                page.get_by_label("Abrechnungsliste durchsuchen").fill("")
                page.locator('[data-billing="ready"]').click()
                page.get_by_label("Abrechnungsliste durchsuchen").fill("Bauwerk")
                expect(page.locator("#worklist-rows tr")).to_have_count(1)
                page.locator("#worklist-rows .order-button").click()
                page.get_by_role("button", name="Vorschlag freigeben", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("Freigegeben")
                page.get_by_role("button", name="In Demo übertragen", exact=True).click()
                expect(page.locator("#detail-error")).to_contain_text("Simulierter Verbindungsfehler")
                page.get_by_role("button", name="In Demo übertragen", exact=True).click()
                expect(page.locator("#detail-dialog .detail-title-row .badge")).to_have_text("In Demo übertragen")
                page.keyboard.press("Escape")

                page.get_by_role("link", name="Tarife & Leistungen", exact=True).click()
                page.get_by_label("Tarif 30 m³ Metallschrott bearbeiten", exact=True).click()
                tariff_form = page.locator("#tariff-form")
                tariff_form.locator('[name="disposal_price"]').fill("0.00")
                tariff_form.get_by_role("button", name="Tarif speichern", exact=True).click()
                expect(page.locator("#tariff-dialog")).not_to_be_visible()
                expect(page.locator("#tariff-rows tr").filter(has_text="Metallschrott")).to_contain_text("Vollständig")

                page.get_by_role("link", name="Aufträge", exact=True).click()
                page.get_by_role("button", name="Auftrag anlegen", exact=True).click()
                form.get_by_label("Kunde / Unternehmen", exact=True).fill("Prüfung Müller <Automatik>")
                form.get_by_label("Kundennummer", exact=True).fill("19999")
                form.get_by_role("button", name="Auftrag speichern", exact=True).click()
                expect(page.locator("#order-dialog")).not_to_be_visible()
                page.get_by_label("Aufträge durchsuchen", exact=True).fill("MÜLLER")
                expect(page.locator("#orders-rows .customer-name")).to_have_text("Prüfung Müller <Automatik>")
                page.get_by_label("Aufträge durchsuchen", exact=True).fill("")
                page.get_by_label("Auftragsstatus filtern", exact=True).select_option("planned")
                expect(page.locator("#orders-rows tr")).to_have_count(1)

                page.get_by_role("link", name="Abrechnung", exact=False).click()
                page.get_by_role("button", name="Zeitplan bearbeiten", exact=True).click()
                schedule = page.locator("#schedule-form")
                schedule.get_by_label("Uhrzeit in Deutschland", exact=True).fill("18:15")
                schedule.get_by_role("button", name="Zeitplan speichern", exact=True).click()
                expect(page.locator("#schedule-time")).to_have_text("18:15")
                page.get_by_label("Abrechnungsliste durchsuchen").fill("")
                page.locator('[data-billing="all"]').click()
                page.get_by_role("button", name="Jetzt prüfen", exact=True).click()
                expect(page.locator("#count-transferred")).to_have_text("2")
                page.get_by_role("link", name="Protokoll", exact=True).click()
                expect(page.locator("#run-rows tr")).to_have_count(4)
                page.get_by_label("Protokoll nach Art filtern").select_option("error")
                expect(page.locator("#event-list")).to_contain_text("Simulierter Verbindungsfehler")
                page.get_by_role("link", name="Abrechnung", exact=False).click()
                page.reload()
                expect(page.locator("#count-transferred")).to_have_text("2")
                for width in (390, 320, 768, 1024):
                    page.set_viewport_size({"width": width, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"Overflow at {width}px"
                    if width == 390:
                        page.screenshot(path=str(artifacts / "dashboard-mobile.png"), full_page=True)
                        page.locator('#worklist-rows .order-button[data-open-order="3"]').click()
                        expect(page.locator("#detail-dialog")).to_be_visible()
                        assert page.locator("#detail-dialog").bounding_box()["width"] < width
                        page.get_by_role("button", name="Auftrag bearbeiten", exact=True).click()
                        expect(form.get_by_label("Kunde / Unternehmen", exact=True)).to_be_focused()
                        form.get_by_label("Notizen", exact=True).scroll_into_view_if_needed()
                        expect(form.get_by_label("Notizen", exact=True)).to_be_in_viewport()
                        page.keyboard.press("Escape")
                assert not errors, errors
                browser.close()
                print("Browserpruefung bestanden: Pruefen, Korrigieren, Freigeben, Uebertragen, Wiederholen, Fehlerfall, Tarife, Auftraege, Export, Zeitplan, Protokoll und Mobilansicht.")
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            sock.close()


if __name__ == "__main__":
    main()
