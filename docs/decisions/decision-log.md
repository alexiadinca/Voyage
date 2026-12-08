# Voyage – Decision Log

This log records approved architectural, product, and data baseline decisions for Voyage (see Section 23 of [Voyage_Technical_Specification_v1.0.md](../architecture/Voyage_Technical_Specification_v1.0.md)).

## Decision Register

| ID | Decision | Status | Date | Reference | Summary |
|---|---|---|---|---|---|
| D-01 | Final destination catalog | Confirmed | 2026-12-01 | VOY-60 (T03) | 35 confirmed destinations across 4 primary tourism categories ([final-destination-catalog.md](../architecture/final-destination-catalog.md)) |
| D-02 | Onboarding content | Confirmed | 2026-12-07 | VOY-15, VOY-141 (FR-06) | 20-question single-choice questionnaire (`travel_preferences_v2.json`) producing 8 independent interest scores and 4 categorical travel preferences |
| D-03 | ML supervision | Confirmed | 2026-12-07 | VOY-27 (T05 · Spec §5.3–5.4) | Real Supabase ratings (`9` users, `172` rows) augmented with `25` hand-curated synthetic archetypes (`536` rows), explicitly tagged by `data_origin` |
| D-04 | Destination ranking algorithm | Confirmed | 2026-12-07 | VOY-28 (T06 · Spec §5.5–5.7) | `RidgeCV` (`StandardScaler` + L2 regression) on 14 engineered User × Destination interaction features (`destination_ranker_ridge_v1`) |
| D-05 | POI sourcing | Confirmed | 2026-12-06 | VOY-18 (Spec §6.1, §23) | Dual-source curated catalog (`<= 200` POIs/city): OSM+Wikidata sights + Google Maps food/nightlife, 29 canonical tags, hosted WebP photos |
| D-06 | POI recommendation | Confirmed | 2026-12-08 | VOY-21 (Spec §7.2, §23) | `HistGradientBoostingRegressor` (`poi_ranker_hgb_v1`) on 14 User × Curated POI features + diversity-aware Top 15 (`curated_heuristic_v1` fallback) |
| D-07 | Budget scope | Proposed | — | Spec §10.2–10.3, §23 | Accommodation, food, local transport and attractions; flights excluded |
| D-08 | Weather | Proposed | — | Spec §11, §23 | Open-Meteo forecast + historical climate characteristics |
| D-09 | Itinerary planning | Proposed | — | Spec §9, §23 | Deterministic, constraint-aware scheduler |
| D-10 | Database structure | Proposed | — | Spec §13, §23 | Relational schema described in Section 13 |
| D-11 | API structure | Proposed | — | Spec §14, §23 | Versioned REST endpoints under `/api/v1` |
| D-12 | Delivery scope | Proposed | — | Spec §16, §23 | P0/P1/P2 priorities in Section 16 |
| D-13 | Team allocation | Proposed | — | Spec §20, §23 | Final workstream owners and reviewers |

---

## D-01: Final Destination Catalog (35 Supported Destinations)

- **Status:** Confirmed
- **Date:** December 1, 2026
- **Jira Reference:** VOY-60 (T03 · FR-07, FR-08)
- **Supersedes:** Proposed catalog in Section 4.2 of `Voyage_Technical_Specification_v1.0.md`
- **Source Document:** [final-destination-catalog.md](../architecture/final-destination-catalog.md)

### Decision

Confirm the 35 supported PoC destinations grouped into four primary tourism categories so that destination discovery, ML dataset creation, database seeding, interactive maps, and POI ingestion share a single finalized baseline:

| Primary category | Count | Destinations |
|---|---:|---|
| City Break & Cultural Tourism | 17 | Paris, Rome, Barcelona, Madrid, Lisbon, Amsterdam, Prague, Vienna, Florence, Venice, Athens, Istanbul, Tokyo, New York City, Marrakech, Budapest, Bucharest |
| Beach & Seaside Tourism | 11 | Santorini, Palma de Mallorca, Zakynthos, Antalya, Dubai, Mamaia, Ibiza, Tenerife, Mykonos, Miami, Punta Cana |
| Mountain & Ski Tourism | 4 | Val Thorens, Cortina d'Ampezzo, Bansko, Poiana Brașov |
| Nature & Adventure Tourism | 3 | Interlaken, Bled, Tromsø |
| **Total** | **35** | Includes 3 Romanian destinations: **Bucharest**, **Mamaia**, and **Poiana Brașov** |

### Rationale & Delta from Section 4.2 Draft

The initial Section 4.2 proposal (24 European city-centric destinations and 6 other regions) leaned heavily toward Northern/Western European city breaks and did not adequately cover seaside, ski, nature/adventure, or local Romanian demonstration destinations.

- **Retained (17):** Paris, Rome, Barcelona, Madrid, Lisbon, Amsterdam, Prague, Vienna, Florence, Venice, Athens, Istanbul, Tokyo, New York City, Marrakech, Budapest, Dubai.
- **Removed (13):** Porto, Berlin, Munich, Kraków, Copenhagen, Stockholm, Oslo, Helsinki, Dublin, Edinburgh, Zürich, Kyoto, Bangkok.
- **Added (18):** Bucharest, Santorini, Palma de Mallorca, Zakynthos, Antalya, Mamaia, Ibiza, Tenerife, Mykonos, Miami, Punta Cana, Val Thorens, Cortina d'Ampezzo, Bansko, Poiana Brașov, Interlaken, Bled, Tromsø.
- **Beach & Seaside expansion:** Ibiza, Tenerife, Mykonos, Miami and Punta Cana extend the seaside offering beyond the Mediterranean and Black Sea to the Atlantic islands, the Aegean, North America and the Caribbean.

### Implementation Notes & Constraints

- Use the term `destination` rather than `city` across new documentation, APIs, and ML schemas, since the catalog includes cities, islands, and ski/seaside resorts.
- Primary categories describe the main tourism profile and do not restrict a destination to a single traveler interest score.
- Apply this exact 35-destination list across `supabase/seed.sql`, ML training/evaluation datasets, the destination selector, and the Overpass/OSM POI import pipeline.
- Define explicit geographic coverage (bounding boxes/areas), especially for islands (Santorini, Palma de Mallorca, Zakynthos, Ibiza, Tenerife, Mykonos) and mountain/beach resorts (Val Thorens, Cortina d'Ampezzo, Bansko, Poiana Brașov, Mamaia, Punta Cana), prior to POI collection.
- Account for seasonal suitability when modeling beach and winter sports destinations.
- While the destination list is finalized, stable database IDs/slugs, coordinates, IANA time zones, six interest scores, cost references, monthly climate records, geographic boundaries, POI coverage, and ML training data remain to be implemented and validated under T03 and downstream tasks.

---

## D-02: Travel Preferences Onboarding Questionnaire (v2)

- **Status:** Confirmed
- **Date:** December 7, 2026 (updated from v1 on December 1, 2026)
- **Jira Reference:** VOY-141, VOY-15 (VOY-54, VOY-55, VOY-56 · FR-06)
- **Supersedes:** 30-question `travel_preferences_v1.json` (and the nine-question draft in Section 3.2 of `Voyage_Technical_Specification_v1.0.md`)
- **Canonical Definition:** `backend/app/data/questionnaires/travel_preferences_v2.json`

### Decision

Adopt the versioned **20-question** single-choice onboarding questionnaire (`questionnaire_version = 2`) as the canonical server-side definition for collecting persistent traveler preferences:

- **16 interleaved interest questions** measuring 8 independent travel interests (2 questions each): `culture`, `nature`, `adventure`, `relaxation`, `gastronomy`, `nightlife`, `beach`, and `winter_sports`.
- **4 categorical preference questions:** `travel_pace`, `climate_preference`, `comfort_preference`, and `crowd_tolerance`.
- **Retired preferences:** `preferred_environment` and `planning_style` are removed from the questionnaire, database schema (`20261207140000_onboarding_questionnaire_v2_drop_removed_preferences.sql`), API contracts, ML training snapshots, and profile UI.
- **Server-side scoring:** Each interest score is the arithmetic mean of its 2 explicit option contributions (`0, 0.25, 0.50, 0.75, 1.00`), rounded `HALF_UP` to 4 decimal places in `[0, 1]` without normalizing across categories.
- **Backwards compatibility & persistence:** Existing profiles completed with `questionnaire_version = 1` remain completed and valid without forcing users to redo onboarding. Atomic PostgreSQL transactions continue updating `public.user_profiles` (`profile_revision`, `completed_at`, `onboarding_completed`) and replacing raw answers in `public.profile_answers` per questionnaire version, with client-side direct updates blocked via RLS.

### Rationale

User testing on the 30-question `v1` questionnaire showed unnecessary onboarding friction and fatigue without improving recommendation signal:

- Trimming each of the 8 interests from 3 questions to the 2 clearest, non-overlapping prompts cuts onboarding length by one-third while preserving full `[0, 1]` coverage for every interest used in destination ranking (including `beach` and `winter_sports` for the D-01 catalog).
- User testing flagged the `v1` coast/beach question (`Q04`: *"spending it swimming or sitting by the sea"*) as double-barreled; dropping `Q04` and retaining the two unambiguous beach prompts eliminates that confusion.
- Dropping `preferred_environment` (already captured by `nature` vs. `culture`/`nightlife` interest scores) and `planning_style` (unused in ranking and scheduling) leaves the 4 categorical preferences actively aligned with destination features (`crowding_index`, monthly climate, accommodation tiers) and itinerary pacing.
- Interleaving questions and stripping scoring metadata from `GET /api/v1/profile/questionnaire` continues to reduce response bias.

---

## D-05: Dual-Source Curated Points of Interest Catalog (OSM + Wikidata & Google Maps)

- **Status:** Confirmed
- **Date:** December 6, 2026
- **Jira Reference:** VOY-18 (VOY-63, VOY-64, VOY-65, VOY-66, VOY-70, VOY-137, VOY-138, VOY-139, VOY-140)
- **Supersedes:** OSM-only POI ingestion in the initial VOY-18 pipeline
- **Published Coverage Report:** `data/validation/poi_coverage_report.md`

### Decision

Populate `public.points_of_interest` with up to **200 curated places per destination** across all 35 confirmed destinations using two specialized lanes and a deterministic quota selector:

- **Sights lane (cap 85):** OpenStreetMap via Overpass (wiki-linked elements only) enriched with Wikidata sitelinks, P31 English type labels, and Wikimedia Commons P18 images; ranked by Wikipedia edition count with a 70/30 mainstream/hidden-gem split and a 35-per-category cap.
- **Food & nightlife lane (caps: 60 restaurants, 25 cafés, 30 nightlife):** Offline scrapes via `gosom/google-maps-scraper` filtered to `rating >= 4.0` and `review_count >= 50` (`>= 20` on small mountain/nature destinations), ranked by Bayesian quality score with `>= 3` places per canonical tag (where available) and a 70/30 mainstream/hidden-gem split.
- **Canonical tagging & images:** Every place is tagged strictly from the 29-tag set (`place_tags_v1.json`), and thumbnails are resized to `<= 640px` WebP (EXIF stripped) and hosted in the public Supabase Storage bucket `poi-images` with explicit image attribution.
- **Dropped `price_level` & no Google sights top-up:** Live scrapes across Romania, Italy, Spain, and Switzerland returned `< 0.3%` `price_range` coverage, so `price_level` was dropped via migration `20261204024000_drop_poi_price_level.sql`. Small destinations with `< 40` wiki-linked OSM sights remain OSM+Wikidata-only without backfilling from Google Maps.
- **Attribution:** `GET /api/v1/destinations/{slug}/pois` emits dynamic source attribution combining OpenStreetMap (ODbL) and Google Maps when both sources are present.

### Rationale

OSM+Wikidata delivers reliable, internationally recognized cultural and natural sights without commercial API fees, while Google Maps fills the coverage, review-signal, opening-hours, and photo gaps that made OSM-only food and nightlife listings unreliable for itinerary planning and Model 2 training. All 35 destinations are live and eligible for full planning (`5,825` curated POIs, `5,695` hosted WebP photos).

---

## D-03 & D-04: Destination Compatibility Dataset (`v1`) and `RidgeCV` Ranking Model

- **Status:** Confirmed
- **Date:** December 7, 2026
- **Jira Reference:** VOY-27 (`VOY-93`, `VOY-94`), VOY-28 (`VOY-95`, `VOY-96`, `VOY-97`) · FR-08
- **Supersedes:** Proposed `RandomForestRegressor` baseline in Section 5.5 of `Voyage_Technical_Specification_v1.0.md` and the interim Dec 5 `NearestNeighbors` draft in `VOY-28`
- **Artifacts:**
  - Datasets & note: `ml/data/real_destination_examples_v1.csv`, `ml/data/synthetic_destination_examples_v1.csv`, `ml/data/dataset_note_v1.md`
  - Shared features: `backend/app/ml/destination_features.py` (`FEATURE_SCHEMA_VERSION = 1`)
  - Training & evaluation: `ml/training/train_destination_model.py`, `ml/notebooks/model1_destination_ranking_evaluation.ipynb`, `ml/evaluation/destination_model_v1_report.md`
  - Versioned model artifact: `ml/artifacts/destination_ranker_v1.joblib` (`destination_ranker_ridge_v1`, ~3 KB)

### Decision

1. **Dataset (`D-03`):** Combine deduplicated, pseudonymized real user ratings exported from Supabase (`9` users, `172` labeled rows, `data_origin = real_supabase`) with `25` hand-curated synthetic traveler archetypes (`536` labeled rows, `200` seasonal rows, `data_origin = synthetic_curated`) into a `708`-row, `34`-rater offline dataset covering all `35` destinations both positively and negatively. Real and synthetic sources are kept in separate CSVs and disclosed explicitly in `ml/data/dataset_note_v1.md` and `ml/evaluation/destination_model_v1_report.md`.
2. **Algorithm (`D-04`):** Adopt `scikit-learn`'s `Pipeline(StandardScaler, RidgeCV)` trained with `sample_weight` (`1.0` for `top5`/`visit`, `0.5` for `wish`) on `14` engineered User × Destination interaction features (`align_<8 interests>`, `interest_cosine`, `interest_l1_dist`, `climate_mismatch`, `crowd_abs_diff`, `cost_over_comfort`, `cost_abs_diff`), with zero `destination_id` / slug shortcuts.

### Rationale & Evidence

With only `9` real raters currently in Supabase (`< 15`, mostly similar city-break / food / nightlife profiles), collaborative filtering cannot generalize and tree ensembles overfit (`RandomForest` drops to `NDCG@5 = 0.6524` on real-only LOUO). On Leave-One-Rater-Out evaluation across all `34` raters:

| Model | NDCG@5 | Top-5 Overlap | MAE | RMSE |
|---|---:|---:|---:|---:|
| Plain Match (`Cosine * 100`) | 0.8666 | 2.88 / 5 | 30.49 | 38.12 |
| Blended `NearestNeighbors` (best `k=5`) | 0.8240 | 2.44 / 5 | 20.30 | 25.50 |
| `RandomForestRegressor` (`depth=3`) | 0.8870 | 2.79 / 5 | 19.21 | 23.06 |
| **`RidgeCV` (14 interaction features)** | **0.8973** | **3.09 / 5** | **18.14** | **22.38** |

`RidgeCV` requires the fewest data points (~14 learned weights with L2 regularization), supports `sample_weight` and seasonal climate mismatch natively, generalizes cleanly to cold-start users, and produces smooth, interpretable, deterministic `[0, 100]` scores. As more real users rate destinations, `ml/data/export_real_examples.py` and `ml/training/train_destination_model.py` can be re-run to refresh `v2`.

---

## D-06: Personalized POI Ranking Dataset (`v1`) and `HistGradientBoostingRegressor` Model (Model 2)

- **Status:** Confirmed
- **Date:** December 8, 2026
- **Jira Reference:** VOY-21 (`FR-11`, `FR-13`)
- **Supersedes:** Fixed 50/20/15/15 rule-based POI weights in Section 7.2 of `Voyage_Technical_Specification_v1.0.md`
- **Artifacts:**
  - Curated POI snapshot & dataset: `ml/data/curated_poi_sample_v1.csv`, `ml/data/synthetic_poi_examples_v1.csv`, `ml/data/poi_dataset_note_v1.md`
  - Shared features: `backend/app/ml/poi_features.py` (`FEATURE_SCHEMA_VERSION = 1`)
  - Training & evaluation: `ml/training/train_poi_model.py`, `ml/notebooks/model2_poi_ranking_evaluation.ipynb`, `ml/evaluation/poi_model_v1_report.md`, `ml/evaluation/poi_model_v1_metrics.json`
  - Versioned model artifact: `ml/artifacts/poi_ranker_v1.joblib` (`poi_ranker_hgb_v1`, ~87 KB)

### Decision

1. **Dataset (`v1`):** Pair `1,365` real curated POIs exported from Supabase across `8` diverse destinations covering all `4` tourism categories (`bucharest`, `rome`, `paris`, `tokyo`, `palma-de-mallorca`, `santorini`, `interlaken`, `bansko`) with `28` contrasting synthetic traveler archetypes (`24` covering all `29/29` canonical `place_tags`, plus `4` cold-start empty-tag archetypes) into `4,032` labeled `(traveler, poi)` rows (`data_origin = synthetic_curated`), explicitly disclosed in `ml/data/poi_dataset_note_v1.md`.
2. **Algorithm (`poi_ranker_hgb_v1`):** Adopt `scikit-learn`'s regularized shallow `HistGradientBoostingRegressor` (`max_iter=150`, `max_depth=4`, `learning_rate=0.06`, `min_samples_leaf=20`, `l2_regularization=2.0`) trained on `14` leak-free User × Curated POI interaction features (`tag_exact_hit`, `tag_poi_precision`, `tag_multi_match`, `tag_group_match`, `tag_group_mismatch`, `interest_primary_align`, `interest_max_align`, `interest_cosine`, `popularity_score`, `crowd_popularity_fit`, `hidden_gem_crowd_align`, `comfort_style_fit`, `quality_rating_norm`, `metadata_completeness`), with zero `poi_id` / city-slug shortcuts and `curated_heuristic_v1` preserved as logged runtime fallback.

### Rationale & Evidence

Because curated Google Maps food/nightlife venues carry ratings (mean `4.67★`) while OSM/Wikidata sights have `NULL` ratings, `poi_features.py` centers Bayesian rating normalization at `4.65★ -> 0.50` (strictly neutral vs. OSM sights). Across all three offline generalization splits, `HistGradientBoostingRegressor` beats `curated_heuristic_v1`, `RidgeCV`, and `RandomForestRegressor` on every metric — especially on cold-start empty-`place_tags` profiles where non-linear tree splits learn the regime shift from tag overlap to questionnaire interest alignment:

| Split | `curated_heuristic_v1` (NDCG@15 / MAE) | `RidgeCV` (NDCG@15 / MAE) | `RandomForest` (NDCG@15 / MAE) | **`HistGradientBoosting` (NDCG@15 / MAE)** |
|---|---:|---:|---:|---:|
| Leave-One-Archetype-Out (`28` personas) | `0.9580` / `8.47` | `0.9865` / `5.75` | `0.9818` / `5.68` | **`0.9876` / `4.15`** |
| Unseen Cities (`tokyo`, `interlaken`) | `0.9572` / `8.30` | `0.9853` / `5.49` | `0.9839` / `4.99` | **`0.9872` / `3.69`** |
| Cold-Start Empty `place_tags` (`4` personas) | `0.9662` / `7.14` | `0.9833` / `12.66` | `0.9792` / `10.65` | **`0.9847` / `6.72`** |


