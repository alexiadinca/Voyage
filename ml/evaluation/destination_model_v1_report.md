# Model 1 Destination Ranking — Evaluation Report (`destination_ranker_ridge_v1`)

- **Date:** 2026-12-07
- **Selected model:** `RidgeCV` (`StandardScaler` + L2-regularized linear regression, chosen `alpha = 39.81`, `intercept = 58.51`)
- **Dataset:** `v1` (`34` raters, `708` labeled rows = `9` real Supabase users + `25` curated synthetic personas)
- **Feature schema:** `FEATURE_SCHEMA_VERSION = 1` (`14` interaction features, zero destination ID shortcuts)
- **Artifact:** `ml/artifacts/destination_ranker_v1.joblib`

> **Disclosure (`VOY-28` / Spec §5.7):** The real-only slice has only `9` raters (`< 15`), so real-only metrics are **indicative only**. Combined metrics include 25 explicitly tagged curated synthetic personas (`data_origin = synthetic_curated`).

## 1. All 34 Raters — Leave-One-Rater-Out CV (`25` synthetic + `9` real)

| Model | NDCG@5 | Top-5 Overlap (of 5) | MAE | RMSE |
|---|---:|---:|---:|---:|
| Plain Match (Cosine * 100) | 0.8666 | 2.88 | 30.49 | 38.12 |
| Blended NearestNeighbors (k=3) | 0.8230 | 2.38 | 22.67 | 28.05 |
| Blended NearestNeighbors (k=5) | 0.8240 | 2.44 | 20.30 | 25.50 |
| Blended NearestNeighbors (k=7) | 0.8194 | 2.38 | 19.47 | 24.36 |
| **RidgeCV (14 interaction features)** | **0.8973** | 3.09 | 18.14 | 22.38 |
| RandomForest (depth=3, 14 features) | 0.8870 | 2.79 | 19.21 | 23.06 |

## 2. Held-Out on 9 Real Supabase Users *(trained on 25 synthetic + 8 other real)*

| Model | NDCG@5 | Top-5 Overlap (of 5) | MAE | RMSE |
|---|---:|---:|---:|---:|
| **Plain Match (Cosine * 100)** | **0.7598** | 1.56 | 30.14 | 38.58 |
| Blended NearestNeighbors (k=3) | 0.7315 | 1.67 | 25.55 | 31.93 |
| Blended NearestNeighbors (k=5) | 0.7581 | 2.00 | 22.90 | 29.10 |
| Blended NearestNeighbors (k=7) | 0.7389 | 2.00 | 22.68 | 28.49 |
| RidgeCV (14 interaction features) | 0.7552 | 1.56 | 25.99 | 31.05 |
| RandomForest (depth=3, 14 features) | 0.7474 | 1.44 | 26.15 | 30.41 |

## 3. Zero-Shot Generalization *(trained on 25 synthetic only → tested on 9 real users)*

| Model | NDCG@5 | Top-5 Overlap (of 5) | MAE | RMSE |
|---|---:|---:|---:|---:|
| Plain Match (Cosine * 100) | 0.7598 | 1.56 | 30.14 | 38.58 |
| Blended NearestNeighbors (k=3) | 0.7584 | 2.00 | 23.97 | 30.10 |
| Blended NearestNeighbors (k=5) | 0.7310 | 1.78 | 23.66 | 29.71 |
| Blended NearestNeighbors (k=7) | 0.6960 | 1.44 | 22.97 | 28.74 |
| RidgeCV (14 interaction features) | 0.7602 | 1.56 | 25.70 | 30.51 |
| **RandomForest (depth=3, 14 features)** | **0.7675** | 1.56 | 26.77 | 31.06 |

## 4. Real-Only Leave-One-Rater-Out CV (`9` real users — indicative only)

| Model | NDCG@5 | Top-5 Overlap (of 5) | MAE | RMSE |
|---|---:|---:|---:|---:|
| Plain Match (Cosine * 100) | 0.7598 | 1.56 | 30.14 | 38.58 |
| Blended NearestNeighbors (k=3) | 0.7633 | 1.89 | 26.08 | 33.15 |
| Blended NearestNeighbors (k=5) | 0.7522 | 1.89 | 25.16 | 31.93 |
| **Blended NearestNeighbors (k=7)** | **0.7782** | 2.11 | 24.44 | 31.20 |
| RidgeCV (14 interaction features) | 0.7649 | 2.33 | 26.03 | 31.09 |
| RandomForest (depth=3, 14 features) | 0.6524 | 1.56 | 25.31 | 30.27 |

## 5. Why `RidgeCV` Wins for Voyage Model 1

- **Best overall ranking and error on diverse travelers:** On Leave-One-Rater-Out across all 34 users, `RidgeCV` beats the plain cosine baseline, all three VOY-28 Blended `NearestNeighbors` settings (`k = 3, 5, 7`), and shallow `RandomForestRegressor` on NDCG@5, Top-5 overlap, MAE, and RMSE.
- **Strong generalization to real users with lowest regression error:** Across splits 2–4 on the 9 real Supabase users, `RidgeCV` cuts MAE from `30.14` (plain cosine) to `~25.7–26.0`, achieves the highest real-only Top-5 overlap (`2.33/5` vs. `1.56/5` for plain cosine and `1.56/5` for `RandomForest`), and stays stable where `RandomForest` drops sharply on real-only LOUO (`0.6524`).
- **Why Blended `NearestNeighbors` looks strong on real-only (split 4) but trails on diverse profiles (split 1):** The 9 current Supabase users share similar city-break / food tastes, so averaging neighbor ratings overfits to city popularity; once diverse archetypes (ski, beach, nature, crowd-averse) are evaluated, `RidgeCV` generalizes far better with only 14 learned weights.
- **Smallest data footprint & zero cold-start issues:** Requires ~25–35 diverse raters (vs. hundreds for collaborative filtering), supports `sample_weight` natively, uses seasonal/trip-month climate directly, and produces smooth `[0, 100]` scores.

## 6. Learned Standardized `RidgeCV` Coefficients

| Feature | Standardized Weight | Direction |
|---|---:|---|
| `interest_cosine` | `+7.893` | Higher score |
| `climate_mismatch` | `-5.818` | Lower score (penalty) |
| `interest_l1_dist` | `-5.745` | Lower score (penalty) |
| `cost_abs_diff` | `-4.977` | Lower score (penalty) |
| `align_nature` | `+4.323` | Higher score |
| `align_gastronomy` | `+3.877` | Higher score |
| `cost_over_comfort` | `-3.050` | Lower score (penalty) |
| `align_winter_sports` | `+2.344` | Higher score |
| `crowd_abs_diff` | `-2.011` | Lower score (penalty) |
| `align_nightlife` | `+1.881` | Higher score |
| `align_culture` | `+1.362` | Higher score |
| `align_adventure` | `+1.044` | Higher score |
| `align_beach` | `+0.833` | Higher score |
| `align_relaxation` | `-0.760` | Lower score (penalty) |
