import json
import re
from datetime import datetime, timezone
from pathlib import Path
HTML_FILE = Path("index.html")
HISTORY_FILE = Path("ruh_man_lon_price_history.json")
PRICE_PATTERN = re.compile(
    r"(?P<currency>SAR|USD|GBP|EUR|﷼|£|€|\$)\s*"
    r"(?P<amount>\d[\d,]*(?:\.\d{1,2})?)"
    r"|(?P<amount_after>\d[\d,]*(?:\.\d{1,2})?)\s*"
    r"(?P<currency_after>SAR|USD|GBP|EUR|﷼|£|€|\$)",
    re.IGNORECASE,
)
CURRENCY_CODES = {
    "﷼": "SAR",
    "£": "GBP",
    "€": "EUR",
    "$": "USD",
}


def load_config(html_path: Path) -> dict:
    from bs4 import BeautifulSoup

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


def extract_prices(lines: list[str], url: str, expected_currency: str) -> list[dict]:
    """Extract unique displayed fares from visible search-result text."""
    fares = []
    seen = set()
    for line in lines:
        for match in PRICE_PATTERN.finditer(line):
            currency = match.group("currency") or match.group("currency_after")
            amount_text = match.group("amount") or match.group("amount_after")
            currency = CURRENCY_CODES.get(currency, currency.upper())
            if currency != expected_currency.upper():
                continue
            amount = float(amount_text.replace(",", ""))
            key = (amount, line)
            if key in seen:
                continue
            seen.add(key)
            fares.append({
                "price": amount,
                "currency": currency,
                "raw_line": line[:240],
                "source": "Skyscanner",
                "url": url,
            })
    return fares


def scrape_page_prices(
    url: str, expected_currency: str = "SAR", timeout_ms: int = 25000
) -> list[dict]:
    """Load a search page and return the visible fares in the configured currency."""
    from playwright.sync_api import sync_playwright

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
            page.wait_for_timeout(10000)
            body_text = page.inner_text("body")
           
            
            print("DEBUG:", body_text[:300].replace("\n", " "))
            lines = [line.strip() for line in body_text.splitlines() if line.strip()]
            fares = extract_prices(lines, url, expected_currency)
            return fares
        except Exception as exc:
            return [{"error": str(exc), "url": url}]
        finally:
            browser.close()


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
        fares = scrape_page_prices(url, cfg["currency"])
        report["results"][dest] = {
            "status": "prices_found" if any("price" in fare for fare in fares) else (
                "error" if any("error" in fare for fare in fares) else "no_prices_found"
            ),
            "currency": cfg["currency"],
            "fares": fares,
        }
        fare_count = sum("price" in fare for fare in fares)
        print(f"  {fare_count} {cfg['currency']} fare(s) found")

    history = []
    if HISTORY_FILE.exists():
        history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))

    history.append(report)
    HISTORY_FILE.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved snapshot to {HISTORY_FILE}")


if __name__ == "__main__":
    main()
