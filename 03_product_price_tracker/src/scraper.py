"""Ceneo.pl price snapshot scraper for musical-instrument categories.

Each run produces one timestamped CSV snapshot under data/raw/snapshots/.
Running it repeatedly (e.g. hourly via cron) builds the price history that
the rest of the pipeline analyses.

Collection rules followed:
- robots.txt of ceneo.pl allows category and filter pages; we only fetch those.
- Deep pagination triggers a JavaScript bot-check on Ceneo, which we do NOT
  bypass. Instead we widen coverage through allowed filter pages
  (product type `Rodzaj:` and brand `p:` facets), each returning ~30 products.
- Requests are sequential with a randomised delay (default 4-7 s).
"""

from __future__ import annotations

import argparse
import csv
import logging
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.ceneo.pl"
PROJECT_DIR = Path(__file__).resolve().parents[1]
SNAPSHOT_DIR = PROJECT_DIR / "data" / "raw" / "snapshots"
LOG_PATH = PROJECT_DIR / "data" / "raw" / "scrape_log.csv"

# Category slug -> human label. Slugs are the public Ceneo category paths.
CATEGORIES = {
    "Gitary": "guitars",
    "Instrumenty_klawiszowe": "keyboards",
    "Mikrofony": "microphones",
    "Instrumenty_perkusyjne": "percussion",
    "Wzmacniacze_do_gitar": "guitar_amplifiers",
}

# Facets used to widen coverage. Order matters: type facets first, then brands.
FACET_PRIORITY = ("Rodzaj", "p")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "pl,en;q=0.8",
}

FIELDS = [
    "snapshot_id",
    "scraped_at",
    "source",
    "category",
    "category_slug",
    "page_url",
    "position",
    "product_id",
    "product_name",
    "brand",
    "price_pln",
    "min_price_pln",
    "shop_count",
    "offer_count_free_shipping",
    "rating",
    "review_count",
    "recently_purchased",
    "badge",
    "attributes",
]

INTERSTITIAL_MARKER = "Przejdź do Ceneo"

log = logging.getLogger("ceneo_scraper")


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    return session


def polite_sleep(min_s: float, max_s: float) -> None:
    time.sleep(random.uniform(min_s, max_s))


def fetch(session: requests.Session, url: str, retries: int = 2) -> str | None:
    """GET a page; return HTML or None if blocked/failed."""
    for attempt in range(retries + 1):
        try:
            resp = session.get(url, timeout=30)
        except requests.RequestException as exc:
            log.warning("request error %s (%s)", url, exc)
            resp = None
        if resp is not None and resp.status_code == 200:
            if INTERSTITIAL_MARKER in resp.text:
                log.warning("bot-check interstitial on %s, skipping", url)
                return None
            return resp.text
        if resp is not None and resp.status_code == 429:
            wait = 30 * (attempt + 1)
            log.warning("429 on %s, backing off %ss", url, wait)
            time.sleep(wait)
            continue
        if resp is not None:
            log.warning("HTTP %s on %s", resp.status_code, url)
            return None
        time.sleep(5)
    return None


def _int(text: str | None) -> int | None:
    if not text:
        return None
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def _float_pl(text: str | None) -> float | None:
    if not text:
        return None
    cleaned = text.replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_rows(html: str, category_slug: str, page_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for pos, row in enumerate(soup.select("div.cat-prod-row")):
        pid = row.get("data-pid")
        if not pid:
            continue

        name_el = row.select_one(".cat-prod-row__name")
        price_el = row.select_one(".cat-prod-row__price .price")
        price = None
        if price_el:
            value = price_el.select_one(".value")
            penny = price_el.select_one(".penny")
            price = _float_pl(
                (value.get_text() if value else "") + (penny.get_text() if penny else "")
            )

        score_el = row.select_one(".product-score")
        rating = None
        if score_el:
            # text looks like "4,9 / 5" -> take the first number
            match = re.search(r"\d+(?:,\d+)?", score_el.get_text())
            rating = _float_pl(match.group(0)) if match else None

        reviews_el = row.select_one(".prod-review__qo")
        shops_el = row.select_one(".shop-numb")
        free_ship_el = row.select_one(".listing-shops-number")
        badge_el = row.select_one(".special-offer__promotions-list__value")

        attributes = " | ".join(
            re.sub(r"\s+", " ", li.get_text(" ", strip=True))
            for li in row.select("ul.prod-params li")
        )

        rows.append(
            {
                "source": "ceneo.pl",
                "category": CATEGORIES.get(category_slug, category_slug),
                "category_slug": category_slug,
                "page_url": page_url,
                "position": pos,
                "product_id": pid,
                "product_name": (
                    row.get("data-productname")
                    or (name_el.get_text(strip=True) if name_el else None)
                ),
                "brand": row.get("data-brand") or None,
                "price_pln": price if price is not None else _float_pl(row.get("data-price")),
                "min_price_pln": _float_pl(row.get("data-productminprice")),
                "shop_count": _int(shops_el.get_text() if shops_el else None),
                "offer_count_free_shipping": _int(
                    free_ship_el.get_text() if free_ship_el else None
                ),
                "rating": rating,
                "review_count": _int(reviews_el.get_text() if reviews_el else None),
                "recently_purchased": _int(row.get("data-productrecentlypurchased")),
                "badge": badge_el.get_text(strip=True) if badge_el else None,
                "attributes": attributes or None,
            }
        )
    return rows


def discover_filter_pages(html: str, category_slug: str, limit: int) -> list[str]:
    """Return allowed facet URLs (type and brand filters) for a category page."""
    soup = BeautifulSoup(html, "lxml")
    pattern = re.compile(rf"^/{re.escape(category_slug)}/([A-Za-z_]+):[^/\"]+\.htm$")
    found: dict[str, set[str]] = {}
    for a in soup.select("a[href]"):
        match = pattern.match(a["href"])
        if match:
            found.setdefault(match.group(1), set()).add(a["href"])
    ordered: list[str] = []
    for facet in FACET_PRIORITY:
        ordered.extend(sorted(found.get(facet, ())))
    return ordered[:limit]


def write_log(entry: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    new_file = not LOG_PATH.exists()
    with LOG_PATH.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(entry.keys()))
        if new_file:
            writer.writeheader()
        writer.writerow(entry)


def scrape_snapshot(
    categories: dict[str, str],
    max_filter_pages: int,
    delay: tuple[float, float],
) -> Path:
    started = datetime.now(timezone.utc)
    snapshot_id = started.strftime("%Y%m%dT%H%M%SZ")
    session = build_session()
    all_rows: list[dict] = []
    requests_made = 0

    for slug in categories:
        category_url = f"{BASE_URL}/{slug}"
        html = fetch(session, category_url)
        requests_made += 1
        if html is None:
            continue
        all_rows.extend(parse_rows(html, slug, category_url))
        filter_pages = discover_filter_pages(html, slug, max_filter_pages)
        log.info("%s: %d filter pages", slug, len(filter_pages))

        for href in filter_pages:
            polite_sleep(*delay)
            url = BASE_URL + href
            html = fetch(session, url)
            requests_made += 1
            if html is None:
                continue
            all_rows.extend(parse_rows(html, slug, url))
        polite_sleep(*delay)

    scraped_at = started.isoformat(timespec="seconds")
    for row in all_rows:
        row["snapshot_id"] = snapshot_id
        row["scraped_at"] = scraped_at

    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SNAPSHOT_DIR / f"ceneo_{snapshot_id}.csv"
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)

    unique_products = len({r["product_id"] for r in all_rows})
    duration = (datetime.now(timezone.utc) - started).total_seconds()
    write_log(
        {
            "snapshot_id": snapshot_id,
            "scraped_at": scraped_at,
            "requests": requests_made,
            "rows": len(all_rows),
            "unique_products": unique_products,
            "duration_s": round(duration),
            "file": out_path.name,
        }
    )
    log.info(
        "snapshot %s: %d rows, %d unique products, %d requests, %.0fs -> %s",
        snapshot_id, len(all_rows), unique_products, requests_made, duration, out_path,
    )
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--categories", nargs="*", default=list(CATEGORIES),
        help="Ceneo category slugs to scrape (default: all configured)",
    )
    parser.add_argument(
        "--max-filter-pages", type=int, default=25,
        help="max facet pages per category (type facets first, then brands)",
    )
    parser.add_argument("--min-delay", type=float, default=4.0)
    parser.add_argument("--max-delay", type=float, default=7.0)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    unknown = [c for c in args.categories if c not in CATEGORIES]
    if unknown:
        parser.error(f"unknown categories: {unknown}; choose from {list(CATEGORIES)}")
    scrape_snapshot(
        {c: CATEGORIES[c] for c in args.categories},
        max_filter_pages=args.max_filter_pages,
        delay=(args.min_delay, args.max_delay),
    )


if __name__ == "__main__":
    main()
