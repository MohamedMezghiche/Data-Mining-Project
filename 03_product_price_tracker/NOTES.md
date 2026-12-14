# 03 — Product Price Tracker: Project Notes

Working notes following the data mining pipeline taught in class
(Business Understanding → Deployment). Kept short on purpose; each section
records *what we decided, why, and what we observed*.

---

## 1. Business Understanding

**Question.** How are prices of musical instruments distributed across the
Polish online market, how do they move over time, and can we spot products
that are unusually cheap or expensive given their characteristics?

**Why musical instruments.** A focused niche is easier to interpret than
"all electronics", and the original target (Thomann, Europe's largest music
retailer) turned out to be behind Cloudflare bot protection. Ceneo.pl, a
Polish price-comparison site, aggregates offers from dozens of shops
(Thomann included), so tracking Ceneo's lowest price indirectly tracks the
whole market.

**KPIs / success criteria.**
- Tracker collects ≥ 1 000 unique products per snapshot, ≥ 95 % with a valid price.
- Snapshots run unattended on a schedule (hourly) with a request log.
- Price changes between snapshots are detected and visualised per product/category.
- A model predicts a product's price from its attributes with a measurable
  error (RMSE / MAE / R²) evaluated by cross-validation; residuals flag
  under-/over-priced items.

**Scope & constraints.**
- 5 Ceneo categories: guitars, keyboards, microphones, percussion, guitar amplifiers.
- Only the *lowest* price per product (what Ceneo shows on listing pages).
- Time window is short (project deadline), so the time series is hours/days
  long; the pipeline is built to keep running.
- Respect robots.txt, rate limits and never bypass access controls.

**Context of use.** A shopper or small shop owner could use the output to see
market price levels, get a daily list of price drops, and tell which drops are
genuine deals (cheap relative to comparable listings) rather than small
fluctuations on already-expensive items.

---

## 2. Data Acquisition and Selection

**Source evaluation (13 Dec 2026).**

| Site | robots.txt | Plain HTTP works? | Notes |
|---|---|---|---|
| thomann.de | category pages allowed | ❌ Cloudflare "Just a moment" challenge, HTTP 429 | not usable without bypassing protection |
| ceneo.pl | category + filter pages allowed | ✅ | price history requires login (not used); deep pagination triggers a JS bot-check (not bypassed) |
| morele.net | allowed | ✅ | electronics only, no instruments |
| akakce.com | allowed | ✅ | Turkish, price history loaded via JS |
| x-kom, mediaexpert, hepsiburada, cimri, muziker, gear4music | — | ❌ 403 / Cloudflare | |

**Chosen source: Ceneo.pl listing pages.** Each product row carries clean
`data-*` attributes plus visible fields:

| Field | Where it comes from |
|---|---|
| `product_id`, `product_name`, `brand` | `data-pid`, `data-productname`, `data-brand` |
| `price_pln` (lowest offer), `min_price_pln` | `.price .value/.penny`, `data-productminprice` |
| `shop_count`, `offer_count_free_shipping` | "w 10 sklepach", "w 9 ofertach" |
| `rating` (0–5), `review_count` | "4,9 / 5", "75 opinii" |
| `recently_purchased` (last 90 days) | `data-productrecentlypurchased` |
| `badge` | "Bestseller", "Wysoko oceniany", "Popularny teraz" |
| `attributes` | `Rodzaj: Klasyczne \| Ilość strun: 6 strun \| Kolor: Brązowe` |
| `snapshot_id`, `scraped_at`, `page_url`, `position` | added by the scraper |

**Coverage strategy.** Pagination is bot-checked, so instead of pages 2..N
we fetch the first page of each category plus its allowed facet pages
(product type `Rodzaj:` and brand `p:`), ~30 products each, then
de-duplicate by `product_id`. ~130 requests per snapshot, 4–7 s apart.

**Schedule.** `run_snapshot.sh` via cron, hourly at minute 5
(`5 * * * * .../run_snapshot.sh`). Each run writes
`data/raw/snapshots/ceneo_<UTC timestamp>.csv` and appends one line to
`data/raw/scrape_log.csv`.

**Known data-quality issues to expect** (feed into stage 3):
- Same product appears on several facet pages → duplicates within a snapshot.
- Products without reviews have missing `rating` / `review_count`.
- Some rows (sponsored placements) lack `shop_count`.
- `attributes` is a free-text "key: value | key: value" string.
- Prices are in PLN with Polish formatting (`10 399,00`), parsed at scrape time.

---

## 3. Data Preprocessing and Cleaning

Implemented in `src/cleaning.py` → `data/processed/observations.csv` (one row per
product per snapshot) and `data/processed/products_latest.csv` (one row per product).

Steps:
1. Load all snapshot CSVs, enforce dtypes (`scraped_at` → UTC datetime, numeric columns).
2. Drop exact duplicates of (`snapshot_id`, `product_id`) keeping the first occurrence
   (the one from the plain category page, which has the most reliable position).
3. Missing values:
   - `rating`, `review_count` missing ⇒ product has no reviews ⇒ `review_count = 0`,
     `rating` kept as NaN plus an indicator `has_reviews`.
   - `shop_count` missing ⇒ imputed with 1 (a product listed must have ≥ 1 offer).
   - rows with missing `price_pln` are dropped (cannot be tracked).
4. Parse `attributes` into `product_type` (from `Rodzaj:`) and `color` (from `Kolor:`);
   drop the raw string and purely technical columns (`page_url`, `position`).
5. Outliers: prices are flagged, not removed, using a robust rule per category
   (|modified z-score of log price| > 3.5). Flagged rows are kept with `price_outlier = True`
   so the tracker still follows them, while models can exclude them.
6. Standardise text (strip, brand title-case), sanity checks (`price > 0`, `0 ≤ rating ≤ 5`).

Observations (first snapshot, 3 267 raw rows → 2 931 clean products; full numbers in
`data/processed/cleaning_report.md`):

- **336 duplicates** – the same product appears on several facet pages (e.g. in the
  "Rodzaj: electric guitar" page and in the "brand: Fender" page). Expected by design.
- **`shop_count` missing in 1 025 rows** – checked in the HTML: Ceneo renders the
  "offers in N shops" element *empty* when there is exactly one offer. So "missing"
  actually means 1 → imputing 1 is the correct, not just convenient, choice.
- **`rating` present but `review_count` missing in ~230 rows** – Ceneo shows a
  placeholder rating ("4/0") on products with zero reviews. A rating without reviews is
  not information, so it is set to NaN (1 796 products, 61 %, have no reviews at all).
- **8 price outliers** (|modified z| > 3.5 on log price within category): two
  concert grand pianos at ~600 000 PLN (genuine), and 2–20 PLN items that are
  **category pollution** – phone replacement microphones and string cutters listed under
  "Microphones"/"Guitars". Flagging instead of deleting keeps the tracker honest while
  letting the models skip them.
- Accessories in instrument categories (piano bench, tool kits, music stands, children's
  glockenspiels) are the main source of noise downstream: they are legitimate listings
  but not instruments, and no feature distinguishes them except the product name.

---

## 4. Data Transformation and Feature Engineering

Implemented in `src/features.py`.

- `log_price` (prices are right-skewed; log makes them ~normal).
- `price_z_in_category`: z-score of `log_price` within category (relative position).
- `popularity = log1p(review_count)`, `demand = log1p(recently_purchased)`,
  `competition = log1p(shop_count)`.
- `has_reviews`, `has_badge` binary indicators.
- One-hot encoding for `category`, `product_type`; brand reduced to top-N + `Other`
  before one-hot (to avoid hundreds of sparse columns).
- Numeric features standardised (`StandardScaler`) inside model pipelines so that
  scaling is fitted on training folds only.
- PCA was tried on the scaled numeric block (2 components) to visualise clusters; it was
  dropped together with the clustering task (see §5) — with only 4–5 numeric features there
  is no dimensionality problem to solve.
- **Leakage check.** `free_shipping_share` (share of offers with free shipping) looked like a
  good feature but is a near step-function of price: shops give free shipping above a
  price threshold, so the share is ~0.15 for products under 50 PLN and ~0.99 above 10 000 PLN
  (Spearman ρ = 0.67 with log price). It is a *proxy for the target*, not a cause, so it is
  excluded from the main models and only shown as an ablation row.

---

## 5. Modeling and Pattern Mining

Two tasks, kept deliberately simple so that each one answers a concrete question:

1. **Price change mining** (time dimension, `src/tracking.py`) – from `observations.csv`:
   per-product price deltas between consecutive snapshots, share of products that changed,
   biggest drops/rises, category-level price index over time. *Question: what got cheaper
   or more expensive since the last snapshot?* This is the core of a price tracker and needs
   no learned model.
2. **Expected-price regression** (cross-section, `src/modeling.py`) – predict `log_price`
   from category, product type, brand, rating, review count, shop count, recent purchases.
   The prediction is the price a product "should" have given its listing metadata;
   residual = log(actual) − log(expected) is a *price surprise* (negative ⇒ cheaper than
   comparable listings). *Question: given a drop, is the product now cheap relative to its
   peers, or was it expensive to begin with?* Models compared: a mean baseline (lower
   bound), Ridge regression (linear reference) and Gradient Boosting (non-linear
   interactions, e.g. brand × type).

**Tried and dropped.** K-Means clustering (silhouette best at k = 2, a trivial "has
reviews / no reviews" split) and Isolation Forest (88 flags, overlapping the residual rule on
a single product) were implemented in an earlier version. They produced descriptive
statistics rather than anything usable by a price tracker, so they were removed to keep the
project focused on one model with a clear operational role.

---

## 6. Evaluation and Interpretation

Protocol: 5-fold shuffled cross-validation on `log_price`; RMSE / MAE / R² on the log scale,
MAE in PLN and median absolute percentage error after back-transforming; train − CV R² gap
as an overfitting check; out-of-fold error per category as a bias check; one ablation row
for the leaky feature. Full tables: `reports/model_results.md` (regenerated with the data).

Results on the latest training run (see the header of `model_results.md` for the product
count and date):

| model | CV R² | CV RMSE (log) | median APE | train − CV R² |
|---|---|---|---|---|
| Baseline (mean) | 0.00 | 1.59 | 80 % | 0.00 |
| Ridge regression | 0.51 | 1.11 | 58 % | 0.02 |
| **Gradient boosting** | **0.54** | **1.08** | 58 % | 0.06 |
| GB + free-shipping proxy (leaky, ablation) | 0.68 | – | – | – |

- Gradient boosting is selected: best CV RMSE, small overfit gap. Half of the variance of
  log price is explained from listing metadata alone (no technical specs). The median error
  is still ~55 %, so the model is a *price-level* predictor ("a few hundred vs a few
  thousand PLN"), not a price-tag predictor — this is why residuals are used as a
  ranking signal, never as an absolute "fair price".
- Permutation importance (held-out 20 %): `product_type` (0.49) ≫ `category` (0.20) >
  `competition` (0.13) ≈ `brand` (0.12); popularity, demand and rating add almost nothing.
  What the product *is* matters far more than how popular it is.
- Per-category R² ranges from 0.20 (amplifiers) to 0.63 (keyboards): the model works where
  `product_type` separates price bands well (digital piano vs keyboard vs grand) and poorly
  where one type spans a wide price range (amplifiers, microphones).
- The leaky ablation would have reported R² = 0.68 — a 0.14 gain that is pure target
  leakage. This is the single most important lesson of the project.
- Residual extremes are mostly **mis-categorised listings** (a piano bench typed as a piano,
  tool kits typed as guitars) and professional orchestral percussion (timpani at 60–70 k PLN
  sharing a `product_type` with 300 PLN items). The regression is therefore also a
  data-quality tool: the daily report shows these as a "review list" with an explicit
  caveat, not as deals.
- **Operational output.** `src/report.py` writes `reports/daily_report.md`: collection
  health, net price moves over the last 24 h, drops enriched with `expected_pln` /
  `vs_expected_pct` (deal candidates = own-history drop *and* below peers), rises, the
  review list, and a per-category overview. Price tracking statistics and figures 01–03 are
  in `reports/tracking_summary.md` and `reports/figures/`.

---

## 7. Deployment and Monitoring

- **Collection**: hourly cron job on the development machine (`run_snapshot.sh`, minute 5
  of every hour) runs the scraper and then refreshes cleaning → features → tracking → daily
  report, so `reports/daily_report.md` is always at most one hour old. Retraining
  (`modeling.py`) is manual and infrequent — the cross-section changes slowly.
- **Monitoring**: `scrape_log.csv` (requests, rows, unique products, duration, warnings per
  run) and the *Collection health* section of the daily report. A run with far fewer rows
  than usual, or a jump in warnings, signals a site change or blocking; a missing hourly
  snapshot signals a machine/cron problem (4 runs missed so far while the laptop slept).
- **GitHub Actions** (`.github/workflows/price_tracker.yml`): the same hourly job on
  GitHub's runners (scrape → refresh → retrain → commit), so collection does not depend on
  the laptop being awake. Catch: `schedule` triggers only fire from the workflow file on the
  default branch, so the file lives on `main` and checks out / pushes to the project branch
  (`TRACKER_BRANCH`). **Result: blocked.** The first run (13 Dec, 20:43 UTC) got Ceneo's
  bot-check page on every request and wrote a 0-row snapshot — datacenter IPs are treated as
  bots. We do not bypass bot checks, so the workflow is disabled in GitHub and collection
  stays on the laptop cron. The empty snapshot and its log row were removed.
- **Web viewer** (`web/app.py`): small Flask page that renders every project's README,
  reports, CSVs and figures live from the repository folders.
- Possible next steps: retrain weekly as more snapshots accumulate, extend tracking to
  per-shop offers once more history exists, add product-name features to separate
  accessories from instruments, show the daily report and alerts in the web viewer.
