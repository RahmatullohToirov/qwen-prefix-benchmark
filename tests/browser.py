"""Smoke-test local, packaged or deployed Prefix Lab using Chromium."""

import argparse
import csv
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check(page, url, width):
    page.set_viewport_size({"width": width, "height": 960})
    page.goto(url)
    page.evaluate("document.fonts.ready")
    page.set_default_timeout(5000)
    at = page.locator
    assert at("#ratio").inner_text() == "1.95×"
    assert at("#bars output").all_text_contents() == [
        "1442.6 ms",
        "1771.5 ms",
        "742.4 ms",
    ]
    for name, value in (("model", "q8"), ("lang", "en"), ("size", "12")):
        at(f'input[name="{name}"][value="{value}"] + span').click()
    assert at("#ratio").inner_text() == "2.10×"
    for index in range(4):
        at("#depth button").nth(index).click()
        assert at("#depth [aria-pressed=true]").inner_text() == str(index + 1)
    at("#depth button").first.click()
    assert float(at("#ratio").inner_text()[:-1]) < 1
    at("#measurements summary").click()
    assert at("#table tbody tr").count() == 4
    assert "reversed" in at("#repeat").inner_text()
    with page.expect_download() as info:
        at("#export").click()
    with info.value.path().open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 12
    expected = json.loads((ROOT / "data/q8.json").read_text())["results"]
    times = {(r["id"], r["trial"], r["method"]): r["values"][0]["ns"] for r in expected}
    for r in rows:
        assert (
            r["manifest"].endswith("-12-en")
            and r["model"] == "q8"
            and r["questions"] == "1"
        )
        for method in ("whole", "split", "reuse"):
            assert (
                int(r[method + "_ns"])
                == times[r["manifest"], int(r["trial"]) - 1, method]
            )
    for key, value in (
        ("roster", "3"),
        ("query", "1"),
        ("trial", "2"),
        ("strategy", "reuse"),
    ):
        at("#" + key).select_option(value)
    assert page.url.endswith("#q8/r3-12-en/1/2/reuse/3/answers")
    page.reload()
    assert (
        at("#strategy").input_value() == "reuse" and at("#trial").input_value() == "2"
    )
    at("#different").click()
    choices = at("#choices strong")
    assert choices.count() == 2
    positions = choices.evaluate_all(
        "els=>els.map(e=>Array.from(e.parentElement.children).indexOf(e))"
    )
    assert positions[0] != positions[1]
    at("#flip").click()
    assert at("#cuts tr td:nth-child(3).changed").count() >= 1
    at("#prompt-wrap summary").click()
    assert at("#prompt").text_content().endswith("<|im_start|>assistant\n")
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.goto(url + "#q4/r1-04-uz/4/4/split/1/answers")
    page.wait_for_url("**/r1-04-uz/4/4/split/1/answers")
    at('#question:has-text("190-joʻnatma")').wait_for()
    assert "190-joʻnatma" in at("#question").text_content()
    assert at("#cuts tbody tr").first.locator("td").all_text_contents()[:2] == [
        "A",
        "D",
    ]
    assert at("#cuts tbody tr").first.locator("td").last.text_content() == "A"
    assert "Expected bin D" in at("#answer").inner_text()
    assert "Q4 #16 (outside A–D)" in at("#top-token").inner_text()
    at("nav a").first.click()
    assert page.url.endswith("/split/1/time")
    assert at("#depth [aria-pressed=true]").inner_text() == "4"
    assert page.evaluate("document.body.scrollWidth <= innerWidth")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=(ROOT / "docs/index.html").as_uri())
    args = parser.parse_args()
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        for width in (1360, 820, 390, 320):
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            check(page, args.url, width)
            assert not errors, errors
            page.close()
            print(f"Passed at {width}px")
