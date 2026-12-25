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
    assert "Prefix Lab — LLM Inference Optimization" in page.title()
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
    with info.value.path().open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 12
    expected = json.loads((ROOT / "data/q8.json").read_text(encoding="utf-8"))[
        "results"
    ]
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


def generation_check(page):
    at = page.locator
    at("a.generation-link").click()
    at("#chart .rail").first.wait_for()
    assert at("#chart .rail").count() == 4
    assert "314 shared" in at("#budget").inner_text()
    assert "2.26×" in at("#chart .metric").last.inner_text()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    at("#size").select_option("4")
    at("#language").select_option("uz")
    assert "74 shared" in at("#budget").inner_text()
    assert "12 of 12" in at("#policy").inner_text()
    at("#comparison summary").click()
    with page.expect_download() as info:
        at("#download").click()
    with info.value.path().open(encoding="utf-8") as f:
        selected = list(csv.DictReader(f))
    with (ROOT / "results/generation.tsv").open(encoding="utf-8") as f:
        table = list(csv.DictReader(f, delimiter="\t"))
    assert selected == [
        r for r in table if (r["model"], r["language"], r["rows"]) == ("q8", "uz", "4")
    ]
    at("#next-error").click()
    assert at("#outputs .verdict:not(.exact)").count() > 0
    at("#next-difference").click()
    assert len(set(at("#outputs code").all_text_contents())) > 1
    at("#language").select_option("en")
    at("#size").select_option("4")
    at("#list").select_option("5")
    at("#query").select_option("2")
    at("#path").select_option("split")
    assert at("#outputs code").all_text_contents() == [
        "D-826",
        "D-844",
        "D-844",
        "D-844",
    ]
    assert at("#tokens span").count() == 6
    assert "Stop" in at("#tokens span").last.inner_text()
    assert page.url.endswith("#q8/g05-04-en/2/split/exact24/trace")
    page.reload()
    assert "764" in at("#ask").inner_text()
    at("#trace summary").click()
    assert "764 | D-844" in at("#input").inner_text()
    at("#format").select_option("q4")
    at('nav a[data-section="templates"]').click()
    assert "0/96 exact" in at("#cross article").nth(2).inner_text()
    at("#scoring").select_option("contains_code")
    page.reload()
    assert at("#cross article").count() == 4
    assert "56/96 contain it" in at("#cross article").nth(2).inner_text()
    assert "D-844" in at("#cross article").nth(2).inner_text()
    at("#cross summary").nth(2).click()
    assert "Jadvaldan" in at("#cross pre").nth(2).inner_text()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")


def platforms_check(page):
    at = page.locator
    at("a.platform-link").click()
    at("#plot .series").first.wait_for()
    assert at("#plot .series").count() == 3
    assert "Xeon" in at("#hardware").inner_text()
    assert at("#plot .dot").count() == 36
    assert at("#plot .series strong").first.inner_text() == "2.09×"
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    at("#model").select_option("q8")
    at("#language").select_option("uz")
    at("#size").select_option("4")
    at("#comparison").select_option("split_first")
    at("#phase-detail summary").click()
    assert at("#phases tbody tr").count() == 6
    assert at("#phases tbody tr").first.locator("td").count() == 6
    at("#inspect summary").click()
    assert at("#lists tbody tr").count() == 36
    assert at("#subset p").count() == 3
    assert "1.10×" in at("#plot .series").first.inner_text()
    assert "EPYC" in at("#hardware").inner_text()
    with page.expect_download() as info:
        at("#export").click()
    with info.value.path().open(encoding="utf-8") as f:
        selected = list(csv.DictReader(f))
    with (ROOT / "results/platform-sessions.tsv").open(encoding="utf-8") as f:
        table = list(csv.DictReader(f, delimiter="\t"))
    wanted = [
        r
        for r in table
        if (r["model"], r["language"], r["rows"], r["comparison"])
        == ("q8", "uz", "4", "split_first")
    ]
    assert len(selected) == len(wanted) == 36
    for row, ref in zip(selected, wanted, strict=True):
        assert float(row.pop("ratio")) == float(ref.pop("ratio"))
        assert row == ref
    at("#jump").click()
    assert at("#output-model").input_value() == "q8"
    assert at("#cache div").count() == 3
    with (ROOT / "results/platform-tokens.tsv").open(encoding="utf-8") as f:
        summaries = list(csv.DictReader(f, delimiter="\t"))
    for s in summaries:
        at("#host").select_option(s["platform"])
        at("#output-model").select_option(s["model"])
        at("#path").select_option(s["method"])
        assert at("#totals strong").all_text_contents() == [
            s["same"],
            s["first"],
            s["later"],
        ]
        assert at("#example").is_visible() == (s["same"] != "192")
    interesting = next((s for s in summaries if int(s["same"]) < 191), None)
    if interesting:
        at("#host").select_option(interesting["platform"])
        at("#output-model").select_option(interesting["model"])
        at("#path").select_option(interesting["method"])
        first = at("#case-title").inner_text()
        at("#next").click()
        assert at("#case-title").inner_text() != first or at(
            "#position"
        ).inner_text().startswith("2 /")
        assert at("#sequences .hot").count() == 2
        deep_link = page.url
        page.reload()
        assert page.url == deep_link
        assert at("#position").inner_text().startswith("2 /")
        at("#prev").click()
        assert at("#case-title").inner_text() == first
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        at("#detail").click()
        at("#outputs .gen-answer").first.wait_for()
        assert first.split(" · ")[0].split()[-1] in at("#ask").inner_text()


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
            generation_check(page)
            platforms_check(page)
            assert not errors, errors
            page.close()
            print(f"Passed at {width}px")
