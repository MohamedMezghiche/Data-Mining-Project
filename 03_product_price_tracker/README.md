# 03 — Product Price Tracker

Scrape musical-instrument prices from **Ceneo.pl** (Polish price-comparison
site aggregating dozens of shops), track how the lowest price changes over
time, and use an "expected price" model to tell which drops are real deals.

Methodology notes (business understanding → deployment): [`NOTES.md`](NOTES.md).

## Pipeline

| Stage | Script | Output |
|---|---|---|
| 2. Acquisition | `src/scraper.py` | `data/raw/snapshots/ceneo_<UTC>.csv`, `data/raw/scrape_log.csv` |
| 3. Cleaning | `src/cleaning.py` | `data/processed/observations.csv`, `products_latest.csv`, `cleaning_report.md` |
| 4. Features | `src/features.py` | `data/processed/features.csv` |
| 5–6. Tracking & viz | `src/tracking.py` | `reports/price_changes.csv`, `reports/tracking_summary.md`, `reports/figures/01–03` |
| 5–6. Modeling & eval | `src/modeling.py` | `reports/model_results.md`, `data/processed/products_scored.csv`, `reports/figures/07–09` |
| 7. Deployment | `src/report.py`, `run_snapshot.sh` (cron) | `reports/daily_report.md`, hourly snapshots |

## Run

From the repository root, with the virtual environment active
(`pip install -r requirements.txt`):

```bash
python 03_product_price_tracker/src/scraper.py          # one snapshot (~15 min, polite delays)
python 03_product_price_tracker/src/cleaning.py
python 03_product_price_tracker/src/features.py
python 03_product_price_tracker/src/tracking.py
python 03_product_price_tracker/src/modeling.py         # retrain the expected-price model
python 03_product_price_tracker/src/report.py           # daily report (uses the last trained model)
```

Scraper options: `--categories Gitary Mikrofony`, `--max-filter-pages 10`,
`--min-delay 4 --max-delay 7`. Report options: `--hours 24 --top 15 --min-shops 2`.

Hourly collection on a machine: `5 * * * * /path/to/repo/03_product_price_tracker/run_snapshot.sh`
(scrapes, then refreshes cleaning → features → tracking → daily report). The same job runs
on GitHub Actions (`.github/workflows/price_tracker.yml`, hourly + manual trigger) and
commits the new snapshot and reports to the branch set in `TRACKER_BRANCH`. Run one
collector at a time, not both.

## Data

Categories: guitars (`Gitary`), keyboards (`Instrumenty_klawiszowe`),
microphones (`Mikrofony`), percussion (`Instrumenty_perkusyjne`),
guitar amplifiers (`Wzmacniacze_do_gitar`).

Snapshot columns: `snapshot_id, scraped_at, source, category, category_slug,
page_url, position, product_id, product_name, brand, price_pln, min_price_pln,
shop_count, offer_count_free_shipping, rating, review_count,
recently_purchased, badge, attributes`.

## Responsible collection

Only robots.txt-allowed category and facet pages are fetched, sequentially,
with 4–7 s random delays (~130 requests per snapshot). Ceneo's login-only
price history and its JavaScript bot-check on deep pagination are **not**
bypassed; coverage comes from facet pages instead.

## Results

Auto-generated reports: `reports/daily_report.md` (what moved in the last 24 h,
refreshed hourly), `reports/tracking_summary.md` (price changes over time) and
`reports/model_results.md` (model evaluation). Interpretation and lessons
learned are in [`NOTES.md`](NOTES.md) §3 and §6.

Headline numbers (hourly snapshots from 13 Dec 2026, ~2 970 products):

- **Price tracking**: between consecutive hourly snapshots only ~0.3 % of
  products change price; over 24 h a handful of real moves appear (e.g. a steel
  tongue drum −46 %, a Harley Benton bass amp −10 %). Every drop is listed with
  its model-expected price so that "cheaper than yesterday" can be separated from
  "cheap for what it is".
- **Expected-price regression** (target `log price`, 5-fold CV): gradient
  boosting reaches **R² = 0.55** from listing metadata only; `product_type`,
  `category` and `brand` carry almost all the signal. A tempting feature,
  `free_shipping_share`, turned out to be a proxy for price itself and would have
  inflated R² to 0.68 — it is kept only as a leakage ablation.
- **Residual extremes are data-quality findings**, not deals: mis-categorised
  accessories (piano benches, tool kits, phone speakers) and 30–100 k PLN
  orchestral percussion sharing a product type with cheap items. The daily report
  shows them as a review list.

| | |
|---|---|
| ![](reports/figures/01_category_median_trend.png) | ![](reports/figures/02_change_share_per_snapshot.png) |
| ![](reports/figures/03_biggest_price_moves.png) | ![](reports/figures/07_model_comparison.png) |
| ![](reports/figures/08_feature_importance.png) | ![](reports/figures/09_regression_residuals.png) |
