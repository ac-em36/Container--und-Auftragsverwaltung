import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.main import create_app
from backend.database import DEMO_REFERENCE_DATE


def main():
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kreislauf-browser-") as temp, \
            patch("backend.main.business_today", return_value=DEMO_REFERENCE_DATE):
        app = create_app(Path(temp) / "test.db", seed_demo=True)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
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
            assert server.started, "Testserver konnte nicht gestartet werden"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                context = browser.new_context(viewport={"width": 1600, "height": 1080}, accept_downloads=True)
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{port}")
                expect(page.locator("#nav-count")).to_have_text("16")
                expect(page.locator("#order-rows tr")).to_have_count(8)
                page.screenshot(path=str(artifacts / "dashboard-desktop.png"), full_page=True)

                page.get_by_role("button", name="Abholung heute", exact=True).click()
                expect(page.locator("#result-count")).to_have_text("1")
                page.get_by_role("button", name="Überfällig").click()
                expect(page.locator("#result-count")).to_have_text("2")
                page.get_by_role("button", name="Alle Aufträge", exact=True).click()
                page.get_by_label("Status filtern").select_option("completed")
                expect(page.locator("#result-count")).to_have_text("2")
                page.get_by_label("Status filtern").select_option("")
                page.get_by_label("Containergröße filtern").select_option("40")
                expect(page.locator("#result-count")).to_have_text("2")
                page.get_by_label("Containergröße filtern").select_option("")
                expect(page.locator("#result-count")).to_have_text("16")
                page.get_by_label("Nächste Seite").click()
                expect(page.locator("#page-label")).to_have_text("Seite 2")

                page.get_by_role("button", name="Neuer Auftrag", exact=True).click()
                form = page.locator("#order-form")
                form.get_by_label("Kunde / Unternehmen").fill("Prüfung Müller & Söhne <Demo>")
                form.get_by_label("Straße und Hausnummer").fill("Browserweg 12")
                form.get_by_label("Postleitzahl").fill("58452")
                form.get_by_label("Ort", exact=False).fill("Witten")
                form.get_by_label("Notizen").fill("=2+2")
                form.get_by_label("Lieferdatum").fill("2026-11-20")
                form.get_by_label("Abholdatum").fill("2026-11-19")
                assert not form.get_by_label("Abholdatum").evaluate("el => el.checkValidity()")
                form.get_by_label("Abholdatum").fill("2026-11-27")
                form.get_by_role("button", name="Auftrag anlegen", exact=True).click()
                expect(page.locator("#order-dialog")).not_to_be_visible()
                page.get_by_label("Aufträge durchsuchen").fill("MÜLLER")
                expect(page.locator("#result-count")).to_have_text("1")
                expect(page.locator(".customer")).to_have_text("Prüfung Müller & Söhne <Demo>")

                with page.expect_download() as download_info:
                    page.get_by_role("button", name="CSV exportieren").click()
                download = download_info.value
                csv = Path(download.path()).read_text(encoding="utf-8-sig")
                assert "Prüfung Müller & Söhne <Demo>" in csv
                assert "'=2+2" in csv
                assert "Bauwerk West" not in csv

                page.locator(".order-link").click()
                expect(page.locator("#detail-dialog")).to_be_visible()
                page.get_by_role("button", name="Bearbeiten", exact=True).click()
                form.get_by_label("Notizen").fill("Stellplatz hinter dem Gebäude.")
                form.get_by_role("button", name="Änderungen speichern").click()
                expect(page.locator("#detail-dialog")).to_be_visible()
                expect(page.locator(".detail-notes")).to_contain_text("Stellplatz hinter dem Gebäude.")
                for name, expected in [("Als gestellt markieren", "Gestellt"), ("Als abgeholt markieren", "Abgeholt"), ("Auftrag abschließen", "Abgeschlossen")]:
                    page.get_by_role("button", name=name, exact=True).click()
                    expect(page.locator("#detail-dialog .status-badge")).to_have_text(expected)
                expect(page.locator(".history li")).to_have_count(5)
                page.get_by_role("button", name="Schließen", exact=True).click()
                page.reload()
                page.get_by_label("Aufträge durchsuchen").fill("MÜLLER")
                expect(page.locator("#result-count")).to_have_text("1")
                expect(page.locator("#order-rows .status-badge")).to_have_text("Abgeschlossen")

                page.get_by_label("Aufträge durchsuchen").fill("Nicht vorhandener Auftrag")
                expect(page.locator("#empty-state")).to_be_visible()
                page.get_by_role("button", name="Filter zurücksetzen").click()
                expect(page.locator("#result-count")).to_have_text("17")
                page.get_by_role("link", name="Containergrößen", exact=True).click()
                expect(page.locator(".container-card")).to_have_count(7)
                page.locator(".container-card").filter(has=page.get_by_role("heading", name="30 m³ Container", exact=True)).get_by_role("button").click()
                expect(form.get_by_label("Containergröße")).to_have_value("30")
                page.keyboard.press("Escape")
                expect(page.locator("#order-dialog")).not_to_be_visible()
                page.get_by_role("link", name="Aufträge", exact=False).click()

                page.get_by_role("button", name="Neuer Auftrag", exact=True).click()
                form.get_by_label("Kunde / Unternehmen").fill("Storno Browser")
                form.get_by_label("Straße und Hausnummer").fill("Browserweg 99")
                form.get_by_label("Postleitzahl").fill("58300")
                form.get_by_label("Ort", exact=False).fill("Wetter")
                form.get_by_role("button", name="Auftrag anlegen", exact=True).click()
                expect(page.locator("#order-dialog")).not_to_be_visible()
                page.get_by_label("Aufträge durchsuchen").fill("Storno Browser")
                expect(page.locator("#result-count")).to_have_text("1")
                page.locator(".order-link").click()
                page.get_by_role("button", name="Stornieren", exact=True).click()
                page.get_by_role("button", name="Ja, stornieren", exact=True).click()
                expect(page.locator("#detail-dialog .status-badge")).to_have_text("Storniert")
                page.get_by_role("button", name="Schließen", exact=True).click()
                page.get_by_label("Aufträge durchsuchen").fill("")
                expect(page.locator("#result-count")).to_have_text("18")

                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(artifacts / "dashboard-mobile.png"), full_page=True)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.evaluate("[...document.querySelectorAll('body *')].filter(el => el.getBoundingClientRect().right > innerWidth && getComputedStyle(el).position !== 'fixed').slice(0, 20).map(el => ({tag: el.tagName, cls: el.className, right: el.getBoundingClientRect().right}))")
                page.get_by_role("button", name="Neuer Auftrag", exact=True).click()
                expect(form.get_by_label("Kunde / Unternehmen")).to_be_focused()
                page.screenshot(path=str(artifacts / "form-mobile.png"), full_page=True)
                assert page.locator("#order-dialog").bounding_box()["width"] < 390
                form.get_by_label("Abholdatum").scroll_into_view_if_needed()
                expect(form.get_by_label("Abholdatum")).to_be_in_viewport()
                page.keyboard.press("Escape")
                for width in [320, 768, 1024]:
                    page.set_viewport_size({"width": width, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"Überlauf bei {width}px"
                assert not errors, errors
                browser.close()
                print("Browserprüfung bestanden: Filter, Pagination, Anlegen, Bearbeiten, Statusablauf, Stornieren, Persistenz, CSV, HTML-Escaping und Mobilansicht.")
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            sock.close()


if __name__ == "__main__":
    main()
