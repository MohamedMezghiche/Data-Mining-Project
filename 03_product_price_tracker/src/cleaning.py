"""load raw Ceneo snapshots, clean them, write processed tables.

Outputs (data/processed/):
- observations.csv     one row per (snapshot, product) — used for price tracking
- products_latest.csv  one row per product from its most recent snapshot — used for modeling
- cleaning_report.md   what was dropped / imputed / flagged, with counts

Run:  python src/cleaning.py
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[1]
SNAPSHOT_DIR = PROJECT_DIR / "data" / "raw" / "snapshots"
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"

NUMERIC_COLS = [
    "price_pln",
    "min_price_pln",
    "shop_count",
    "offer_count_free_shipping",
    "rating",
    "review_count",
    "recently_purchased",
]
DROP_COLS = ["page_url", "position", "source", "min_price_pln", "attributes"]
OUTLIER_THRESHOLD = 3.5  # modified z-score (Iglewicz & Hoaglin rule of thumb)


def load_snapshots(snapshot_dir: Path = SNAPSHOT_DIR) -> pd.DataFrame:
    files = sorted(snapshot_dir.glob("ceneo_*.csv"))
    if not files:
        raise FileNotFoundError(f"no snapshots in {snapshot_dir}; run src/scraper.py first")
    frames = [pd.read_csv(f, dtype={"product_id": str}) for f in files]
    df = pd.concat(frames, ignore_index=True)
    df["scraped_at"] = pd.to_datetime(df["scraped_at"], utc=True)
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _extract_attribute(attributes: pd.Series, key: str) -> pd.Series:
    pattern = re.compile(rf"(?:^|\|)\s*{key}:\s*([^|]+)")
    return attributes.fillna("").map(
        lambda s: (m.group(1).strip() if (m := pattern.search(s)) else None)
    )


def modified_zscore(values: pd.Series) -> pd.Series:
    """Robust z-score based on the median absolute deviation (MAD)."""
    median = values.median()
    mad = (values - median).abs().median()
    if mad == 0 or np.isnan(mad):
        return pd.Series(0.0, index=values.index)
    return 0.6745 * (values - median) / mad


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report: dict[str, object] = {"raw_rows": len(raw), "snapshots": raw["snapshot_id"].nunique()}
    df = raw.copy()

    # 1. duplicates: the same product listed on several facet pages of one snapshot.
    #    Keep the first occurrence; the plain category page is scraped first.
    before = len(df)
    df = df.sort_values(["snapshot_id", "category_slug", "page_url", "position"])
    df = df.drop_duplicates(subset=["snapshot_id", "product_id"], keep="first")
    report["duplicates_removed"] = before - len(df)

    # 2. rows without a price cannot be tracked.
    before = len(df)
    df = df[df["price_pln"].notna() & (df["price_pln"] > 0)]
    report["rows_without_price_dropped"] = before - len(df)

    # 3. missing values
    report["missing_before"] = df[NUMERIC_COLS + ["brand", "badge"]].isna().sum().to_dict()
    df["has_reviews"] = df["review_count"].notna() & (df["review_count"] > 0)
    df["review_count"] = df["review_count"].fillna(0).astype(int)
    # rating stays NaN when there are no reviews (0 would be a false signal)
    df.loc[~df["has_reviews"], "rating"] = np.nan
    df["shop_count"] = df["shop_count"].fillna(1).astype(int)
    df["offer_count_free_shipping"] = df["offer_count_free_shipping"].fillna(0).astype(int)
    df["recently_purchased"] = df["recently_purchased"].fillna(0).astype(int)
    df["has_badge"] = df["badge"].notna()
    df["badge"] = df["badge"].fillna("none")
    df["brand"] = df["brand"].fillna("Unknown").str.strip().str.title()

    # 4. parse the attribute string into tidy columns
    df["product_type"] = _extract_attribute(df["attributes"], "Rodzaj").fillna("Unknown")
    df["color"] = _extract_attribute(df["attributes"], "Kolor").fillna("Unknown")

    # 5. sanity checks on ranges
    bad_rating = df["rating"].notna() & ~df["rating"].between(0, 5)
    report["invalid_ratings_set_nan"] = int(bad_rating.sum())
    df.loc[bad_rating, "rating"] = np.nan

    # 6. outliers: flag (not drop) extreme prices within each category, on the log scale
    df["log_price"] = np.log(df["price_pln"])
    z = df.groupby("category")["log_price"].transform(modified_zscore)
    df["price_outlier"] = z.abs() > OUTLIER_THRESHOLD
    report["price_outliers_flagged"] = int(df["price_outlier"].sum())
    report["outlier_examples"] = (
        df.loc[df["price_outlier"], ["category", "product_name", "price_pln"]]
        .drop_duplicates("product_name")
        .sort_values("price_pln", ascending=False)
        .head(8)
        .to_dict("records")
    )

    df = df.drop(columns=DROP_COLS)
    df["product_name"] = df["product_name"].str.strip()
    df["category"] = df["category"].astype("category")
    df = df.sort_values(["scraped_at", "category", "product_id"]).reset_index(drop=True)

    report["clean_rows"] = len(df)
    report["unique_products"] = df["product_id"].nunique()
    report["missing_after"] = df.isna().sum()[lambda s: s > 0].to_dict()
    return df, report


def latest_per_product(observations: pd.DataFrame) -> pd.DataFrame:
    """One row per product from its most recent snapshot (cross-sectional table)."""
    idx = observations.groupby("product_id")["scraped_at"].idxmax()
    latest = observations.loc[idx].copy()
    n_obs = observations.groupby("product_id").size().rename("n_observations")
    first_price = (
        observations.sort_values("scraped_at").groupby("product_id")["price_pln"].first()
        .rename("first_price_pln")
    )
    latest = latest.merge(n_obs, on="product_id").merge(first_price, on="product_id")
    latest["price_change_pct_since_first"] = (
        (latest["price_pln"] - latest["first_price_pln"]) / latest["first_price_pln"] * 100
    ).round(2)
    return latest.reset_index(drop=True)


def write_report(report: dict, path: Path) -> None:
    lines = ["# Cleaning report", ""]
    for key, value in report.items():
        if isinstance(value, dict):
            lines.append(f"- **{key}**:")
            lines += [f"  - {k}: {v}" for k, v in value.items()]
        elif isinstance(value, list):
            lines.append(f"- **{key}**:")
            lines += [f"  - {r['category']}: {r['product_name']} — {r['price_pln']:.2f} PLN" for r in value]
        else:
            lines.append(f"- **{key}**: {value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    raw = load_snapshots()
    observations, report = clean(raw)
    latest = latest_per_product(observations)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    observations.to_csv(PROCESSED_DIR / "observations.csv", index=False)
    latest.to_csv(PROCESSED_DIR / "products_latest.csv", index=False)
    write_report(report, PROCESSED_DIR / "cleaning_report.md")

    print(f"snapshots: {report['snapshots']}, raw rows: {report['raw_rows']}")
    print(f"duplicates removed: {report['duplicates_removed']}, "
          f"no-price dropped: {report['rows_without_price_dropped']}")
    print(f"clean observations: {len(observations)}, unique products: {latest.shape[0]}")
    print(f"price outliers flagged: {report['price_outliers_flagged']}")
    print(f"-> {PROCESSED_DIR}")


if __name__ == "__main__":
    main()
