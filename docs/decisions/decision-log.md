# Voyage – Decision Log

This log records approved architectural, product, and data baseline decisions for Voyage (see Section 23 of [Voyage_Technical_Specification_v1.0.md](../architecture/Voyage_Technical_Specification_v1.0.md)).

## Decision Register

| ID | Decision | Status | Date | Reference | Summary |
|---|---|---|---|---|---|
| D-01 | Final destination catalog | Confirmed | 2026-12-01 | VOY-60 (T03) | 35 confirmed destinations across 4 primary tourism categories ([final-destination-catalog.md](../architecture/final-destination-catalog.md)) |
| D-02 | Onboarding content | Confirmed | 2026-12-01 | VOY-15 (FR-06) | 30-question single-choice questionnaire (`travel_preferences_v1.json`) producing 8 independent interest scores and 6 categorical travel preferences |
| D-03 | ML supervision | Proposed | — | Spec §5.3, §23 | Team-curated profile–destination ratings |
| D-04 | Initial regression algorithm | Proposed | — | Spec §5.5, §23 | `RandomForestRegressor` |
| D-05 | POI sourcing | Proposed | — | Spec §6.1, §23 | OSM/Overpass offline import |
| D-06 | POI recommendation | Proposed | — | Spec §7.2, §23 | Deterministic scoring with diversity-aware Top 15 |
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

## D-02: Travel Preferences Onboarding Questionnaire (v1)

- **Status:** Confirmed
- **Date:** December 1, 2026
- **Jira Reference:** VOY-15 (VOY-54, VOY-55, VOY-56 · FR-06)
- **Supersedes:** Nine-question draft in Section 3.2 of `Voyage_Technical_Specification_v1.0.md`
- **Canonical Definition:** `backend/app/data/questionnaires/travel_preferences_v1.json`

### Decision

Adopt the versioned 30-question single-choice onboarding questionnaire (`questionnaire_version = 1`) as the canonical server-side definition for collecting persistent traveler preferences:

- **24 interleaved interest questions** measuring 8 independent travel interests (3 questions each): `culture`, `nature`, `adventure`, `relaxation`, `gastronomy`, `nightlife`, `beach`, and `winter_sports`.
- **6 categorical preference questions:** `travel_pace`, `climate_preference`, `comfort_preference`, `preferred_environment`, `crowd_tolerance`, and `planning_style`.
- **Server-side scoring:** Each interest score is the arithmetic mean of its 3 explicit option contributions (`0, 0.25, 0.50, 0.75, 1.00`), rounded `HALF_UP` to 4 decimal places in `[0, 1]` without normalizing across categories.
- **Persistence:** Atomic PostgreSQL transaction updating `public.user_profiles` (typed ML feature columns, `profile_revision`, `completed_at`, `onboarding_completed`) and replacing raw answers in `public.profile_answers`. Client-side direct updates to computed scores are blocked via RLS.

### Rationale

Adding `beach` and `winter_sports` aligns traveler preference features directly with the confirmed D-01 destination catalog (which includes 11 beach/seaside destinations and 4 mountain/ski resorts). Interleaving questions and stripping scoring metadata from `GET /api/v1/profile/questionnaire` reduces response bias and produces cleaner features for future destination ranking.
