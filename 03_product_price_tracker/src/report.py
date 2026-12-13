"""Operational report: what changed, and where the deals are.

Combines the tracking output (price changes over time) with the expected-price
model (modeling.py) into one Markdown page, reports/daily_report.md, meant to
be read after each snapshot. The model is not retrained here: expected prices
come from products_scored.csv, the *current* price from the latest snapshot.

Sections
1. Collection health        last run vs. previous runs
2. Since the last snapshot  drops and rises vs. the previous snapshot
3. Deals                    net price drops in the last N hours, with the
                            model's "expected price" alongside
4. Rises                    net price rises in the last N hours
5. Review list              current prices far below comparable products
6. Category overview        median price now vs. first snapshot

Run:  python src/report.py [--hours 24] [--top 15] [--min-shops 2]
"""

from __future__ import annotations

import argparse
from datetime import timedelta
from pathlib import Path

import pandas as pd

from tracking import detect_changes, load_observations

PROJECT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_DIR / "data" / "raw"
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
REPORTS_DIR = PROJECT_DIR / "reports"


def fmt_time(ts: pd.Timestamp) -> str:
    return f"{ts:%Y-%m-%d %H:%M} UTC"


def short(name: pd.Series, n: int = 50) -> pd.Series:
    return name.str.slice(0, n)


def collection_health() -> list[str]:
    log = pd.read_csv(RAW_DIR / "scrape_log.csv")
    last, prev = log.iloc[-1], log.iloc[:-1]
    lines = [f"- last run `{last['snapshot_id']}`: {last['rows']} rows, {last['unique_products']} products, "
             f"{last['requests']} requests, {last['duration_s']} s"]
    if len(prev):
        med = prev["rows"].median()
        ok = last["rows"] >= 0.8 * med
        lines.append(f"- previous runs: {len(prev)}, median {med:.0f} rows → "
                     + ("**OK**" if ok else "**⚠ row count dropped > 20 % — check cron.log / site layout**"))
    return lines


def since_last_snapshot(obs: pd.DataFrame, changes: pd.DataFrame, top: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    latest = obs["scraped_at"].max()
    recent = changes[changes["scraped_at"] == latest].assign(product=lambda d: short(d["product_name"]))
    cols = ["product", "category", "brand", "prev_price", "price_pln", "delta_pct"]
    drops = recent[recent["delta_pct"] < 0].nsmallest(top, "delta_pct")[cols]
    rises = recent[recent["delta_pct"] > 0].nlargest(top, "delta_pct")[cols]
    return drops, rises


def net_moves(obs: pd.DataFrame, hours: int) -> pd.DataFrame:
    """Net change per product between its first price in the window and its latest price."""
    latest = obs["scraped_at"].max()
    window = obs[obs["scraped_at"] >= latest - timedelta(hours=hours)].sort_values("scraped_at")
    grp = window.groupby("product_id")
    moves = grp.agg(product_name=("product_name", "last"), category=("category", "last"),
                    brand=("brand", "last"), start_price=("price_pln", "first"), price_pln=("price_pln", "last"),
                    lowest_in_window=("price_pln", "min"), shop_count=("shop_count", "last"),
                    n_changes=("price_pln", lambda s: int((s != s.shift()).sum() - 1)))
    moves["net_pct"] = ((moves["price_pln"] / moves["start_price"] - 1) * 100).round(2)
    return moves[moves["net_pct"] != 0]


def load_expected() -> pd.Series | None:
    path = PROCESSED_DIR / "products_scored.csv"
    if not path.exists():
        return None
    return pd.read_csv(path, dtype={"product_id": str}).set_index("product_id")["predicted_pln"]


def with_expected(df: pd.DataFrame, expected: pd.Series | None) -> pd.DataFrame:
    """Add the model's expected price and the % gap of the current price to it."""
    df = df.copy()
    df["expected_pln"] = expected.reindex(df.index) if expected is not None else float("nan")
    df["vs_expected_pct"] = ((df["price_pln"] / df["expected_pln"] - 1) * 100).round(1)
    return df


def deals(moves: pd.DataFrame, expected: pd.Series | None, top: int) -> pd.DataFrame:
    """Products whose price went down in the window, with the peer comparison alongside."""
    d = with_expected(moves[moves["net_pct"] < 0], expected)
    d["product"] = short(d["product_name"])
    d["at_window_low"] = d["price_pln"] <= d["lowest_in_window"]
    cols = ["product", "category", "brand", "start_price", "price_pln", "net_pct", "n_changes",
            "at_window_low", "expected_pln", "vs_expected_pct"]
    return d.nsmallest(top, "net_pct")[cols]


def rises(moves: pd.DataFrame, top: int) -> pd.DataFrame:
    r = moves[moves["net_pct"] > 0].assign(product=lambda d: short(d["product_name"]))
    return r.nlargest(top, "net_pct")[["product", "category", "brand", "start_price", "price_pln", "net_pct", "n_changes"]]


def far_from_peers(obs: pd.DataFrame, expected: pd.Series | None, min_shops: int, top: int) -> pd.DataFrame | None:
    """Current prices far below the model's expectation — a review list, not a deal list."""
    if expected is None:
        return None
    latest = obs[obs["scraped_at"] == obs["scraped_at"].max()].set_index("product_id")
    # Several shops + at least one review ⇒ a real market product rather than a one-off accessory.
    d = latest[(latest["shop_count"] >= min_shops) & (latest["review_count"] >= 1) & ~latest["price_outlier"]]
    d = with_expected(d, expected).dropna(subset=["expected_pln"])
    d["product"] = short(d["product_name"])
    cols = ["product", "category", "product_type", "brand", "price_pln", "expected_pln", "vs_expected_pct",
            "shop_count", "review_count"]
    return d.nsmallest(top, "vs_expected_pct")[cols]


def category_overview(obs: pd.DataFrame, moves: pd.DataFrame) -> pd.DataFrame:
    first, latest = obs["scraped_at"].min(), obs["scraped_at"].max()
    n_snap = obs["snapshot_id"].nunique()
    in_all = obs.groupby("product_id")["snapshot_id"].nunique().eq(n_snap)
    panel = obs[obs["product_id"].map(in_all)]
    now = panel[panel["scraped_at"] == latest].groupby("category", observed=True)["price_pln"]
    start = panel[panel["scraped_at"] == first].groupby("category", observed=True)["price_pln"].median()
    out = pd.DataFrame({"products": now.size(), "median_price_now": now.median()})
    out["median_change_since_start_pct"] = ((out["median_price_now"] / start - 1) * 100).round(2)
    mv = moves.groupby("category", observed=True)["net_pct"]
    out["moved_in_window"] = mv.size().reindex(out.index).fillna(0).astype(int)
    out["dropped_in_window"] = mv.apply(lambda s: int((s < 0).sum())).reindex(out.index).fillna(0).astype(int)
    return out


def md_table(df: pd.DataFrame, empty: str) -> str:
    return df.to_markdown(index=False, floatfmt=".2f") if len(df) else f"_{empty}_"


def build(hours: int, top: int, min_shops: int) -> str:
    obs = load_observations()
    changes = detect_changes(obs)
    moves = net_moves(obs, hours)
    expected = load_expected()
    latest = obs["scraped_at"].max()
    snapshots = obs["snapshot_id"].nunique()
    model_note = ("`expected_pln` = gradient-boosting estimate from category, type, brand, popularity and "
                  "competition (`model_results.md`); `vs_expected_pct` < 0 ⇒ cheaper than comparable products.")

    md = ["# Daily price report", "",
          f"Generated {fmt_time(pd.Timestamp.now(tz='UTC'))} · latest snapshot {fmt_time(latest)} · "
          f"{snapshots} snapshots since {fmt_time(obs['scraped_at'].min())} · "
          f"{obs['product_id'].nunique()} products tracked", ""]

    md += ["## 1. Collection health", "", *collection_health(), ""]

    md += ["## 2. Since the last snapshot", ""]
    if snapshots < 2:
        md += ["_Only one snapshot so far — nothing to compare yet._", ""]
    else:
        drops, ups = since_last_snapshot(obs, changes, top)
        prev_time = obs.loc[obs["scraped_at"] < latest, "scraped_at"].max()
        recent = changes[changes["scraped_at"] == latest]
        md += [f"Compared with {fmt_time(prev_time)}: **{len(recent)} price changes** "
               f"({(recent['delta_pct'] < 0).sum()} drops, {(recent['delta_pct'] > 0).sum()} rises).", "",
               "**Drops**", "", md_table(drops, "no drops"), "", "**Rises**", "", md_table(ups, "no rises"), ""]

    md += [f"## 3. Deals — price drops in the last {hours} h", "",
           f"{len(moves)} products changed price in the window "
           f"({(moves['net_pct'] < 0).sum()} net down, {(moves['net_pct'] > 0).sum()} net up). "
           f"`net_pct` compares the current price with the first price in the window; "
           f"`at_window_low` = current price is the lowest seen in the window. {model_note}", "",
           md_table(deals(moves, expected, top), "no drops in the window"), ""]

    md += [f"## 4. Rises in the last {hours} h", "", md_table(rises(moves, top), "no rises in the window"), ""]

    md += ["## 5. Far below comparable products (review list)", "",
           f"Current prices furthest below the model's expectation, limited to products with ≥ {min_shops} shops "
           f"and ≥ 1 review. With a median model error of ~55 %, entries here are usually **mis-categorised or "
           f"entry-level items** (e.g. a headphone amp typed as a guitar amplifier) rather than bargains — "
           f"useful as a data-quality check, to be confirmed by a human.", ""]
    review = far_from_peers(obs, expected, min_shops, top)
    md += [md_table(review, "nothing to show") if review is not None
           else "_`products_scored.csv` not found — run `src/modeling.py` first._", ""]

    md += ["## 6. Category overview (products present in every snapshot)", "",
           category_overview(obs, moves).reset_index().to_markdown(index=False, floatfmt=".2f"), ""]
    return "\n".join(md)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=int, default=24, help="window for net moves (default 24)")
    ap.add_argument("--top", type=int, default=15, help="rows per table (default 15)")
    ap.add_argument("--min-shops", type=int, default=2, help="minimum shops for the review list (default 2)")
    args = ap.parse_args()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out = REPORTS_DIR / "daily_report.md"
    out.write_text(build(args.hours, args.top, args.min_shops), encoding="utf-8")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
