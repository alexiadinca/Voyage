"""Generate the offline Model 2 POI compatibility dataset from curated city POIs.

By default, runs 100% offline using the committed 8-city curated POI snapshot
``ml/data/curated_poi_sample_v1.csv``. Pass ``--export-pois`` once to refresh the
snapshot directly from Supabase ``public.points_of_interest``.

Run from the repository root:

    python ml/data/generate_poi_examples.py --export-pois
    python ml/data/generate_poi_examples.py
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.destination_features import INTEREST_KEYS  # noqa: E402
from app.ml.poi_features import (  # noqa: E402
    BUDGET_PLACE_TAGS,
    CATEGORY_TO_TAG_GROUP,
    UPSCALE_PLACE_TAGS,
    compute_bayesian_quality_score,
    parse_tag_collection,
    poi_interest_profile,
)
from app.services.place_tags import load_place_tags  # noqa: E402

DATASET_VERSION = "v1"
RANDOM_SEED = 20261208

SAMPLE_CITIES: tuple[str, ...] = (
    "bucharest",
    "rome",
    "paris",
    "tokyo",
    "palma-de-mallorca",
    "santorini",
    "interlaken",
    "bansko",
)

# 2 cities held out specifically for unseen-city generalization evaluation.
UNSEEN_EVAL_CITIES: tuple[str, ...] = ("tokyo", "interlaken")

POI_SNAPSHOT_PATH = REPO_ROOT / "ml" / "data" / "curated_poi_sample_v1.csv"
SYNTHETIC_POI_CSV_PATH = REPO_ROOT / "ml" / "data" / "synthetic_poi_examples_v1.csv"
POI_DATASET_NOTE_PATH = REPO_ROOT / "ml" / "data" / "poi_dataset_note_v1.md"

POIS_PER_CITY_PER_PERSONA = 36


@dataclass(frozen=True)
class POIArchetype:
    """Synthetic traveler persona with explicit taste profile and canonical place tags."""

    user_id: str
    archetype_name: str
    culture: float
    nature: float
    adventure: float
    relaxation: float
    gastronomy: float
    nightlife: float
    beach: float
    winter_sports: float
    crowd_tolerance: str
    comfort_preference: str
    place_tags: tuple[str, ...]
    cities: tuple[str, ...]
    disliked_categories: tuple[str, ...] = ()
    is_cold_start: bool = False

    def interest_vector(self) -> np.ndarray:
        return np.array([float(getattr(self, k)) for k in INTEREST_KEYS], dtype=float)


# 28 contrasting archetypes: 24 tagged (covering all 29 canonical tags) + 4 cold-start (empty tags).
ARCHETYPES: tuple[POIArchetype, ...] = (
    POIArchetype(
        user_id="poi_syn_01_ancient_historian",
        archetype_name="Ancient history & heritage scholar",
        culture=1.0,
        nature=0.3,
        adventure=0.2,
        relaxation=0.5,
        gastronomy=0.65,
        nightlife=0.1,
        beach=0.15,
        winter_sports=0.0,
        crowd_tolerance="medium",
        comfort_preference="standard",
        place_tags=("history", "ancient_archaeology", "castles_palaces", "local_cuisine"),
        cities=("rome", "paris", "bucharest", "tokyo"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_02_quiet_art_coffee",
        archetype_name="Quiet art galleries & specialty coffee explorer",
        culture=0.95,
        nature=0.45,
        adventure=0.15,
        relaxation=0.80,
        gastronomy=0.85,
        nightlife=0.20,
        beach=0.20,
        winter_sports=0.0,
        crowd_tolerance="low",
        comfort_preference="standard",
        place_tags=(
            "art_galleries",
            "modern_art",
            "specialty_coffee",
            "bakery_dessert",
            "parks_gardens",
        ),
        cities=("paris", "bucharest", "tokyo", "interlaken"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_03_techno_streetfood",
        archetype_name="Underground techno & street food night owl",
        culture=0.45,
        nature=0.15,
        adventure=0.40,
        relaxation=0.25,
        gastronomy=0.75,
        nightlife=1.0,
        beach=0.30,
        winter_sports=0.0,
        crowd_tolerance="high",
        comfort_preference="economy",
        place_tags=("electronic_clubs", "cocktail_bars", "street_food", "street_art"),
        cities=("bucharest", "paris", "tokyo", "palma-de-mallorca"),
    ),
    POIArchetype(
        user_id="poi_syn_04_luxury_gastronome",
        archetype_name="Fine dining & rooftop wine connoisseur",
        culture=0.75,
        nature=0.30,
        adventure=0.15,
        relaxation=0.85,
        gastronomy=1.0,
        nightlife=0.70,
        beach=0.45,
        winter_sports=0.1,
        crowd_tolerance="medium",
        comfort_preference="premium",
        place_tags=("fine_dining", "wine_bars", "rooftop_views", "seafood", "art_galleries"),
        cities=("paris", "rome", "santorini", "tokyo"),
    ),
    POIArchetype(
        user_id="poi_syn_05_alpine_hiker",
        archetype_name="Alpine hiker & scenic viewpoints seeker",
        culture=0.30,
        nature=1.0,
        adventure=0.95,
        relaxation=0.45,
        gastronomy=0.55,
        nightlife=0.15,
        beach=0.20,
        winter_sports=0.85,
        crowd_tolerance="low",
        comfort_preference="economy",
        place_tags=("hiking", "viewpoints", "parks_gardens", "local_cuisine", "craft_beer"),
        cities=("interlaken", "bansko", "palma-de-mallorca", "santorini"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_06_coastal_watersports",
        archetype_name="Seaside water sports & fresh seafood traveler",
        culture=0.35,
        nature=0.75,
        adventure=0.90,
        relaxation=0.65,
        gastronomy=0.80,
        nightlife=0.55,
        beach=1.0,
        winter_sports=0.0,
        crowd_tolerance="medium",
        comfort_preference="standard",
        place_tags=("water_sports", "seafood", "viewpoints", "cocktail_bars", "rooftop_views"),
        cities=("palma-de-mallorca", "santorini", "rome", "interlaken"),
    ),
    POIArchetype(
        user_id="poi_syn_07_family_daytripper",
        archetype_name="Family explorer (zoos, science museums & parks)",
        culture=0.70,
        nature=0.75,
        adventure=0.55,
        relaxation=0.65,
        gastronomy=0.70,
        nightlife=0.0,
        beach=0.50,
        winter_sports=0.20,
        crowd_tolerance="medium",
        comfort_preference="standard",
        place_tags=(
            "zoos_theme_parks",
            "science_nature_museums",
            "parks_gardens",
            "bakery_dessert",
            "brunch",
        ),
        cities=("paris", "bucharest", "tokyo", "interlaken"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_08_vegan_wellness",
        archetype_name="Plant-based slow traveler & botanical gardens fan",
        culture=0.65,
        nature=0.85,
        adventure=0.30,
        relaxation=0.95,
        gastronomy=0.85,
        nightlife=0.15,
        beach=0.45,
        winter_sports=0.0,
        crowd_tolerance="low",
        comfort_preference="standard",
        place_tags=(
            "vegan_vegetarian",
            "specialty_coffee",
            "brunch",
            "parks_gardens",
            "viewpoints",
        ),
        cities=("bucharest", "paris", "palma-de-mallorca", "interlaken"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_09_mainstream_party",
        archetype_name="Mainstream clubber & lively rooftop socializer",
        culture=0.25,
        nature=0.15,
        adventure=0.35,
        relaxation=0.40,
        gastronomy=0.65,
        nightlife=1.0,
        beach=0.75,
        winter_sports=0.1,
        crowd_tolerance="high",
        comfort_preference="premium",
        place_tags=(
            "mainstream_clubs",
            "rooftop_views",
            "cocktail_bars",
            "brunch",
            "markets_shopping",
        ),
        cities=("palma-de-mallorca", "santorini", "bucharest", "paris"),
    ),
    POIArchetype(
        user_id="poi_syn_10_sacred_architecture",
        archetype_name="Religious heritage, castles & local traditions",
        culture=0.95,
        nature=0.45,
        adventure=0.20,
        relaxation=0.60,
        gastronomy=0.75,
        nightlife=0.10,
        beach=0.20,
        winter_sports=0.15,
        crowd_tolerance="low",
        comfort_preference="standard",
        place_tags=("religious_sites", "castles_palaces", "history", "local_cuisine"),
        cities=("rome", "bucharest", "bansko", "tokyo"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_11_craft_beer_live_music",
        archetype_name="Craft beer, indie live music & street art fan",
        culture=0.65,
        nature=0.30,
        adventure=0.40,
        relaxation=0.45,
        gastronomy=0.80,
        nightlife=0.90,
        beach=0.25,
        winter_sports=0.1,
        crowd_tolerance="medium",
        comfort_preference="economy",
        place_tags=("craft_beer", "live_music", "street_art", "street_food"),
        cities=("bucharest", "rome", "tokyo", "bansko"),
    ),
    POIArchetype(
        user_id="poi_syn_12_markets_and_foodies",
        archetype_name="Local markets, bakeries & authentic street foodie",
        culture=0.70,
        nature=0.30,
        adventure=0.30,
        relaxation=0.55,
        gastronomy=1.0,
        nightlife=0.35,
        beach=0.35,
        winter_sports=0.0,
        crowd_tolerance="high",
        comfort_preference="economy",
        place_tags=(
            "markets_shopping",
            "street_food",
            "local_cuisine",
            "bakery_dessert",
            "history",
        ),
        cities=("rome", "tokyo", "bucharest", "palma-de-mallorca"),
    ),
    POIArchetype(
        user_id="poi_syn_13_iconic_first_timer",
        archetype_name="Classic first-time city sightseer (loves top landmarks)",
        culture=0.90,
        nature=0.45,
        adventure=0.30,
        relaxation=0.50,
        gastronomy=0.75,
        nightlife=0.45,
        beach=0.30,
        winter_sports=0.0,
        crowd_tolerance="high",
        comfort_preference="standard",
        place_tags=(
            "history",
            "castles_palaces",
            "viewpoints",
            "local_cuisine",
            "markets_shopping",
        ),
        cities=("paris", "rome", "tokyo", "santorini"),
    ),
    POIArchetype(
        user_id="poi_syn_14_hidden_gem_wandering",
        archetype_name="Off-the-beaten-path hidden gem wanderer",
        culture=0.80,
        nature=0.70,
        adventure=0.55,
        relaxation=0.70,
        gastronomy=0.80,
        nightlife=0.40,
        beach=0.30,
        winter_sports=0.15,
        crowd_tolerance="low",
        comfort_preference="economy",
        place_tags=("street_art", "specialty_coffee", "wine_bars", "viewpoints", "history"),
        cities=("bucharest", "rome", "palma-de-mallorca", "interlaken"),
    ),
    POIArchetype(
        user_id="poi_syn_15_ski_apres_traveler",
        archetype_name="Mountain resort & cozy tavern après-ski traveler",
        culture=0.35,
        nature=0.80,
        adventure=0.85,
        relaxation=0.65,
        gastronomy=0.85,
        nightlife=0.65,
        beach=0.05,
        winter_sports=1.0,
        crowd_tolerance="medium",
        comfort_preference="standard",
        place_tags=("hiking", "viewpoints", "local_cuisine", "craft_beer", "live_music"),
        cities=("bansko", "interlaken", "bucharest", "paris"),
    ),
    POIArchetype(
        user_id="poi_syn_16_romantic_island_couple",
        archetype_name="Romantic sunset viewpoints, wine & seaside dining",
        culture=0.60,
        nature=0.65,
        adventure=0.25,
        relaxation=0.95,
        gastronomy=0.90,
        nightlife=0.55,
        beach=0.90,
        winter_sports=0.0,
        crowd_tolerance="low",
        comfort_preference="premium",
        place_tags=("viewpoints", "wine_bars", "seafood", "fine_dining", "rooftop_views"),
        cities=("santorini", "palma-de-mallorca", "rome", "paris"),
    ),
    POIArchetype(
        user_id="poi_syn_17_modern_design_lover",
        archetype_name="Modern art, design boutiques & specialty cafes",
        culture=0.90,
        nature=0.35,
        adventure=0.25,
        relaxation=0.65,
        gastronomy=0.80,
        nightlife=0.55,
        beach=0.20,
        winter_sports=0.0,
        crowd_tolerance="medium",
        comfort_preference="premium",
        place_tags=("modern_art", "markets_shopping", "specialty_coffee", "cocktail_bars"),
        cities=("tokyo", "paris", "bucharest", "rome"),
    ),
    POIArchetype(
        user_id="poi_syn_18_science_and_nature",
        archetype_name="Natural history, science museums & outdoor trails",
        culture=0.75,
        nature=0.95,
        adventure=0.75,
        relaxation=0.50,
        gastronomy=0.50,
        nightlife=0.10,
        beach=0.30,
        winter_sports=0.35,
        crowd_tolerance="low",
        comfort_preference="economy",
        place_tags=("science_nature_museums", "hiking", "parks_gardens", "street_food"),
        cities=("interlaken", "paris", "tokyo", "bansko"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_19_jazz_and_cocktails",
        archetype_name="Live music lounges, classic art & craft cocktails",
        culture=0.80,
        nature=0.25,
        adventure=0.20,
        relaxation=0.65,
        gastronomy=0.80,
        nightlife=0.85,
        beach=0.20,
        winter_sports=0.0,
        crowd_tolerance="medium",
        comfort_preference="premium",
        place_tags=("live_music", "cocktail_bars", "wine_bars", "art_galleries", "fine_dining"),
        cities=("paris", "rome", "bucharest", "tokyo"),
    ),
    POIArchetype(
        user_id="poi_syn_20_budget_backpacker",
        archetype_name="Budget backpacker (free sights, street food & pubs)",
        culture=0.70,
        nature=0.70,
        adventure=0.80,
        relaxation=0.35,
        gastronomy=0.75,
        nightlife=0.70,
        beach=0.55,
        winter_sports=0.20,
        crowd_tolerance="high",
        comfort_preference="economy",
        place_tags=("street_food", "street_art", "parks_gardens", "craft_beer", "viewpoints"),
        cities=("bucharest", "rome", "palma-de-mallorca", "bansko"),
    ),
    POIArchetype(
        user_id="poi_syn_21_archaeology_coastal",
        archetype_name="Mediterranean ruins, religious sites & seaside taverns",
        culture=0.90,
        nature=0.55,
        adventure=0.45,
        relaxation=0.70,
        gastronomy=0.85,
        nightlife=0.25,
        beach=0.80,
        winter_sports=0.0,
        crowd_tolerance="low",
        comfort_preference="standard",
        place_tags=("ancient_archaeology", "religious_sites", "seafood", "local_cuisine"),
        cities=("rome", "santorini", "palma-de-mallorca", "bucharest"),
        disliked_categories=("nightlife",),
    ),
    POIArchetype(
        user_id="poi_syn_22_brunch_pastry_shopper",
        archetype_name="Weekend brunch, patisseries, boutiques & galleries",
        culture=0.75,
        nature=0.35,
        adventure=0.15,
        relaxation=0.85,
        gastronomy=0.95,
        nightlife=0.45,
        beach=0.35,
        winter_sports=0.0,
        crowd_tolerance="high",
        comfort_preference="premium",
        place_tags=(
            "brunch",
            "bakery_dessert",
            "markets_shopping",
            "art_galleries",
            "rooftop_views",
        ),
        cities=("paris", "rome", "tokyo", "santorini"),
    ),
    POIArchetype(
        user_id="poi_syn_23_outdoor_thrill_seeker",
        archetype_name="Active adventure (water sports, hiking & theme parks)",
        culture=0.25,
        nature=0.85,
        adventure=1.0,
        relaxation=0.30,
        gastronomy=0.55,
        nightlife=0.50,
        beach=0.80,
        winter_sports=0.65,
        crowd_tolerance="high",
        comfort_preference="standard",
        place_tags=("water_sports", "hiking", "zoos_theme_parks", "street_food", "craft_beer"),
        cities=("interlaken", "palma-de-mallorca", "bansko", "tokyo"),
    ),
    POIArchetype(
        user_id="poi_syn_24_balanced_explorer",
        archetype_name="Balanced all-rounder mixing sights, coffee & evening bars",
        culture=0.75,
        nature=0.60,
        adventure=0.50,
        relaxation=0.65,
        gastronomy=0.80,
        nightlife=0.60,
        beach=0.50,
        winter_sports=0.20,
        crowd_tolerance="medium",
        comfort_preference="standard",
        place_tags=(
            "history",
            "specialty_coffee",
            "local_cuisine",
            "parks_gardens",
            "cocktail_bars",
        ),
        cities=("bucharest", "paris", "rome", "santorini"),
    ),
    # ---- 4 Cold-start archetypes with EMPTY place_tags (verifies graceful fallback) ----
    POIArchetype(
        user_id="poi_syn_25_cold_culture",
        archetype_name="Cold-start culture & gastronomy traveler (no place tags)",
        culture=0.95,
        nature=0.30,
        adventure=0.20,
        relaxation=0.55,
        gastronomy=0.90,
        nightlife=0.15,
        beach=0.20,
        winter_sports=0.0,
        crowd_tolerance="medium",
        comfort_preference="standard",
        place_tags=(),
        cities=("rome", "paris", "bucharest", "tokyo"),
        disliked_categories=("nightlife",),
        is_cold_start=True,
    ),
    POIArchetype(
        user_id="poi_syn_26_cold_nightlife",
        archetype_name="Cold-start nightlife & urban food traveler (no place tags)",
        culture=0.35,
        nature=0.15,
        adventure=0.35,
        relaxation=0.30,
        gastronomy=0.80,
        nightlife=1.0,
        beach=0.45,
        winter_sports=0.0,
        crowd_tolerance="high",
        comfort_preference="economy",
        place_tags=(),
        cities=("bucharest", "palma-de-mallorca", "tokyo", "santorini"),
        is_cold_start=True,
    ),
    POIArchetype(
        user_id="poi_syn_27_cold_nature",
        archetype_name="Cold-start nature & quiet outdoors traveler (no place tags)",
        culture=0.30,
        nature=1.0,
        adventure=0.90,
        relaxation=0.70,
        gastronomy=0.50,
        nightlife=0.10,
        beach=0.40,
        winter_sports=0.60,
        crowd_tolerance="low",
        comfort_preference="economy",
        place_tags=(),
        cities=("interlaken", "bansko", "palma-de-mallorca", "santorini"),
        disliked_categories=("nightlife",),
        is_cold_start=True,
    ),
    POIArchetype(
        user_id="poi_syn_28_cold_luxury_relax",
        archetype_name="Cold-start premium relaxation & dining traveler (no place tags)",
        culture=0.65,
        nature=0.55,
        adventure=0.15,
        relaxation=0.95,
        gastronomy=0.95,
        nightlife=0.50,
        beach=0.80,
        winter_sports=0.0,
        crowd_tolerance="low",
        comfort_preference="premium",
        place_tags=(),
        cities=("santorini", "paris", "rome", "interlaken"),
        is_cold_start=True,
    ),
)


def export_curated_poi_snapshot() -> pd.DataFrame:
    """Pull the 8-city curated POI snapshot from Supabase and persist to CSV."""
    from sqlalchemy import create_engine, text

    from app.core.config import settings

    engine = create_engine(settings.database_url)
    with engine.connect() as conn:
        rows = (
            conn.execute(
                text(
                    """
                SELECT
                    id::text AS poi_id,
                    destination_slug,
                    name,
                    category,
                    interest_tags,
                    popularity_score,
                    is_hidden_gem,
                    rating,
                    review_count,
                    admission_fee_status,
                    admission_cost_eur,
                    (opening_hours IS NOT NULL AND btrim(opening_hours) <> '') AS has_opening_hours,
                    (image_url IS NOT NULL AND btrim(image_url) <> '') AS has_image,
                    source
                FROM public.points_of_interest
                WHERE destination_slug = ANY(:cities)
                ORDER BY destination_slug ASC, popularity_score DESC NULLS LAST, name ASC
                """
                ),
                {"cities": list(SAMPLE_CITIES)},
            )
            .mappings()
            .all()
        )

    records: list[dict[str, Any]] = []
    for row in rows:
        tags = parse_tag_collection(row["interest_tags"])
        records.append(
            {
                "poi_id": str(row["poi_id"]),
                "destination_slug": str(row["destination_slug"]),
                "name": str(row["name"]),
                "category": str(row["category"]),
                "poi_interest_tags": "|".join(tags),
                "poi_popularity_score": (
                    round(float(row["popularity_score"]), 4)
                    if row["popularity_score"] is not None
                    else ""
                ),
                "poi_is_hidden_gem": bool(row["is_hidden_gem"]),
                "poi_rating": (round(float(row["rating"]), 2) if row["rating"] is not None else ""),
                "poi_review_count": (
                    int(row["review_count"]) if row["review_count"] is not None else ""
                ),
                "poi_admission_fee_status": str(row["admission_fee_status"] or "unknown"),
                "poi_admission_cost_eur": (
                    round(float(row["admission_cost_eur"]), 2)
                    if row["admission_cost_eur"] is not None
                    else ""
                ),
                "poi_has_opening_hours": bool(row["has_opening_hours"]),
                "poi_has_image": bool(row["has_image"]),
                "source": str(row["source"]),
            }
        )

    df = pd.DataFrame(records)
    POI_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(POI_SNAPSHOT_PATH, index=False)
    print(
        f"Exported {len(df)} curated POIs across "
        f"{df['destination_slug'].nunique()} cities -> {POI_SNAPSHOT_PATH}"
    )
    return df


def _simulate_persona_relevance(
    archetype: POIArchetype,
    poi: dict[str, Any],
    *,
    tag_group_map: dict[str, str],
    rng: np.random.Generator,
) -> float:
    """Independent domain-grounded persona relevance rubric (0–100) with realistic noise.

    Combines exact/group place-tag affinity, 8-interest alignment, crowd/hidden-gem taste,
    spending comfort style, quality, and persona-specific category dislikes.
    """
    poi_cat = str(poi["category"])
    poi_tags = parse_tag_collection(poi["poi_interest_tags"])
    user_tags = set(archetype.place_tags)
    poi_tag_set = set(poi_tags)

    pop_raw = poi["poi_popularity_score"]
    popularity = 0.5 if pd.isna(pop_raw) or pop_raw == "" else float(pop_raw)
    is_gem = bool(poi["poi_is_hidden_gem"])
    rating_raw = poi["poi_rating"]
    rating = None if pd.isna(rating_raw) or rating_raw == "" else float(rating_raw)
    reviews_raw = poi["poi_review_count"]
    reviews = None if pd.isna(reviews_raw) or reviews_raw == "" else int(float(reviews_raw))
    fee_status = str(poi["poi_admission_fee_status"] or "unknown")
    cost_raw = poi["poi_admission_cost_eur"]
    cost = None if pd.isna(cost_raw) or cost_raw == "" else float(cost_raw)
    has_hours = bool(poi["poi_has_opening_hours"])
    has_image = bool(poi["poi_has_image"])

    # 1. Underlying interest affinity (always active; dominant when cold-start).
    user_vec = archetype.interest_vector()
    poi_vec = poi_interest_profile(poi_cat, poi_tags)
    interest_align = float(np.dot(user_vec, poi_vec))

    # 2. Canonical place-tag affinity (when user has tags).
    if user_tags:
        exact_matches = len(user_tags & poi_tag_set)
        user_groups = {tag_group_map[t] for t in user_tags if t in tag_group_map}
        poi_groups = {tag_group_map[t] for t in poi_tag_set if t in tag_group_map}
        if not poi_groups and poi_cat in CATEGORY_TO_TAG_GROUP:
            poi_groups = {CATEGORY_TO_TAG_GROUP[poi_cat]}
        group_overlap = bool(user_groups & poi_groups)

        if exact_matches >= 2:
            tag_term = 32.0
        elif exact_matches == 1:
            precision_bonus = 4.0 if len(poi_tag_set) == 1 else 2.0
            tag_term = 23.0 + precision_bonus
        elif group_overlap:
            tag_term = 9.0
        else:
            tag_term = -10.0

        base_taste = 28.0 * interest_align + tag_term
    else:
        # Cold-start users rely heavily on 8-interest questionnaire alignment.
        base_taste = 54.0 * interest_align + 6.0

    # 3. Crowd tolerance x popularity / hidden-gem preference.
    if archetype.crowd_tolerance == "low":
        crowd_term = (
            (9.0 if is_gem else 0.0)
            + (1.0 - popularity) * 7.0
            - (5.0 if popularity >= 0.88 else 0.0)
        )
    elif archetype.crowd_tolerance == "high":
        crowd_term = popularity * 12.0 - (2.5 if is_gem else 0.0)
    else:
        crowd_term = (3.5 if is_gem else 0.0) + (1.0 - abs(popularity - 0.65)) * 8.0

    # 4. Spending comfort style.
    is_upscale = bool(poi_tag_set & UPSCALE_PLACE_TAGS) or (cost is not None and cost >= 25.0)
    is_budget = (
        fee_status == "free"
        or (cost is not None and cost == 0.0)
        or (bool(poi_tag_set & BUDGET_PLACE_TAGS) and not is_upscale)
    )
    comfort_term = 0.0
    if archetype.comfort_preference == "economy":
        if is_upscale:
            comfort_term = -8.0
        elif is_budget:
            comfort_term = 4.0
    elif archetype.comfort_preference == "premium":
        if is_upscale:
            comfort_term = 6.5
        elif is_budget:
            comfort_term = -2.0

    # 5. Source-neutral quality + metadata usability.
    quality_norm = compute_bayesian_quality_score(rating, reviews)
    quality_term = (
        (quality_norm - 0.5) * 10.0 + (2.0 if has_hours else 0.0) + (1.0 if has_image else 0.0)
    )

    # 6. Explicit persona dislike (e.g., family or scholar strongly dislikes nightclubs).
    dislike_penalty = -14.0 if poi_cat in archetype.disliked_categories else 0.0

    # 7. Realistic human preference noise.
    noise = float(rng.normal(0.0, 4.0))

    score = 14.0 + base_taste + crowd_term + comfort_term + quality_term + dislike_penalty + noise
    return round(max(0.0, min(100.0, score)), 2)


def _sample_city_pois_for_persona(
    city_df: pd.DataFrame,
    archetype: POIArchetype,
    rng: np.random.Generator,
    n_sample: int,
) -> pd.DataFrame:
    """Select a stratified, representative sample of city POIs per persona.

    Ensures every persona rates a realistic mix of exact-tag hits, same-group matches,
    mismatched categories, hidden gems, and mainstream highlights.
    """
    if len(city_df) <= n_sample:
        return city_df

    user_tags = set(archetype.place_tags)
    exact_mask = (
        city_df["poi_interest_tags"]
        .fillna("")
        .apply(lambda raw: bool(user_tags & set(parse_tag_collection(raw))))
    )
    exact_df = city_df[exact_mask]
    rest_df = city_df[~exact_mask]

    n_exact = min(len(exact_df), max(6, n_sample // 3)) if user_tags else 0
    picked_frames: list[pd.DataFrame] = []
    if n_exact > 0:
        picked_frames.append(
            exact_df.sample(n=n_exact, random_state=int(rng.integers(0, 1_000_000)))
        )

    remaining_needed = n_sample - sum(len(f) for f in picked_frames)
    if remaining_needed > 0 and len(rest_df) > 0:
        # Balance sights and food/nightlife in the remaining pool.
        sights_df = rest_df[
            rest_df["category"].isin(
                ["museum", "landmark", "park", "nature", "adventure", "entertainment"]
            )
        ]
        food_df = rest_df[rest_df["category"].isin(["restaurant", "cafe", "nightlife"])]
        n_sights = min(len(sights_df), remaining_needed // 2)
        n_food = min(len(food_df), remaining_needed - n_sights)
        if n_sights > 0:
            picked_frames.append(
                sights_df.sample(n=n_sights, random_state=int(rng.integers(0, 1_000_000)))
            )
        if n_food > 0:
            picked_frames.append(
                food_df.sample(n=n_food, random_state=int(rng.integers(0, 1_000_000)))
            )

        still_needed = n_sample - sum(len(f) for f in picked_frames)
        if still_needed > 0:
            already = set(pd.concat(picked_frames)["poi_id"]) if picked_frames else set()
            leftover = city_df[~city_df["poi_id"].isin(already)]
            if len(leftover) > 0:
                picked_frames.append(
                    leftover.sample(
                        n=min(len(leftover), still_needed),
                        random_state=int(rng.integers(0, 1_000_000)),
                    )
                )

    return pd.concat(picked_frames, ignore_index=True)


def generate_synthetic_poi_dataset(poi_df: pd.DataFrame) -> pd.DataFrame:
    """Generate the versioned synthetic POI compatibility training/evaluation CSV."""
    definition = load_place_tags()
    tag_group_map = {tag.id: tag.group for tag in definition.tags}
    rng = np.random.default_rng(RANDOM_SEED)

    rows: list[dict[str, Any]] = []
    for archetype in ARCHETYPES:
        for city in archetype.cities:
            city_pois = poi_df[poi_df["destination_slug"] == city]
            sampled = _sample_city_pois_for_persona(
                city_pois,
                archetype,
                rng,
                POIS_PER_CITY_PER_PERSONA,
            )
            for poi in sampled.to_dict(orient="records"):
                label = _simulate_persona_relevance(
                    archetype,
                    poi,
                    tag_group_map=tag_group_map,
                    rng=rng,
                )
                row: dict[str, Any] = {
                    "user_id": archetype.user_id,
                    "archetype_name": archetype.archetype_name,
                    "data_origin": "synthetic_curated",
                    "is_cold_start": archetype.is_cold_start,
                    "destination_slug": city,
                    "poi_id": poi["poi_id"],
                    "poi_name": poi["name"],
                    "user_crowd_tolerance": archetype.crowd_tolerance,
                    "user_comfort_preference": archetype.comfort_preference,
                    "user_place_tags": "|".join(archetype.place_tags),
                    "poi_category": poi["category"],
                    "poi_interest_tags": (
                        "" if pd.isna(poi["poi_interest_tags"]) else str(poi["poi_interest_tags"])
                    ),
                    "poi_popularity_score": poi["poi_popularity_score"],
                    "poi_is_hidden_gem": bool(poi["poi_is_hidden_gem"]),
                    "poi_rating": poi["poi_rating"],
                    "poi_review_count": poi["poi_review_count"],
                    "poi_admission_fee_status": poi["poi_admission_fee_status"],
                    "poi_admission_cost_eur": poi["poi_admission_cost_eur"],
                    "poi_has_opening_hours": bool(poi["poi_has_opening_hours"]),
                    "poi_has_image": bool(poi["poi_has_image"]),
                    "poi_source": poi["source"],
                    "label": label,
                    "sample_weight": 0.85 if archetype.is_cold_start else 1.0,
                }
                for key in INTEREST_KEYS:
                    row[f"user_{key}_score"] = getattr(archetype, key)
                rows.append(row)

    df = pd.DataFrame(rows)
    SYNTHETIC_POI_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(SYNTHETIC_POI_CSV_PATH, index=False)
    return df


def write_dataset_note(poi_df: pd.DataFrame, examples_df: pd.DataFrame) -> None:
    """Write ``ml/data/poi_dataset_note_v1.md`` documenting coverage and limitations."""
    build_date = datetime.now(UTC).strftime("%Y-%m-%d")
    n_users = examples_df["user_id"].nunique()
    n_tagged_users = examples_df[~examples_df["is_cold_start"]]["user_id"].nunique()
    n_cold_users = examples_df[examples_df["is_cold_start"]]["user_id"].nunique()
    n_rows = len(examples_df)
    n_pois_unique = examples_df["poi_id"].nunique()
    low_share = float((examples_df["label"] <= 30.0).mean()) * 100.0
    high_share = float((examples_df["label"] >= 70.0).mean()) * 100.0

    # Verify all 29 canonical tags appear across archetype user_place_tags.
    covered_user_tags: set[str] = set()
    for raw in examples_df["user_place_tags"].dropna().unique():
        covered_user_tags.update(parse_tag_collection(raw))

    city_lines = []
    for city in SAMPLE_CITIES:
        sub_pois = poi_df[poi_df["destination_slug"] == city]
        sub_ex = examples_df[examples_df["destination_slug"] == city]
        role = "Unseen-city eval split" if city in UNSEEN_EVAL_CITIES else "Train / LOUO split"
        city_lines.append(
            f"| `{city}` | {len(sub_pois)} | {sub_ex['user_id'].nunique()} | "
            f"{len(sub_ex)} | {role} |"
        )

    lines = [
        f"# Model 2 POI Compatibility Dataset Note (`{DATASET_VERSION}`)",
        "",
        f"- **Build date:** {build_date}",
        f"- **Dataset version:** `{DATASET_VERSION}`",
        "- **Feature schema:** `FEATURE_SCHEMA_VERSION = 1` (`backend/app/ml/poi_features.py`)",
        "- **Files:**",
        (
            f"  - `ml/data/curated_poi_sample_v1.csv` — real curated POI snapshot "
            f"(`{len(poi_df)}` POIs across {len(SAMPLE_CITIES)} diverse destinations from "
            "Supabase `public.points_of_interest`)"
        ),
        (
            f"  - `ml/data/synthetic_poi_examples_v1.csv` (`data_origin = synthetic_curated`) — "
            f"`{n_rows}` labeled `(traveler_archetype, curated_poi)` rows across `{n_users}` "
            f"contrasting personas (`{n_tagged_users}` with 3–5 canonical `place_tags`, "
            f"`{n_cold_users}` cold-start with empty `place_tags`)"
        ),
        "",
        "## Summary Counts",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Curated POIs in 8-city snapshot | {len(poi_df)} |",
        f"| Distinct POIs evaluated in labeled examples | {n_pois_unique} |",
        (
            f"| Traveler archetypes (tagged + cold-start) | "
            f"{n_users} ({n_tagged_users} tagged + {n_cold_users} cold-start) |"
        ),
        f"| Total labeled `(archetype, poi)` rows | {n_rows} |",
        f"| Canonical `place_tags` covered across personas | {len(covered_user_tags)} / 29 |",
        (
            f"| Low relevance labels (`<= 30`) | "
            f"{int((examples_df['label'] <= 30.0).sum())} ({low_share:.1f}%) |"
        ),
        (
            f"| High relevance labels (`>= 70`) | "
            f"{int((examples_df['label'] >= 70.0).sum())} ({high_share:.1f}%) |"
        ),
        (
            f"| Label mean / std | "
            f"{examples_df['label'].mean():.2f} / {examples_df['label'].std():.2f} |"
        ),
        "",
        "## City Coverage Across All 4 Tourism Categories",
        "",
        "| Destination | Snapshot POIs | Personas | Labeled rows | Evaluation role |",
        "|---|---:|---:|---:|---|",
        *city_lines,
        "",
        "## Provenance & Limitations Disclosure",
        "",
        (
            "- **Real POI attributes, synthetic traveler labels:** All POI records "
            "(`category`, `interest_tags`, `popularity_score`, `is_hidden_gem`, `rating`, "
            "`review_count`, `opening_hours`, `image_url`, `admission_fee_status`) come directly "
            "from the live curated Voyage database (`VOY-18` / `D-05`). Because Voyage has not "
            "yet collected real per-POI user ratings in production, traveler relevance labels "
            "are generated from `28` explicitly authored contrasting personas "
            "(`data_origin = synthetic_curated`) with deterministic Gaussian rating noise "
            "(`sigma = 4.0`)."
        ),
        (
            "- **Source-neutral rating handling:** In the curated catalog, `rating` and "
            "`review_count` exist on Google Maps food/nightlife rows (`3,825 / 5,825`, mean "
            "`4.67★`) and are `NULL` on OSM/Wikidata sights (`2,000 / 5,825`). Model 2 centers "
            "Bayesian rating normalization at `4.65★ -> 0.50` so museums and landmarks are "
            "never systematically penalized against restaurants."
        ),
        (
            "- **Cold-start coverage:** `4` of the `28` personas have `place_tags = []` "
            "(`is_cold_start = True`, `sample_weight = 0.85`) to ensure Model 2 degrades "
            "gracefully onto the 8 onboarding `interest_scores` and `crowd_tolerance` when an "
            "existing user has not yet saved place tags."
        ),
        (
            "- **Zero city/POI memorization:** Neither `poi_id`, `poi_name`, nor "
            "`destination_slug` enters `FEATURE_COLUMNS`. Unseen-city generalization is "
            f"verified explicitly on held-out `{', '.join(UNSEEN_EVAL_CITIES)}`."
        ),
        "",
    ]
    POI_DATASET_NOTE_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Model 2 offline POI ranking dataset.")
    parser.add_argument(
        "--export-pois",
        action="store_true",
        help="Refresh ml/data/curated_poi_sample_v1.csv from Supabase before generating examples.",
    )
    args = parser.parse_args()

    if args.export_pois or not POI_SNAPSHOT_PATH.is_file():
        poi_df = export_curated_poi_snapshot()
    else:
        poi_df = pd.read_csv(POI_SNAPSHOT_PATH, keep_default_na=True)

    examples_df = generate_synthetic_poi_dataset(poi_df)
    write_dataset_note(poi_df, examples_df)
    print(
        f"Generated {len(examples_df)} labeled POI examples across "
        f"{examples_df['user_id'].nunique()} personas and "
        f"{examples_df['destination_slug'].nunique()} cities -> {SYNTHETIC_POI_CSV_PATH}"
    )


if __name__ == "__main__":
    main()
