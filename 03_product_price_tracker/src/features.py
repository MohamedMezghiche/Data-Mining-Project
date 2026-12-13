"""feature engineering for the cross-sectional product table.

Builds model-ready features from data/processed/products_latest.csv and
writes data/processed/features.csv. here we only do
deterministic transformations.

Run:  python src/features.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"

TOP_BRANDS = 20  # brands outside the top-N are grouped as "Other"

NUMERIC_FEATURES = ["popularity", "demand", "competition", "rating_filled"]
PROXY_FEATURES = ["free_shipping_share"]
BINARY_FEATURES = ["has_reviews", "has_badge"]
CATEGORICAL_FEATURES = ["category", "product_type", "brand_grouped"]
TARGET = "log_price"


def build_features(products: pd.DataFrame) -> pd.DataFrame:
    df = products.copy()

    # Count-like variables are heavy-tailed -> log1p compresses them.
    df["popularity"] = np.log1p(df["review_count"])
    df["demand"] = np.log1p(df["recently_purchased"])
    df["competition"] = np.log1p(df["shop_count"])
    df["free_shipping_share"] = (
        df["offer_count_free_shipping"] / df["shop_count"].clip(lower=1)
    ).clip(0, 1)

    # Rating is missing when there are no reviews; impute with the category
    # median and keep `has_reviews` so the model can tell imputed from real.
    df["rating_filled"] = df["rating"].fillna(
        df.groupby("category", observed=True)["rating"].transform("median")
    ).fillna(df["rating"].median())

    # Relative price position inside its category (used for interpretation, not as input).
    grp = df.groupby("category", observed=True)["log_price"]
    df["price_z_in_category"] = (df["log_price"] - grp.transform("mean")) / grp.transform("std")

    top = df["brand"].value_counts().head(TOP_BRANDS).index
    df["brand_grouped"] = df["brand"].where(df["brand"].isin(top), "Other")

    for col in BINARY_FEATURES:
        df[col] = df[col].astype(int)
    return df


def main() -> None:
    products = pd.read_csv(PROCESSED_DIR / "products_latest.csv", dtype={"product_id": str})
    features = build_features(products)
    out = PROCESSED_DIR / "features.csv"
    features.to_csv(out, index=False)
    print(f"{len(features)} products, {features.shape[1]} columns -> {out}")
    print("numeric:", NUMERIC_FEATURES, "| proxy (ablation only):", PROXY_FEATURES)
    print("binary:", BINARY_FEATURES)
    print("categorical:", CATEGORICAL_FEATURES,
          f"(brand kept top {TOP_BRANDS} of {products['brand'].nunique()})")


if __name__ == "__main__":
    main()
