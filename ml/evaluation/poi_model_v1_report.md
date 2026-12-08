# Model 2 POI Ranking — Evaluation Report (`poi_ranker_hgb_v1`)

- **Date:** 2026-12-08
- **Selected model:** `HistGradientBoosting` (`poi_ranker_hgb_v1`, artifact size: `87.1 KB`)
- **Dataset:** `v1` (`4032` labeled rows across `28` contrasting personas and `8` curated cities)
- **Feature schema:** `FEATURE_SCHEMA_VERSION = 1` (`14` User × Curated POI interaction features, zero `poi_id` / city-slug shortcuts)
- **Artifact:** `ml/artifacts/poi_ranker_v1.joblib`

> **Disclosure:** All POI records are real curated Voyage places from Supabase (`VOY-18` / `D-05`), while traveler relevance labels come from `28` explicitly authored synthetic personas (`data_origin = synthetic_curated`, `24` tagged + `4` cold-start) because production per-POI ratings have not yet been collected.

## 1. Leave-One-Archetype-Out CV (`28` unseen personas, `112` city ranking queries)

| Model | NDCG@15 | Top-15 Overlap (of 15) | MAE | RMSE |
|---|---:|---:|---:|---:|
| curated_heuristic_v1 (baseline) | 0.9580 | 11.88 | 8.47 | 10.68 |
| RidgeCV | 0.9865 | 13.34 | 5.75 | 7.58 |
| RandomForest | 0.9818 | 13.12 | 5.68 | 7.54 |
| **HistGradientBoosting** | **0.9876** | **13.50** | 4.15 | 5.40 |

## 2. Unseen-City Generalization (`6` train cities → held-out `tokyo, interlaken`)

| Model | NDCG@15 | Top-15 Overlap (of 15) | MAE | RMSE |
|---|---:|---:|---:|---:|
| curated_heuristic_v1 (baseline) | 0.9572 | 11.96 | 8.30 | 10.45 |
| RidgeCV | 0.9853 | 13.33 | 5.49 | 7.18 |
| RandomForest | 0.9839 | 13.30 | 4.99 | 6.60 |
| **HistGradientBoosting** | **0.9872** | **13.52** | 3.69 | 4.72 |

## 3. Cold-Start Empty-`place_tags` Slice (`4` unseen personas with `place_tags = []`)

| Model | NDCG@15 | Top-15 Overlap (of 15) | MAE | RMSE |
|---|---:|---:|---:|---:|
| curated_heuristic_v1 (baseline) | 0.9662 | 11.81 | 7.14 | 8.90 |
| RidgeCV | 0.9833 | 12.81 | 12.66 | 14.21 |
| RandomForest | 0.9792 | 12.50 | 10.65 | 12.94 |
| **HistGradientBoosting** | **0.9847** | **13.12** | 6.72 | 8.28 |

## 4. Feature Importance (`HistGradientBoosting`)

| Feature | Importance | Interpretation |
|---|---:|---|
| `tag_group_match` | `6.357` | MAE impact (pts) |
| `interest_primary_align` | `3.750` | MAE impact (pts) |
| `tag_exact_hit` | `2.388` | MAE impact (pts) |
| `crowd_popularity_fit` | `2.194` | MAE impact (pts) |
| `tag_poi_precision` | `1.376` | MAE impact (pts) |
| `quality_rating_norm` | `1.001` | MAE impact (pts) |
| `hidden_gem_crowd_align` | `0.846` | MAE impact (pts) |
| `comfort_style_fit` | `0.746` | MAE impact (pts) |
| `interest_max_align` | `0.642` | MAE impact (pts) |
| `popularity_score` | `0.256` | MAE impact (pts) |
| `interest_cosine` | `0.233` | MAE impact (pts) |
| `metadata_completeness` | `0.128` | MAE impact (pts) |
| `tag_multi_match` | `0.040` | MAE impact (pts) |
| `tag_group_mismatch` | `0.002` | MAE impact (pts) |

## 5. Contrasting Traveler Sanity Checks on Real Curated POIs

### Quiet History & Specialty Coffee Explorer (Bucharest)

  1. **Tartelicious** (`cafe`, tags: `bakery_dessert`) — **87.6/100**
  2. **Cookie Beacon Brunch Floreasca** (`restaurant`, tags: `brunch, bakery_dessert`) — **87.1/100**
  3. **ROST CAFE** (`cafe`, tags: `specialty_coffee`) — **86.4/100**
  4. **Probably the Best Matcha by BULLSEYE** (`cafe`, tags: `specialty_coffee`) — **85.1/100**
  5. **Pepper's Coffee** (`cafe`, tags: `specialty_coffee`) — **85.1/100**
### Underground Techno & Street Food Night Owl (Bucharest)

  1. **Stadio Atrium** (`restaurant`, tags: `street_food`) — **85.1/100**
  2. **City Grill Covaci** (`restaurant`, tags: `street_food`) — **82.7/100**
  3. **El Dictador** (`nightlife`, tags: `electronic_clubs`) — **81.7/100**
  4. **Circus Pub** (`restaurant`, tags: `street_food`) — **81.7/100**
  5. **Hanu' Berarilor Casa Elena Lupescu** (`nightlife`, tags: `local_cuisine, craft_beer`) — **80.4/100**
### Alpine Hiker & Viewpoints Seeker (Interlaken — Unseen Eval City)

  1. **Oberberghorn** (`nature`, tags: `viewpoints, hiking`) — **77.8/100**
  2. **Roteflue** (`nature`, tags: `hiking`) — **76.2/100**
  3. **Gross-Schiffli** (`nature`, tags: `hiking`) — **76.2/100**
  4. **Rotenegg** (`nature`, tags: `hiking`) — **76.2/100**
  5. **Roriwanghorn** (`nature`, tags: `hiking`) — **76.2/100**
