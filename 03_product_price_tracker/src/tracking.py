"""Price tracking: detect changes between snapshots and visualise trends.

Reads data/processed/observations.csv (output of cleaning.py) and writes
- reports/price_changes.csv     every detected price change (product, time, old, new, %)
- reports/tracking_summary.md   headline numbers per snapshot and biggest moves
- reports/figures/01-03*.png    category trend, share of changes, biggest moves

Run:  python src/tracking.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
REPORTS_DIR = PROJECT_DIR / "reports"
FIG_DIR = REPORTS_DIR / "figures"

sns.set_theme(style="whitegrid")


def load_observations() -> pd.DataFrame:
    df = pd.read_csv(PROCESSED_DIR / "observations.csv", dtype={"product_id": str})
    df["scraped_at"] = pd.to_datetime(df["scraped_at"], utc=True)
    return df.sort_values(["product_id", "scraped_at"])


def detect_changes(obs: pd.DataFrame) -> pd.DataFrame:
    """Consecutive-snapshot price deltas per product; keeps only real changes."""
    df = obs[["product_id", "product_name", "category", "brand", "scraped_at", "price_pln"]].copy()
    grp = df.groupby("product_id")
    df["prev_price"] = grp["price_pln"].shift(1)
    df["prev_time"] = grp["scraped_at"].shift(1)
    changes = df[df["prev_price"].notna() & (df["price_pln"] != df["prev_price"])].copy()
    changes["delta_pln"] = changes["price_pln"] - changes["prev_price"]
    changes["delta_pct"] = (changes["delta_pln"] / changes["prev_price"] * 100).round(2)
    changes["direction"] = np.where(changes["delta_pln"] < 0, "drop", "rise")
    return changes.sort_values("scraped_at")


def snapshot_summary(obs: pd.DataFrame, changes: pd.DataFrame) -> pd.DataFrame:
    per_snapshot = obs.groupby("snapshot_id").agg(
        time=("scraped_at", "first"),
        products=("product_id", "nunique"),
        median_price=("price_pln", "median"),
    )
    tracked = obs.groupby("snapshot_id")["product_id"].nunique()
    n_changes = changes.groupby(changes["scraped_at"].map(
        obs.drop_duplicates("snapshot_id").set_index("scraped_at")["snapshot_id"]
    )).size()
    per_snapshot["price_changes"] = n_changes.reindex(per_snapshot.index).fillna(0).astype(int)
    per_snapshot["changed_share_pct"] = (per_snapshot["price_changes"] / tracked * 100).round(2)
    return per_snapshot.reset_index()


def plot_category_trend(obs: pd.DataFrame) -> None:
    # Only products present in every snapshot, so the trend is not driven by composition changes.
    n_snap = obs["snapshot_id"].nunique()
    stable = obs.groupby("product_id")["snapshot_id"].nunique()
    panel = obs[obs["product_id"].isin(stable[stable == n_snap].index)]
    trend = panel.groupby(["category", "scraped_at"], observed=True)["price_pln"].median().reset_index()
    fig, ax = plt.subplots(figsize=(11, 5))
    sns.lineplot(data=trend, x="scraped_at", y="price_pln", hue="category", marker="o", ax=ax)
    ax.set_title(f"Median price per category over time (balanced panel, n={panel['product_id'].nunique()} products)")
    ax.set_ylabel("median lowest price (PLN)")
    ax.set_xlabel("snapshot time (UTC)")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1))
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "01_category_median_trend.png", dpi=130)
    plt.close(fig)


def plot_change_share(summary: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(summary["time"], summary["changed_share_pct"], width=0.03)
    ax.set_title("Share of tracked products whose price changed since the previous snapshot")
    ax.set_ylabel("% of products")
    ax.set_xlabel("snapshot time (UTC)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "02_change_share_per_snapshot.png", dpi=130)
    plt.close(fig)


def plot_biggest_moves(changes: pd.DataFrame, n: int = 10) -> None:
    if changes.empty:
        return
    # one move per product: its largest absolute % change
    biggest = changes.loc[changes.groupby("product_id")["delta_pct"].apply(lambda s: s.abs().idxmax())]
    top = pd.concat(
        [biggest[biggest["delta_pct"] < 0].nsmallest(n, "delta_pct"),
         biggest[biggest["delta_pct"] > 0].nlargest(n, "delta_pct")]
    )
    top = top.sort_values("delta_pct")
    top["label"] = top["product_name"].str.slice(0, 45) + "  (" + top["category"].astype(str) + ")"
    fig, ax = plt.subplots(figsize=(10, 0.4 * len(top) + 1.5))
    colors = np.where(top["delta_pct"] < 0, "tab:green", "tab:red")
    ax.barh(top["label"], top["delta_pct"], color=colors)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_title(f"Biggest price drops (green) and rises (red), top {n} each")
    ax.set_xlabel("% change between consecutive snapshots")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "03_biggest_price_moves.png", dpi=130)
    plt.close(fig)








def write_summary(summary: pd.DataFrame, changes: pd.DataFrame, obs: pd.DataFrame) -> None:
    lines = ["# Price tracking summary", ""]
    lines.append(f"- snapshots: {obs['snapshot_id'].nunique()} "
                 f"({obs['scraped_at'].min():%Y-%m-%d %H:%M} → {obs['scraped_at'].max():%Y-%m-%d %H:%M} UTC)")
    lines.append(f"- unique products tracked: {obs['product_id'].nunique()}")
    lines.append(f"- price changes detected: {len(changes)} "
                 f"({(changes['direction'] == 'drop').sum()} drops, {(changes['direction'] == 'rise').sum()} rises)")
    if not changes.empty:
        lines.append(f"- median |change|: {changes['delta_pct'].abs().median():.2f} %, "
                     f"largest drop: {changes['delta_pct'].min():.2f} %, largest rise: {changes['delta_pct'].max():.2f} %")
    lines += ["", "## Per snapshot", "", summary.to_markdown(index=False, floatfmt=".2f"), ""]
    if not changes.empty:
        cols = ["scraped_at", "category", "product_name", "prev_price", "price_pln", "delta_pct"]
        drops = changes[changes["delta_pct"] < 0].nsmallest(10, "delta_pct")
        rises = changes[changes["delta_pct"] > 0].nlargest(10, "delta_pct")
        lines += ["## Largest drops", "", drops[cols].to_markdown(index=False), ""]
        lines += ["## Largest rises", "", rises[cols].to_markdown(index=False), ""]
        by_cat = changes.groupby("category", observed=True).agg(
            changes=("delta_pct", "size"), mean_pct=("delta_pct", "mean"), drops=("direction", lambda s: (s == "drop").sum())
        )
        lines += ["## Changes per category", "", by_cat.to_markdown(floatfmt=".2f"), ""]
    (REPORTS_DIR / "tracking_summary.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    obs = load_observations()
    changes = detect_changes(obs)
    summary = snapshot_summary(obs, changes)

    changes.to_csv(REPORTS_DIR / "price_changes.csv", index=False)
    write_summary(summary, changes, obs)

    if obs["snapshot_id"].nunique() > 1:
        plot_category_trend(obs)
        plot_change_share(summary)
        plot_biggest_moves(changes)

    print(summary.to_string(index=False))
    print(f"\n{len(changes)} price changes -> {REPORTS_DIR / 'price_changes.csv'}")
    print(f"figures -> {FIG_DIR}")


if __name__ == "__main__":
    main()
