# Model results

Products used: 3252 (latest snapshot; 6 robust price outliers excluded from training).
Target: `log(price_pln)`. Evaluation: 5-fold cross-validation, shuffled, seed 42.

## Model comparison

| model             |   CV RMSE (log) |   CV MAE (log) |   CV R² |   CV R² std |   train R² |   CV MAE (PLN) |   median APE % |   overfit gap (train−CV R²) |
|:------------------|----------------:|---------------:|--------:|------------:|-----------:|---------------:|---------------:|----------------------------:|
| Baseline (mean)   |           1.59  |          1.239 |  -0.003 |       0.003 |      0     |        4456.61 |         79.826 |                       0.003 |
| Ridge regression  |           1.113 |          0.834 |   0.508 |       0.031 |      0.53  |        3211.67 |         57.787 |                       0.023 |
| Gradient boosting |           1.079 |          0.811 |   0.537 |       0.028 |      0.597 |        3050.14 |         57.854 |                       0.06  |

Selected model by CV RMSE: **Gradient boosting**.

### Leakage check

Adding `free_shipping_share` to gradient boosting lifts CV R² from 0.537 to **0.677**. The feature is a step function of price (shops grant free shipping above price thresholds), i.e. it encodes the target, so it is kept out of the model (see NOTES.md §4).

### Permutation importance (held-out 20 %)

|               |     ΔR² |
|:--------------|--------:|
| product_type  |  0.4884 |
| category      |  0.1965 |
| competition   |  0.1279 |
| brand_grouped |  0.1202 |
| popularity    |  0.0143 |
| rating_filled |  0.0069 |
| demand        |  0.0053 |
| has_reviews   |  0.0017 |
| has_badge     | -0.0002 |

### Error per category (out-of-fold predictions)

| category          |   n |   MAE_log |   median_APE_pct |    R2 |
|:------------------|----:|----------:|-----------------:|------:|
| guitar_amplifiers | 515 |     0.725 |           53.426 | 0.195 |
| guitars           | 650 |     0.607 |           47.762 | 0.451 |
| keyboards         | 533 |     0.784 |           55.332 | 0.629 |
| microphones       | 824 |     0.927 |           65.914 | 0.233 |
| percussion        | 730 |     0.943 |           65.358 | 0.564 |

### Largest price surprises

Residual = log(actual) − log(expected). Negative ⇒ cheaper than comparable products. The live, filtered version of this list is `reports/daily_report.md`.

**Most under-priced**

| category    | product_name                                       | brand    |   price_pln |   predicted_pln |   residual |
|:------------|:---------------------------------------------------|:---------|------------:|----------------:|-----------:|
| percussion  | Jeremi TW-20 tamburyno plastik dwurzędowe różowe   | Jeremi   |       28    |         3334.88 |    -4.78   |
| microphones | Mikrofon Bezprzewodowy Karaoke Głośnik Bluetooth 2 | Retoo    |       12.99 |         1219.34 |    -4.5419 |
| guitars     | Ibanez IBJS5                                       | Ibanez   |       21.84 |         1928.64 |    -4.4808 |
| keyboards   | Ambra PB-3 – ława do pianina                       | Ambra    |      399    |        29997.2  |    -4.3199 |
| percussion  | KUGO KGDCH8S - dzwonki chromatyczne                | Kugo     |       49    |         3334.88 |    -4.2204 |
| microphones | MINI GŁOŚNIK C-105 , MP3, RADIO, AUX, SD           | Tech-Led |       19.95 |         1197.03 |    -4.0944 |
| percussion  | Wave Percussion TCCXY-P8C                          | Victory  |       45    |         2372.07 |    -3.9649 |
| microphones | Mikrofon Bezprzewodowy Karaoke Bluetooth + Głośnik | Boya     |       18.99 |          804.11 |    -3.7458 |
| microphones | Stojak statyw biurkowy na mikrofon TS03 Vonyx      | Vonyx    |       29    |         1197.03 |    -3.7203 |
| percussion  | KUGO KGDCH8 - dzwonki chromatyczne                 | Kugo     |       59    |         2434.04 |    -3.7198 |

**Most over-priced**

| category    | product_name                                       | brand     |   price_pln |   predicted_pln |   residual |
|:------------|:---------------------------------------------------|:----------|------------:|----------------:|-----------:|
| percussion  | Bergerault Marimba Signature 5 Oct. Honduraski     | Unknown   |       95920 |          357.88 |     5.5911 |
| percussion  | Bergerault marimba Campus Basse 4,5 oct. composite | Unknown   |       41009 |          357.88 |     4.7414 |
| percussion  | Adams Chimes Symphonic Gen II 1,6 Oktawy Chrome    | Adams     |       37123 |          623.41 |     4.0868 |
| percussion  | Adams Timpani Dresdner Vintage 24" Traditional     | Adams     |       68279 |         1235.1  |     4.0124 |
| percussion  | Adams Timpani Dresdner Vintage 23" Traditional     | Adams     |       67833 |         1259.05 |     3.9867 |
| percussion  | Adams Timpani Philharmonic Light 32" Marinus Komst | Adams     |       65952 |         1235.1  |     3.9778 |
| percussion  | Adams Timpani Dresdner Vintage 20" Traditional     | Adams     |       66015 |         1259.05 |     3.9595 |
| percussion  | Adams Timpani Philharmonic Light 28" Marinus Komst | Adams     |       62602 |         1235.1  |     3.9256 |
| microphones | Neumann M49V set - Mikrofon lampowy, wielkomembran | Neumann   |       32590 |          719.49 |     3.8132 |
| microphones | Hollyland Solidcom M1 Pro 8B-SH                    | Hollyland |       37147 |          826.96 |     3.8049 |
