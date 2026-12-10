"""Zrzuty ekranu pięciu widoków aplikacji i panelu reguły do README i sprawozdania (docs/zrzuty/*.png).

    .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m playwright install chromium-headless-shell
    .venv/bin/python app.py &            # aplikacja musi działać
    .venv/bin/python scripts/zrzuty.py [adres=http://127.0.0.1:8000]
"""

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "docs" / "zrzuty"
TABS = ["graf", "wykres", "reguly", "kroki", "dane"]


def main(url):
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        # format pól daty Chromium bierze z języka systemu, nie z locale strony
        browser = p.chromium.launch(env={**os.environ, "LANG": "pl_PL.UTF-8", "LANGUAGE": "pl"})
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2,
                                locale="pl-PL", timezone_id="Europe/Warsaw",
                                reduced_motion="reduce", color_scheme="light")
        page.goto(f"{url}/?theme=light", wait_until="networkidle")
        for tab in TABS:
            page.click(f"#t-{tab}")
            page.wait_for_function("id => document.getElementById(id).innerText.trim()", arg=f"v-{tab}")
            page.wait_for_load_state("networkidle")
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(300)  # rysowanie D3 po odpowiedzi
            page.screenshot(path=OUT / f"{tab}.png")
            print(OUT / f"{tab}.png")
        # panel reguły z newsami i podświetlonymi słowami
        page.click("#t-reguly")
        page.click("#v-reguly tbody tr")
        page.wait_for_function("!document.getElementById('detail').inert")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(300)
        page.screenshot(path=OUT / "regula.png")
        print(OUT / "regula.png")
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000")
