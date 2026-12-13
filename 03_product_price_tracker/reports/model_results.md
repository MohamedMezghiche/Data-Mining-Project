# Model results

Products used: 3049 (latest snapshot; 8 robust price outliers excluded from training).
Target: `log(price_pln)`. Evaluation: 5-fold cross-validation, shuffled, seed 42.

## Model comparison

| model             |   CV RMSE (log) |   CV MAE (log) |   CV R² |   CV R² std |   train R² |   CV MAE (PLN) |   median APE % |   overfit gap (train−CV R²) |
|:------------------|----------------:|---------------:|--------:|------------:|-----------:|---------------:|---------------:|----------------------------:|
| Baseline (mean)   |           1.589 |          1.24  |  -0.001 |       0.001 |      0     |        4241.98 |         80.165 |                       0.001 |
| Ridge regression  |           1.115 |          0.832 |   0.504 |       0.056 |      0.534 |        3070.74 |         57.654 |                       0.03  |
| Gradient boosting |           1.082 |          0.808 |   0.533 |       0.054 |      0.606 |        2938.94 |         56.814 |                       0.073 |

Selected model by CV RMSE: **Gradient boosting**.

### Leakage check

Adding `free_shipping_share` to gradient boosting lifts CV R² from 0.533 to **0.664**. The feature is a step function of price (shops grant free shipping above price thresholds), i.e. it encodes the target, so it is kept out of the model (see NOTES.md §4).

### Permutation importance (held-out 20 %)

|               |    ΔR² |
|:--------------|-------:|
| product_type  | 0.3885 |
| category      | 0.2006 |
| brand_grouped | 0.1255 |
| competition   | 0.0635 |
| demand        | 0.0329 |
| popularity    | 0.0072 |
| rating_filled | 0.0061 |
| has_reviews   | 0      |
| has_badge     | 0      |

### Error per category (out-of-fold predictions)

| category          |   n |   MAE_log |   median_APE_pct |    R2 |
|:------------------|----:|----------:|-----------------:|------:|
| guitar_amplifiers | 498 |     0.728 |           53.337 | 0.185 |
| guitars           | 606 |     0.573 |           45.051 | 0.511 |
| keyboards         | 482 |     0.772 |           53.45  | 0.642 |
| microphones       | 761 |     0.94  |           65.387 | 0.229 |
| percussion        | 702 |     0.946 |           62.065 | 0.543 |

### Largest price surprises

Residual = log(actual) − log(expected). Negative ⇒ cheaper than comparable products. The live, filtered version of this list is `reports/daily_report.md`.

**Most under-priced**

| category    | product_name                                       | brand      |   price_pln |   predicted_pln |   residual |
|:------------|:---------------------------------------------------|:-----------|------------:|----------------:|-----------:|
| percussion  | A-Star 15 Note kolorowy drewniany sopran diatonicz | Unknown    |      103.26 |        16793.7  |    -5.0915 |
| percussion  | Jeremi TW-20 tamburyno plastik dwurzędowe różowe   | Jeremi     |       28    |         3067.03 |    -4.6963 |
| percussion  | Jeremi TW-20 tamburyno plastik dwurzędowe zielone  | Jeremi     |       33    |         2772.75 |    -4.4311 |
| guitars     | Ibanez IBJS5                                       | Ibanez     |       21.84 |         1713.63 |    -4.3626 |
| percussion  | Wave Percussion TCCXY-P8C                          | Victory    |       45    |         3067.03 |    -4.2218 |
| microphones | MINI GŁOŚNIK C-105 , MP3, RADIO, AUX, SD           | Tech-Led   |       19.95 |         1320.38 |    -4.1924 |
| percussion  | Dzwonki diatoniczne, cymbałki + pałeczki + skrzynk | Kera Audio |       53.99 |         2772.75 |    -3.9388 |
| guitars     | Zestaw Narzędzi Do Gitary 25 Elementów Do Wymiany  | Unknown    |       51.29 |         2577.62 |    -3.9171 |
| percussion  | Cascha HH 2100 Wooden Glockenspiel                 | Cascha     |       69    |         3386.12 |    -3.8933 |
| keyboards   | Ambra PB-3 – ława do pianina                       | Ambra      |      399    |        19071.3  |    -3.867  |

**Most over-priced**

| category   | product_name                                       | brand   |   price_pln |   predicted_pln |   residual |
|:-----------|:---------------------------------------------------|:--------|------------:|----------------:|-----------:|
| percussion | Adams Chimes Symphonic Gen II 1,6 Oktawy Chrome    | Adams   |       37123 |          334.33 |     4.7099 |
| percussion | Adams Chimes Standard Gen II 1,5 Oktawy Chrome     | Adams   |       26157 |          276.07 |     4.5512 |
| percussion | Bergerault Marimba Signature 5 Oct. Honduraski     | Unknown |       95920 |         1280.6  |     4.3162 |
| percussion | Adams Timpani Dresdner Vintage 23" Traditional     | Adams   |       67833 |          967.22 |     4.2504 |
| percussion | Adams Timpani Philharmonic Light 32" Marinus Komst | Adams   |       65952 |          967.22 |     4.2223 |
| percussion | Adams Timpani Philharmonic Light 28" Marinus Komst | Adams   |       62602 |          967.22 |     4.1701 |
| percussion | Adams Timpani Philharmonic Light 26" Dresden Coppe | Adams   |       54800 |          967.22 |     4.037  |
| percussion | Adams Bęben Wielki Concert Vintage 32"x22"         | Adams   |       14989 |          276.07 |     3.9944 |
| percussion | Gretsch USACUSTOM                                  | Gretsch |       32290 |          629.95 |     3.9369 |
| percussion | Adams Timpani Dresdner Vintage 20" Traditional     | Adams   |       66015 |         1315.67 |     3.9155 |
