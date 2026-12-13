"""Modeling and evaluation: an "expected price" model.

Predicts log(price) of a product from its listing metadata (category, type,
brand, popularity, competition). The point is not to guess price tags: the
residual (actual − expected) says whether a listing is cheap or expensive
*relative to comparable products*. That score feeds the deal list in report.py.

Evaluation: 5-fold CV of gradient boosting against a mean baseline and a
linear model, held-out permutation importance, per-category error and a
target-leakage check.

Writes reports/model_results.md, data/processed/products_scored.csv and
figures 07-09 in reports/figures/.

Run:  python src/modeling.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402
from sklearn.compose import ColumnTransformer  # noqa: E402
from sklearn.dummy import DummyRegressor  # noqa: E402
from sklearn.ensemble import GradientBoostingRegressor  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.linear_model import Ridge  # noqa: E402
from sklearn.metrics import mean_absolute_error, r2_score  # noqa: E402
from sklearn.model_selection import (  # noqa: E402
    KFold,
    cross_val_predict,
    cross_validate,
    train_test_split,
)
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import OneHotEncoder, StandardScaler  # noqa: E402

from features import (  # noqa: E402
    BINARY_FEATURES,
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    PROXY_FEATURES,
    TARGET,
)

PROJECT_DIR = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
REPORTS_DIR = PROJECT_DIR / "reports"
FIG_DIR = REPORTS_DIR / "figures"
RANDOM_STATE = 42
CV = KFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
SCORED_COLUMNS = [
    "product_id", "product_name", "category", "product_type", "brand",
    "price_pln", "shop_count", "review_count", "recently_purchased",
    "predicted_pln", "residual",
]

sns.set_theme(style="whitegrid")


def make_pipeline(estimator, numeric: list[str] = NUMERIC_FEATURES) -> Pipeline:
    # Scaling / encoding live inside the pipeline so they are fitted on training folds only.
    prep = ColumnTransformer(
        [
            ("num", StandardScaler(), numeric),
            ("bin", "passthrough", BINARY_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=5), CATEGORICAL_FEATURES),
        ]
    )
    return Pipeline([("prep", prep), ("model", estimator)])


def gradient_boosting() -> GradientBoostingRegressor:
    return GradientBoostingRegressor(
        n_estimators=400, learning_rate=0.05, max_depth=3, subsample=0.8, random_state=RANDOM_STATE
    )


def candidate_models() -> dict[str, Pipeline]:
    return {
        "Baseline (mean)": make_pipeline(DummyRegressor(strategy="mean")),
        "Ridge regression": make_pipeline(Ridge(alpha=1.0)),
        "Gradient boosting": make_pipeline(gradient_boosting()),
    }


def evaluate_regressors(X: pd.DataFrame, y: pd.Series) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    scoring = {"rmse": "neg_root_mean_squared_error", "mae": "neg_mean_absolute_error", "r2": "r2"}
    rows, predictions = [], {}
    for name, pipe in candidate_models().items():
        res = cross_validate(pipe, X, y, cv=CV, scoring=scoring, return_train_score=True)
        pred = cross_val_predict(pipe, X, y, cv=CV)  # out-of-fold predictions
        predictions[name] = pred
        rows.append(
            {
                "model": name,
                "CV RMSE (log)": -res["test_rmse"].mean(),
                "CV MAE (log)": -res["test_mae"].mean(),
                "CV R²": res["test_r2"].mean(),
                "CV R² std": res["test_r2"].std(),
                "train R²": res["train_r2"].mean(),
                # back-transformed error in PLN, more intuitive for a reader
                "CV MAE (PLN)": mean_absolute_error(np.exp(y), np.exp(pred)),
                "median APE %": float(np.median(np.abs(np.exp(pred) - np.exp(y)) / np.exp(y)) * 100),
            }
        )
    table = pd.DataFrame(rows).set_index("model")
    table["overfit gap (train−CV R²)"] = table["train R²"] - table["CV R²"]
    return table, predictions


def leakage_check(X: pd.DataFrame, y: pd.Series) -> float:
    """CV R² of gradient boosting when the price-proxy feature is added back."""
    pipe = make_pipeline(gradient_boosting(), NUMERIC_FEATURES + PROXY_FEATURES)
    return float(cross_validate(pipe, X, y, cv=CV, scoring="r2")["test_score"].mean())


def feature_importance(name: str, X: pd.DataFrame, y: pd.Series) -> pd.Series:
    # Computed on a held-out split so an overfitted model cannot inflate the scores.
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=RANDOM_STATE)
    pipe = candidate_models()[name].fit(X_tr, y_tr)
    result = permutation_importance(pipe, X_te, y_te, n_repeats=10, random_state=RANDOM_STATE, n_jobs=-1)
    imp = pd.Series(result.importances_mean, index=X.columns).sort_values()
    fig, ax = plt.subplots(figsize=(8, 4))
    imp.plot.barh(ax=ax, color="tab:green")
    ax.set(title="Permutation importance on held-out 20% (drop in R² when shuffled)", xlabel="ΔR²")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "08_feature_importance.png", dpi=130)
    plt.close(fig)
    return imp.sort_values(ascending=False)


def per_category_error(df: pd.DataFrame, y: pd.Series, pred: np.ndarray) -> pd.DataFrame:
    tmp = pd.DataFrame({
        "category": df["category"],
        "abs_err_log": np.abs(y.values - pred),
        "ape_pct": np.abs(np.exp(pred) - df["price_pln"]) / df["price_pln"] * 100,
    })
    out = tmp.groupby("category").agg(n=("ape_pct", "size"), MAE_log=("abs_err_log", "mean"),
                                      median_APE_pct=("ape_pct", "median"))
    out["R2"] = [r2_score(y[df["category"] == c], pred[df["category"] == c]) for c in out.index]
    return out


def plot_model_comparison(table: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.5), sharey=True)
    table["CV R²"].plot.barh(ax=axes[0], xerr=table["CV R² std"], color="tab:blue")
    axes[0].set(title="Cross-validated R² (higher is better)", xlabel="R²", ylabel="")
    table["CV MAE (PLN)"].plot.barh(ax=axes[1], color="tab:orange")
    axes[1].set(title="Cross-validated MAE in PLN (lower is better)", xlabel="PLN", ylabel="")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "07_model_comparison.png", dpi=130)
    plt.close(fig)


def plot_residuals(df: pd.DataFrame, pred: np.ndarray, best_name: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].scatter(np.exp(pred), df["price_pln"], alpha=0.4, s=12)
    lim = [df["price_pln"].min() * 0.8, df["price_pln"].max() * 1.2]
    axes[0].plot(lim, lim, "k--", linewidth=1)
    axes[0].set(xscale="log", yscale="log", xlabel="expected price (PLN)", ylabel="actual price (PLN)",
                title=f"{best_name}: expected vs actual (out-of-fold predictions)")
    sns.boxplot(data=df.assign(residual=df[TARGET] - pred), x="category", y="residual", ax=axes[1])
    axes[1].axhline(0, color="black", linewidth=0.8)
    axes[1].set(title="Residuals (log actual − log expected) per category", ylabel="residual", xlabel="")
    axes[1].tick_params(axis="x", rotation=20)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "09_regression_residuals.png", dpi=130)
    plt.close(fig)


def write_report(table, best_name, leaky_r2, importance, per_category, surprises, n, n_excluded) -> None:
    gb_r2 = table.loc["Gradient boosting", "CV R²"]
    md = ["# Model results", ""]
    md.append(f"Products used: {n} (latest snapshot; {n_excluded} robust price outliers excluded from training).")
    md.append(f"Target: `log(price_pln)`. Evaluation: 5-fold cross-validation, shuffled, seed {RANDOM_STATE}.")
    md += ["", "## Model comparison", "", table.round(3).to_markdown(), ""]
    md.append(f"Selected model by CV RMSE: **{best_name}**.")
    md += ["", "### Leakage check", "",
           f"Adding `free_shipping_share` to gradient boosting lifts CV R² from {gb_r2:.3f} to **{leaky_r2:.3f}**. "
           "The feature is a step function of price (shops grant free shipping above price thresholds), "
           "i.e. it encodes the target, so it is kept out of the model (see NOTES.md §4).", ""]
    md += ["### Permutation importance (held-out 20 %)", "", importance.round(4).to_frame("ΔR²").to_markdown(), ""]
    md += ["### Error per category (out-of-fold predictions)", "", per_category.round(3).to_markdown(), ""]
    md += ["### Largest price surprises", "",
           "Residual = log(actual) − log(expected). Negative ⇒ cheaper than comparable products. "
           "The live, filtered version of this list is `reports/daily_report.md`.", "",
           "**Most under-priced**", "", surprises["under"].to_markdown(index=False), "",
           "**Most over-priced**", "", surprises["over"].to_markdown(index=False), ""]
    (REPORTS_DIR / "model_results.md").write_text("\n".join(md), encoding="utf-8")


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    data = pd.read_csv(PROCESSED_DIR / "features.csv", dtype={"product_id": str})
    df = data[~data["price_outlier"]].reset_index(drop=True)
    n_excluded = len(data) - len(df)

    # The proxy column is carried in X only for the leakage check; the main
    # pipelines select their columns by name and ignore it.
    feature_cols = NUMERIC_FEATURES + PROXY_FEATURES + BINARY_FEATURES + CATEGORICAL_FEATURES
    X, y = df[feature_cols], df[TARGET]

    table, predictions = evaluate_regressors(X, y)
    best_name = table["CV RMSE (log)"].idxmin()
    best_pred = predictions[best_name]
    leaky_r2 = leakage_check(X, y)
    importance = feature_importance(best_name, X.drop(columns=PROXY_FEATURES), y)
    per_category = per_category_error(df, y, best_pred)
    plot_model_comparison(table)
    plot_residuals(df, best_pred, best_name)

    scored = df.assign(predicted_pln=np.exp(best_pred).round(2), residual=(y.values - best_pred).round(4))
    scored[SCORED_COLUMNS].to_csv(PROCESSED_DIR / "products_scored.csv", index=False)
    show = ["category", "product_name", "brand", "price_pln", "predicted_pln", "residual"]
    surprises = {"under": scored.nsmallest(10, "residual")[show], "over": scored.nlargest(10, "residual")[show]}

    write_report(table, best_name, leaky_r2, importance, per_category, surprises, len(df), n_excluded)
    print(table.round(3).to_string())
    print(f"\nselected: {best_name}; leakage check R² with proxy: {leaky_r2:.3f}")
    print(importance.round(3).to_string())
    print(f"-> {REPORTS_DIR / 'model_results.md'}, {PROCESSED_DIR / 'products_scored.csv'}")


if __name__ == "__main__":
    main()
