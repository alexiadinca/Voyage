# Destination Compatibility Dataset Note (`v1`)

- **Build date:** 2026-12-07
- **Dataset version:** `v1`
- **Label formula version:** `1` (`backend/app/services/destination_labels.py`)
- **Files:**
  - `ml/data/real_destination_examples_v1.csv` (`data_origin = real_supabase`, pseudonymized `user_id`, no emails or raw auth IDs)
  - `ml/data/synthetic_destination_examples_v1.csv` (`data_origin = synthetic_curated`, 25 hand-curated traveler archetypes across all 4 tourism categories)

## Summary Counts

| Slice | Raters | Labeled rows | Destinations | Seasonal rows | `top5` | `visit` | `wish` | Low labels (`<=30`) | Raters/dest (min–max) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Real Supabase (`real_supabase`) | 9 | 172 | 35/35 | 21 | 45 | 17 | 110 | 43 (25.0%) | 3–9 |
| Curated Synthetic (`synthetic_curated`) | 25 | 536 | 35/35 | 200 | 125 | 104 | 307 | 216 (40.3%) | 9–23 |
| **Combined (`v1`)** | 34 | 708 | 35/35 | 221 | 170 | 121 | 417 | 259 (36.6%) | 13–28 |

## Automated Quality Warnings (`VOY-94`)

**Real-only slice:**
- Fewer than 15 raters (9): evaluation metrics on this slice are indicative only.
- Combined slice: **no warnings** (all thresholds satisfied).

## Columns Consumed by Model 1 (`FEATURE_SCHEMA_VERSION = 1`)

Defined centrally in `backend/app/ml/destination_features.py` (no destination ID or slug shortcuts):

- **Raw inputs read:** 8 `user_*_score` + 8 `dest_*_score`, `user_climate_preference`, `user_comfort_preference`, `user_crowd_tolerance`, `dest_crowding_index`, `dest_indicative_daily_cost_eur`, `dest_year_avg_temp_c`, `season_avg_temp_c` (optional fallback to annual temp), target `label`, weight `sample_weight`.
- **Engineered features (14):** `align_culture`, `align_nature`, `align_adventure`, `align_relaxation`, `align_gastronomy`, `align_nightlife`, `align_beach`, `align_winter_sports`, `interest_cosine`, `interest_l1_dist`, `climate_mismatch`, `crowd_abs_diff`, `cost_over_comfort`, `cost_abs_diff`.

## Known Limitations & Provenance Disclosure (Spec §5.3–5.4)

- **Real-user sample size & skew:** The 9 real users in Supabase are mostly young city-break / food / nightlife travelers, so iconic cities score high and ski/mountain/nature destinations have fewer real ratings.
- **Curated synthetic augmentation:** The 25 synthetic personas are explicitly tagged (`data_origin = synthetic_curated`) and cover underrepresented niches (alpine ski, Arctic wilderness, crowd-averse slow travel, budget vs. premium, winter sun). They are **not** real tourist satisfaction data and are evaluated separately from the 9 real users in `ml/evaluation/`.
- **No trip budget in labels:** Labels reflect traveler taste and comfort tier; explicit EUR trip budget fit is computed separately at inference time (Spec §5.6).
- **Sparse real seasonality:** Only 21 of 172 real rows carry a `season` value (from the legacy `visited` flow); the 25 synthetic personas contribute 200 seasonal rows so climate alignment can be learned cleanly.
- **Fame bias on `want_to_go`:** Wishlist picks partially reflect destination fame; `sample_weight = 0.5` down-weights wish/dislike rows relative to `top5`/`visit` (`1.0`).

## Raters per Destination

| Destination | Real raters | Synthetic raters | Combined raters |
|---|---:|---:|---:|
| `amsterdam` | 6 | 11 | 17 |
| `antalya` | 8 | 12 | 20 |
| `athens` | 5 | 12 | 17 |
| `bansko` | 7 | 18 | 25 |
| `barcelona` | 9 | 19 | 28 |
| `bled` | 5 | 18 | 23 |
| `bucharest` | 4 | 18 | 22 |
| `budapest` | 5 | 15 | 20 |
| `cortina-dampezzo` | 3 | 17 | 20 |
| `dubai` | 7 | 21 | 28 |
| `florence` | 3 | 11 | 14 |
| `ibiza` | 7 | 17 | 24 |
| `interlaken` | 3 | 21 | 24 |
| `istanbul` | 3 | 11 | 14 |
| `lisbon` | 5 | 16 | 21 |
| `madrid` | 8 | 12 | 20 |
| `mamaia` | 4 | 14 | 18 |
| `marrakech` | 5 | 10 | 15 |
| `miami` | 6 | 19 | 25 |
| `mykonos` | 5 | 18 | 23 |
| `new-york-city` | 8 | 18 | 26 |
| `palma-de-mallorca` | 3 | 15 | 18 |
| `paris` | 6 | 10 | 16 |
| `poiana-brasov` | 4 | 19 | 23 |
| `prague` | 3 | 17 | 20 |
| `punta-cana` | 3 | 18 | 21 |
| `rome` | 3 | 10 | 13 |
| `santorini` | 3 | 15 | 18 |
| `tenerife` | 3 | 15 | 18 |
| `tokyo` | 7 | 9 | 16 |
| `tromso` | 4 | 23 | 27 |
| `val-thorens` | 4 | 18 | 22 |
| `venice` | 4 | 11 | 15 |
| `vienna` | 4 | 14 | 18 |
| `zakynthos` | 5 | 14 | 19 |
