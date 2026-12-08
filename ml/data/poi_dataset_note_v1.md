# Model 2 POI Compatibility Dataset Note (`v1`)

- **Build date:** 2026-12-08
- **Dataset version:** `v1`
- **Feature schema:** `FEATURE_SCHEMA_VERSION = 1` (`backend/app/ml/poi_features.py`)
- **Files:**
  - `ml/data/curated_poi_sample_v1.csv` — real curated POI snapshot (`1365` POIs across 8 diverse destinations from Supabase `public.points_of_interest`)
  - `ml/data/synthetic_poi_examples_v1.csv` (`data_origin = synthetic_curated`) — `4032` labeled `(traveler_archetype, curated_poi)` rows across `28` contrasting personas (`24` with 3–5 canonical `place_tags`, `4` cold-start with empty `place_tags`)

## Summary Counts

| Metric | Value |
|---|---:|
| Curated POIs in 8-city snapshot | 1365 |
| Distinct POIs evaluated in labeled examples | 1292 |
| Traveler archetypes (tagged + cold-start) | 28 (24 tagged + 4 cold-start) |
| Total labeled `(archetype, poi)` rows | 4032 |
| Canonical `place_tags` covered across personas | 29 / 29 |
| Low relevance labels (`<= 30`) | 523 (13.0%) |
| High relevance labels (`>= 70`) | 872 (21.6%) |
| Label mean / std | 53.92 / 19.20 |

## City Coverage Across All 4 Tourism Categories

| Destination | Snapshot POIs | Personas | Labeled rows | Evaluation role |
|---|---:|---:|---:|---|
| `bucharest` | 200 | 18 | 648 | Train / LOUO split |
| `rome` | 200 | 17 | 612 | Train / LOUO split |
| `paris` | 200 | 17 | 612 | Train / LOUO split |
| `tokyo` | 200 | 16 | 576 | Unseen-city eval split |
| `palma-de-mallorca` | 179 | 13 | 468 | Train / LOUO split |
| `santorini` | 140 | 12 | 432 | Train / LOUO split |
| `interlaken` | 130 | 11 | 396 | Unseen-city eval split |
| `bansko` | 116 | 8 | 288 | Train / LOUO split |

## Provenance & Limitations Disclosure

- **Real POI attributes, synthetic traveler labels:** All POI records (`category`, `interest_tags`, `popularity_score`, `is_hidden_gem`, `rating`, `review_count`, `opening_hours`, `image_url`, `admission_fee_status`) come directly from the live curated Voyage database (`VOY-18` / `D-05`). Because Voyage has not yet collected real per-POI user ratings in production, traveler relevance labels are generated from `28` explicitly authored contrasting personas (`data_origin = synthetic_curated`) with deterministic Gaussian rating noise (`sigma = 4.5`).
- **Source-neutral rating handling:** In the curated catalog, `rating` and `review_count` exist on Google Maps food/nightlife rows (`3,825 / 5,825`) and are `NULL` on OSM/Wikidata sights (`2,000 / 5,825`). Model 2 uses a neutral `0.5` quality baseline for missing ratings so museums and landmarks are never systematically penalized against restaurants.
- **Cold-start coverage:** `4` of the `28` personas have `place_tags = []` (`is_cold_start = True`, `sample_weight = 0.85`) to ensure Model 2 degrades gracefully onto the 8 onboarding `interest_scores` and `crowd_tolerance` when an existing user has not yet saved place tags.
- **Zero city/POI memorization:** Neither `poi_id`, `poi_name`, nor `destination_slug` enters `FEATURE_COLUMNS`. Unseen-city generalization is verified explicitly on held-out `tokyo, interlaken`.
