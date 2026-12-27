import json
from datetime import datetime, timezone
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

HTML_FILE = Path("flight_tracker_ruh_uk.html")
HISTORY_FILE = Path("ruh_man_lon_price_history.json")


def load_config(html_path: Path) -> dict:
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
    cfg_tag = soup.find("script", id="flight-tracker-config")
    if not cfg_tag or not cfg_tag.string:
        raise ValueError("Missing #flight-tracker-config JSON in HTML file.")
    return json.loads(cfg_tag.string)


def build_urls(cfg: dict) -> dict[str, str]:
    orig = cfg["origin"].lower()
    out_d = cfg["outbound_date"].replace("-", "")[2:]  # YYMMDD e.g. 270304
    ret_d = cfg["return_date"].replace("-", "")[2:]    # YYMMDD e.g. 270327
    adults = cfg["passengers"]["adults"]

    urls = {}
    for dest in cfg["destinations"]:
        d_low = dest.lower()
        d_code = "lond" if dest.upper() == "LON" else d_low
        urls[dest.upper()] = (
            f"https://www.skyscanner.com.sa/transport/flights/{orig}/{d_code}/{out_d}/{ret_d}/"
            f"?adults={adults}&cabinclass=economy&rtn=1"
        )
    return urls


def scrape_page_prices(url: str, timeout_ms: int = 25000) -> list[dict]:
    """Loads search page in headless Chromium and extracts visible prices & time/stop hints."""
    findings = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            locale="en-GB",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(7000)
            body_text = page.inner_text("body")
            lines = [line.strip() for line in body_text.splitlines() if line.strip()]
            for line in lines:
                if any(curr in line for curr in ["SAR", "£", "$", "﷼"]):
                    findings.append({"raw_line": line[:180], "url": url})
        except Exception as exc:
            findings.append({"error": str(exc), "url": url})
        finally:
            browser.close()
    return findings


def main() -> None:
    cfg = load_config(HTML_FILE)
    urls = build_urls(cfg)
    run_ts = datetime.now(timezone.utc).isoformat()

    report = {
        "checked_at_utc": run_ts,
        "config": cfg,
        "results": {},
    }

    for dest, url in urls.items():
        print(f"Checking {dest}: {url}")
        report["results"][dest] = scrape_page_prices(url)

    history = []
    if HISTORY_FILE.exists():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            history = []

    history.append(report)
    HISTORY_FILE.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved snapshot to {HISTORY_FILE}")


if __name__ == "__main__":
    main()
