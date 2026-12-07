"""Generate 25 curated synthetic traveler personas for Model 1 (destination ranking).

Outputs a CSV matching the ``public.ml_destination_examples`` schema plus provenance columns
(``data_origin``, ``persona_slug``, ``persona_label``) so synthetic examples stay cleanly
separated from real user ratings in Supabase (Spec §5.3–5.4).

Run from the repository root:

    python ml/data/generate_synthetic_personas.py
"""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_DNS, uuid5

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.repositories.ml_example_repository import (  # noqa: E402
    EXAMPLE_COLUMNS,
    catalog_values,
    label_values,
)

SEED_PATH = REPO_ROOT / "data" / "seed" / "destinations_v1.json"
DEFAULT_OUTPUT_PATH = REPO_ROOT / "ml" / "data" / "synthetic_destination_examples_v1.csv"

VALID_V2_SCORES = frozenset(round(i * 0.125, 4) for i in range(9))
VALID_TRAVEL_PACE = frozenset({"relaxed", "balanced", "active"})
VALID_CLIMATE_PREF = frozenset({"cold", "cool", "mild", "warm", "no_preference"})
VALID_COMFORT_PREF = frozenset({"economy", "standard", "premium"})
VALID_CROWD_TOL = frozenset({"low", "medium", "high"})
VALID_SEASONS = frozenset({"spring", "summer", "autumn", "winter"})

OUTPUT_COLUMNS: tuple[str, ...] = (
    "data_origin",
    "persona_slug",
    "persona_label",
    *EXAMPLE_COLUMNS,
)


@dataclass(frozen=True)
class PersonaRating:
    """One curated destination rating for a synthetic persona."""

    slug: str
    answer: str
    stars: int | None = None
    season: str | None = None
    top_rank: int | None = None


@dataclass(frozen=True)
class SyntheticPersona:
    """One representative traveler archetype aligned to onboarding questionnaire v2."""

    slug: str
    label: str
    culture: float
    nature: float
    adventure: float
    relaxation: float
    gastronomy: float
    nightlife: float
    beach: float
    winter_sports: float
    travel_pace: str
    climate_preference: str
    comfort_preference: str
    crowd_tolerance: str
    # (slug, season_if_visited_else_None) for ordered Top 5 (ranks 1..5)
    top5: tuple[tuple[str, str | None], ...]
    # (slug, stars, season) for additional visited places
    visited: tuple[tuple[str, int, str], ...]
    # Additional liked destinations (want_to_go)
    liked: tuple[str, ...]
    # Mismatched destinations (not_for_me)
    disliked: tuple[str, ...]

    @property
    def user_id(self) -> str:
        return str(uuid5(NAMESPACE_DNS, f"voyage.synthetic.persona.v1.{self.slug}"))

    def ratings(self) -> list[PersonaRating]:
        items: list[PersonaRating] = []
        for rank, (slug, season) in enumerate(self.top5, start=1):
            if season is not None:
                items.append(
                    PersonaRating(
                        slug=slug, answer="visited", stars=5, season=season, top_rank=rank
                    )
                )
            else:
                items.append(PersonaRating(slug=slug, answer="want_to_go", top_rank=rank))
        for slug, stars, season in self.visited:
            items.append(PersonaRating(slug=slug, answer="visited", stars=stars, season=season))
        for slug in self.liked:
            items.append(PersonaRating(slug=slug, answer="want_to_go"))
        for slug in self.disliked:
            items.append(PersonaRating(slug=slug, answer="not_for_me"))
        return items


# 25 diverse traveler archetypes covering all 4 tourism categories, 8 interests,
# 5 climate preferences, 3 comfort tiers, 3 crowd tolerances, and 3 travel paces.
PERSONAS: tuple[SyntheticPersona, ...] = (
    # ---- Mountain & Ski (3) ------------------------------------------------
    SyntheticPersona(
        slug="alpine_ski_purist",
        label="Alpine Ski Purist",
        culture=0.125,
        nature=0.875,
        adventure=0.875,
        relaxation=0.5,
        gastronomy=0.5,
        nightlife=0.375,
        beach=0.0,
        winter_sports=1.0,
        travel_pace="active",
        climate_preference="cold",
        comfort_preference="premium",
        crowd_tolerance="medium",
        top5=(
            ("val-thorens", "winter"),
            ("cortina-dampezzo", "winter"),
            ("interlaken", "winter"),
            ("bansko", "winter"),
            ("poiana-brasov", None),
        ),
        visited=(
            ("tromso", 5, "winter"),
            ("bled", 4, "winter"),
            ("vienna", 3, "winter"),
            ("antalya", 2, "summer"),
        ),
        liked=("tenerife", "prague", "budapest", "bucharest"),
        disliked=(
            "punta-cana",
            "mamaia",
            "dubai",
            "miami",
            "ibiza",
            "mykonos",
            "barcelona",
            "palma-de-mallorca",
            "marrakech",
        ),
    ),
    SyntheticPersona(
        slug="budget_ski_apres_rider",
        label="Budget Ski & Apres-Ski Rider",
        culture=0.25,
        nature=0.625,
        adventure=0.875,
        relaxation=0.375,
        gastronomy=0.5,
        nightlife=0.875,
        beach=0.125,
        winter_sports=1.0,
        travel_pace="active",
        climate_preference="cold",
        comfort_preference="economy",
        crowd_tolerance="high",
        top5=(
            ("bansko", "winter"),
            ("poiana-brasov", "winter"),
            ("val-thorens", "winter"),
            ("prague", None),
            ("budapest", None),
        ),
        visited=(
            ("bucharest", 4, "winter"),
            ("interlaken", 4, "winter"),
            ("cortina-dampezzo", 4, "winter"),
            ("venice", 2, "summer"),
        ),
        liked=("tromso", "bled", "amsterdam", "barcelona", "madrid"),
        disliked=(
            "punta-cana",
            "santorini",
            "dubai",
            "mykonos",
            "miami",
            "florence",
            "new-york-city",
        ),
    ),
    SyntheticPersona(
        slug="cozy_winter_alps_spa",
        label="Cozy Winter Alps & Spa Lover",
        culture=0.5,
        nature=0.875,
        adventure=0.5,
        relaxation=0.875,
        gastronomy=0.75,
        nightlife=0.125,
        beach=0.0,
        winter_sports=0.75,
        travel_pace="relaxed",
        climate_preference="cold",
        comfort_preference="standard",
        crowd_tolerance="low",
        top5=(
            ("cortina-dampezzo", "winter"),
            ("poiana-brasov", "winter"),
            ("bled", "winter"),
            ("interlaken", None),
            ("vienna", "winter"),
        ),
        visited=(
            ("bansko", 4, "winter"),
            ("tromso", 4, "winter"),
            ("budapest", 4, "autumn"),
            ("ibiza", 1, "summer"),
        ),
        liked=("val-thorens", "prague", "florence", "bucharest"),
        disliked=(
            "mykonos",
            "miami",
            "dubai",
            "mamaia",
            "new-york-city",
            "punta-cana",
            "barcelona",
            "istanbul",
        ),
    ),
    # ---- Nature, Arctic & Outdoor Adventure (4) ----------------------------
    SyntheticPersona(
        slug="arctic_aurora_wilderness",
        label="Arctic Aurora & Wilderness Seeker",
        culture=0.375,
        nature=1.0,
        adventure=0.875,
        relaxation=0.5,
        gastronomy=0.375,
        nightlife=0.125,
        beach=0.0,
        winter_sports=0.625,
        travel_pace="active",
        climate_preference="cold",
        comfort_preference="standard",
        crowd_tolerance="low",
        top5=(
            ("tromso", "winter"),
            ("interlaken", "autumn"),
            ("bled", "spring"),
            ("cortina-dampezzo", None),
            ("val-thorens", None),
        ),
        visited=(
            ("poiana-brasov", 4, "winter"),
            ("bansko", 4, "autumn"),
            ("tenerife", 4, "spring"),
            ("dubai", 1, "summer"),
        ),
        liked=("vienna", "prague", "zakynthos", "bucharest"),
        disliked=(
            "miami",
            "ibiza",
            "mykonos",
            "mamaia",
            "punta-cana",
            "new-york-city",
            "athens",
            "istanbul",
        ),
    ),
    SyntheticPersona(
        slug="alpine_lake_hiker",
        label="Alpine Lake & Mountain Hiker",
        culture=0.375,
        nature=1.0,
        adventure=0.875,
        relaxation=0.75,
        gastronomy=0.5,
        nightlife=0.125,
        beach=0.25,
        winter_sports=0.375,
        travel_pace="active",
        climate_preference="cool",
        comfort_preference="standard",
        crowd_tolerance="low",
        top5=(
            ("bled", "summer"),
            ("interlaken", "summer"),
            ("tromso", "summer"),
            ("poiana-brasov", "autumn"),
            ("tenerife", None),
        ),
        visited=(
            ("cortina-dampezzo", 5, "summer"),
            ("bansko", 4, "summer"),
            ("zakynthos", 4, "spring"),
            ("new-york-city", 2, "summer"),
        ),
        liked=("palma-de-mallorca", "vienna", "val-thorens", "prague"),
        disliked=(
            "dubai",
            "miami",
            "ibiza",
            "mykonos",
            "mamaia",
            "amsterdam",
            "lisbon",
            "venice",
        ),
    ),
    SyntheticPersona(
        slug="volcanic_island_outdoors",
        label="Volcanic Island & Coastal Explorer",
        culture=0.375,
        nature=1.0,
        adventure=0.875,
        relaxation=0.625,
        gastronomy=0.625,
        nightlife=0.25,
        beach=0.75,
        winter_sports=0.0,
        travel_pace="active",
        climate_preference="mild",
        comfort_preference="standard",
        crowd_tolerance="low",
        top5=(
            ("tenerife", "spring"),
            ("zakynthos", "spring"),
            ("palma-de-mallorca", "autumn"),
            ("bled", "summer"),
            ("interlaken", None),
        ),
        visited=(
            ("antalya", 4, "spring"),
            ("lisbon", 4, "autumn"),
            ("punta-cana", 4, "winter"),
            ("paris", 3, "spring"),
            ("val-thorens", 2, "winter"),
        ),
        liked=("tromso", "poiana-brasov", "barcelona", "santorini", "marrakech"),
        disliked=(
            "dubai",
            "new-york-city",
            "mamaia",
            "mykonos",
            "venice",
            "bucharest",
            "madrid",
        ),
    ),
    SyntheticPersona(
        slug="budget_nature_trekker",
        label="Budget Nature & Mountain Trekker",
        culture=0.375,
        nature=1.0,
        adventure=0.875,
        relaxation=0.5,
        gastronomy=0.5,
        nightlife=0.25,
        beach=0.25,
        winter_sports=0.5,
        travel_pace="active",
        climate_preference="cool",
        comfort_preference="economy",
        crowd_tolerance="low",
        top5=(
            ("bansko", "summer"),
            ("poiana-brasov", "summer"),
            ("bled", "autumn"),
            ("tenerife", None),
            ("zakynthos", None),
        ),
        visited=(
            ("antalya", 4, "spring"),
            ("bucharest", 4, "spring"),
            ("marrakech", 4, "autumn"),
            ("santorini", 2, "summer"),
        ),
        liked=("tromso", "interlaken", "cortina-dampezzo", "prague", "budapest"),
        disliked=(
            "dubai",
            "miami",
            "mykonos",
            "new-york-city",
            "ibiza",
            "paris",
            "venice",
        ),
    ),
    # ---- Beach, Sun & Island Life (6) --------------------------------------
    SyntheticPersona(
        slug="caribbean_resort_relaxer",
        label="Caribbean All-Inclusive Beach Relaxer",
        culture=0.125,
        nature=0.5,
        adventure=0.25,
        relaxation=1.0,
        gastronomy=0.5,
        nightlife=0.375,
        beach=1.0,
        winter_sports=0.0,
        travel_pace="relaxed",
        climate_preference="warm",
        comfort_preference="standard",
        crowd_tolerance="medium",
        top5=(
            ("punta-cana", "winter"),
            ("antalya", "summer"),
            ("zakynthos", "summer"),
            ("palma-de-mallorca", None),
            ("tenerife", "winter"),
        ),
        visited=(
            ("santorini", 4, "summer"),
            ("dubai", 4, "winter"),
            ("mamaia", 4, "summer"),
            ("prague", 2, "winter"),
        ),
        liked=("miami", "mykonos", "ibiza", "barcelona"),
        disliked=(
            "val-thorens",
            "tromso",
            "cortina-dampezzo",
            "bansko",
            "amsterdam",
            "tokyo",
            "budapest",
            "new-york-city",
        ),
    ),
    SyntheticPersona(
        slug="luxury_sun_jetsetter",
        label="Luxury Sun & Beach Club Jetsetter",
        culture=0.25,
        nature=0.25,
        adventure=0.375,
        relaxation=0.875,
        gastronomy=0.75,
        nightlife=0.875,
        beach=1.0,
        winter_sports=0.0,
        travel_pace="relaxed",
        climate_preference="warm",
        comfort_preference="premium",
        crowd_tolerance="high",
        top5=(
            ("mykonos", "summer"),
            ("dubai", "winter"),
            ("miami", "winter"),
            ("ibiza", "summer"),
            ("santorini", None),
        ),
        visited=(
            ("punta-cana", 5, "winter"),
            ("palma-de-mallorca", 4, "summer"),
            ("barcelona", 4, "summer"),
            ("bansko", 1, "winter"),
        ),
        liked=("tenerife", "zakynthos", "antalya", "new-york-city", "paris"),
        disliked=(
            "val-thorens",
            "tromso",
            "poiana-brasov",
            "bled",
            "bucharest",
            "budapest",
            "istanbul",
            "interlaken",
        ),
    ),
    SyntheticPersona(
        slug="ibiza_beach_nightlife_partier",
        label="Beach Club & Nightlife Partier",
        culture=0.25,
        nature=0.25,
        adventure=0.375,
        relaxation=0.5,
        gastronomy=0.625,
        nightlife=1.0,
        beach=1.0,
        winter_sports=0.0,
        travel_pace="active",
        climate_preference="warm",
        comfort_preference="standard",
        crowd_tolerance="high",
        top5=(
            ("ibiza", "summer"),
            ("mykonos", "summer"),
            ("miami", "spring"),
            ("mamaia", "summer"),
            ("barcelona", None),
        ),
        visited=(
            ("dubai", 4, "winter"),
            ("palma-de-mallorca", 4, "summer"),
            ("amsterdam", 4, "summer"),
            ("vienna", 2, "winter"),
        ),
        liked=("zakynthos", "antalya", "lisbon", "madrid", "new-york-city"),
        disliked=(
            "bled",
            "tromso",
            "cortina-dampezzo",
            "poiana-brasov",
            "venice",
            "interlaken",
            "florence",
        ),
    ),
    SyntheticPersona(
        slug="budget_seaside_sun_seeker",
        label="Budget Seaside Sun-Seeker",
        culture=0.25,
        nature=0.5,
        adventure=0.375,
        relaxation=0.875,
        gastronomy=0.5,
        nightlife=0.625,
        beach=1.0,
        winter_sports=0.0,
        travel_pace="relaxed",
        climate_preference="warm",
        comfort_preference="economy",
        crowd_tolerance="medium",
        top5=(
            ("antalya", "summer"),
            ("mamaia", "summer"),
            ("zakynthos", "summer"),
            ("tenerife", None),
            ("punta-cana", None),
        ),
        visited=(
            ("palma-de-mallorca", 4, "summer"),
            ("athens", 4, "summer"),
            ("istanbul", 4, "summer"),
            ("interlaken", 2, "winter"),
        ),
        liked=("lisbon", "barcelona", "ibiza", "budapest", "bucharest"),
        disliked=(
            "val-thorens",
            "tromso",
            "cortina-dampezzo",
            "new-york-city",
            "dubai",
            "vienna",
            "poiana-brasov",
        ),
    ),
    SyntheticPersona(
        slug="aegean_sun_and_history",
        label="Mediterranean Sun, Sea & History Lover",
        culture=0.875,
        nature=0.5,
        adventure=0.375,
        relaxation=0.75,
        gastronomy=0.75,
        nightlife=0.5,
        beach=0.875,
        winter_sports=0.0,
        travel_pace="balanced",
        climate_preference="warm",
        comfort_preference="standard",
        crowd_tolerance="medium",
        top5=(
            ("santorini", "summer"),
            ("palma-de-mallorca", "summer"),
            ("athens", "spring"),
            ("barcelona", "autumn"),
            ("lisbon", None),
        ),
        visited=(
            ("antalya", 5, "summer"),
            ("zakynthos", 4, "summer"),
            ("rome", 4, "spring"),
            ("val-thorens", 1, "winter"),
        ),
        liked=("tenerife", "mykonos", "istanbul", "florence", "marrakech"),
        disliked=(
            "tromso",
            "bansko",
            "cortina-dampezzo",
            "poiana-brasov",
            "interlaken",
            "prague",
            "vienna",
        ),
    ),
    SyntheticPersona(
        slug="year_round_warmth_escapist",
        label="Winter-Sun & Year-Round Warmth Escapist",
        culture=0.375,
        nature=0.625,
        adventure=0.5,
        relaxation=0.875,
        gastronomy=0.625,
        nightlife=0.5,
        beach=0.875,
        winter_sports=0.0,
        travel_pace="relaxed",
        climate_preference="warm",
        comfort_preference="standard",
        crowd_tolerance="medium",
        top5=(
            ("tenerife", "winter"),
            ("punta-cana", "winter"),
            ("dubai", "winter"),
            ("miami", "winter"),
            ("antalya", None),
        ),
        visited=(
            ("marrakech", 4, "winter"),
            ("palma-de-mallorca", 4, "autumn"),
            ("zakynthos", 4, "summer"),
            ("tromso", 1, "winter"),
        ),
        liked=("santorini", "lisbon", "barcelona", "athens", "mykonos"),
        disliked=(
            "val-thorens",
            "cortina-dampezzo",
            "bansko",
            "poiana-brasov",
            "interlaken",
            "bled",
            "prague",
        ),
    ),
    # ---- Culture, Art, History & Gastronomy (6) ----------------------------
    SyntheticPersona(
        slug="renaissance_art_history_scholar",
        label="Renaissance Art & History Scholar",
        culture=1.0,
        nature=0.25,
        adventure=0.125,
        relaxation=0.5,
        gastronomy=0.875,
        nightlife=0.25,
        beach=0.0,
        winter_sports=0.0,
        travel_pace="balanced",
        climate_preference="mild",
        comfort_preference="standard",
        crowd_tolerance="medium",
        top5=(
            ("florence", "spring"),
            ("rome", "autumn"),
            ("paris", "spring"),
            ("vienna", "autumn"),
            ("venice", None),
        ),
        visited=(
            ("athens", 5, "spring"),
            ("istanbul", 5, "autumn"),
            ("madrid", 4, "spring"),
            ("punta-cana", 2, "winter"),
        ),
        liked=("prague", "tokyo", "lisbon", "barcelona", "amsterdam"),
        disliked=(
            "mamaia",
            "ibiza",
            "val-thorens",
            "dubai",
            "miami",
            "tenerife",
            "palma-de-mallorca",
        ),
    ),
    SyntheticPersona(
        slug="fine_dining_gastronomy_connoisseur",
        label="Fine Dining & Gastronomy Connoisseur",
        culture=0.875,
        nature=0.25,
        adventure=0.25,
        relaxation=0.625,
        gastronomy=1.0,
        nightlife=0.5,
        beach=0.125,
        winter_sports=0.0,
        travel_pace="relaxed",
        climate_preference="mild",
        comfort_preference="premium",
        crowd_tolerance="medium",
        top5=(
            ("tokyo", "autumn"),
            ("paris", "spring"),
            ("rome", "autumn"),
            ("florence", "spring"),
            ("madrid", None),
        ),
        visited=(
            ("barcelona", 5, "autumn"),
            ("istanbul", 5, "spring"),
            ("lisbon", 5, "spring"),
            ("mamaia", 2, "summer"),
        ),
        liked=("new-york-city", "athens", "marrakech", "santorini", "venice"),
        disliked=(
            "val-thorens",
            "bansko",
            "punta-cana",
            "tromso",
            "interlaken",
            "poiana-brasov",
            "bled",
        ),
    ),
    SyntheticPersona(
        slug="spice_bazaar_street_food_nomad",
        label="Street-Food & Cultural Bazaar Nomad",
        culture=0.875,
        nature=0.375,
        adventure=0.625,
        relaxation=0.375,
        gastronomy=1.0,
        nightlife=0.5,
        beach=0.125,
        winter_sports=0.0,
        travel_pace="active",
        climate_preference="warm",
        comfort_preference="economy",
        crowd_tolerance="medium",
        top5=(
            ("istanbul", "autumn"),
            ("marrakech", "spring"),
            ("athens", "autumn"),
            ("lisbon", "spring"),
            ("budapest", None),
        ),
        visited=(
            ("tokyo", 5, "spring"),
            ("bucharest", 4, "autumn"),
            ("antalya", 4, "spring"),
            ("interlaken", 2, "summer"),
        ),
        liked=("rome", "madrid", "barcelona", "prague", "florence"),
        disliked=(
            "val-thorens",
            "cortina-dampezzo",
            "tromso",
            "dubai",
            "miami",
            "mykonos",
            "punta-cana",
        ),
    ),
    SyntheticPersona(
        slug="romantic_europe_couple",
        label="Romantic European Heritage & Wine Couple",
        culture=0.875,
        nature=0.5,
        adventure=0.125,
        relaxation=0.875,
        gastronomy=0.875,
        nightlife=0.25,
        beach=0.375,
        winter_sports=0.0,
        travel_pace="relaxed",
        climate_preference="mild",
        comfort_preference="premium",
        crowd_tolerance="medium",
        top5=(
            ("venice", "spring"),
            ("santorini", "autumn"),
            ("paris", "spring"),
            ("florence", "autumn"),
            ("vienna", None),
        ),
        visited=(
            ("rome", 5, "spring"),
            ("palma-de-mallorca", 4, "spring"),
            ("bled", 4, "summer"),
            ("ibiza", 2, "summer"),
        ),
        liked=("lisbon", "prague", "barcelona", "tokyo", "budapest"),
        disliked=(
            "mamaia",
            "bansko",
            "val-thorens",
            "bucharest",
            "new-york-city",
            "miami",
            "tromso",
        ),
    ),
    SyntheticPersona(
        slug="central_eastern_budget_culture",
        label="Central & Eastern Europe Budget Culture Explorer",
        culture=0.875,
        nature=0.375,
        adventure=0.375,
        relaxation=0.5,
        gastronomy=0.625,
        nightlife=0.75,
        beach=0.0,
        winter_sports=0.125,
        travel_pace="balanced",
        climate_preference="cool",
        comfort_preference="economy",
        crowd_tolerance="medium",
        top5=(
            ("prague", "autumn"),
            ("budapest", "spring"),
            ("bucharest", "autumn"),
            ("istanbul", "spring"),
            ("athens", None),
        ),
        visited=(
            ("vienna", 4, "autumn"),
            ("marrakech", 4, "spring"),
            ("bansko", 3, "winter"),
            ("dubai", 2, "winter"),
        ),
        liked=("lisbon", "amsterdam", "madrid", "rome", "bled"),
        disliked=(
            "punta-cana",
            "mykonos",
            "miami",
            "val-thorens",
            "interlaken",
            "santorini",
            "new-york-city",
        ),
    ),
    SyntheticPersona(
        slug="quiet_architecture_museum_buff",
        label="Quiet Architecture & Museum Connoisseur",
        culture=1.0,
        nature=0.5,
        adventure=0.125,
        relaxation=0.75,
        gastronomy=0.625,
        nightlife=0.125,
        beach=0.0,
        winter_sports=0.125,
        travel_pace="relaxed",
        climate_preference="cool",
        comfort_preference="standard",
        crowd_tolerance="low",
        top5=(
            ("vienna", "autumn"),
            ("prague", "spring"),
            ("bucharest", "spring"),
            ("budapest", "autumn"),
            ("bled", None),
        ),
        visited=(
            ("florence", 4, "autumn"),
            ("madrid", 4, "autumn"),
            ("lisbon", 4, "spring"),
            ("ibiza", 1, "summer"),
            ("venice", 2, "summer"),
        ),
        liked=("amsterdam", "athens", "poiana-brasov", "tromso", "paris"),
        disliked=(
            "mykonos",
            "miami",
            "mamaia",
            "dubai",
            "punta-cana",
            "new-york-city",
            "santorini",
        ),
    ),
    # ---- Urban Energy, Nightlife & Mixed Hybrids (6) -----------------------
    SyntheticPersona(
        slug="megacity_nightlife_sprinter",
        label="Megacity Nightlife & Urban Sprinter",
        culture=0.75,
        nature=0.125,
        adventure=0.375,
        relaxation=0.25,
        gastronomy=0.875,
        nightlife=1.0,
        beach=0.125,
        winter_sports=0.0,
        travel_pace="active",
        climate_preference="no_preference",
        comfort_preference="premium",
        crowd_tolerance="high",
        top5=(
            ("new-york-city", "autumn"),
            ("tokyo", "spring"),
            ("madrid", "spring"),
            ("barcelona", "summer"),
            ("amsterdam", None),
        ),
        visited=(
            ("paris", 5, "autumn"),
            ("miami", 4, "winter"),
            ("dubai", 4, "winter"),
            ("bled", 2, "summer"),
        ),
        liked=("ibiza", "lisbon", "rome", "budapest", "bucharest"),
        disliked=(
            "tromso",
            "poiana-brasov",
            "cortina-dampezzo",
            "interlaken",
            "punta-cana",
            "tenerife",
            "palma-de-mallorca",
            "zakynthos",
            "bansko",
        ),
    ),
    SyntheticPersona(
        slug="budget_backpacker_city_party",
        label="Budget Backpacker & Nightlife Explorer",
        culture=0.625,
        nature=0.375,
        adventure=0.5,
        relaxation=0.25,
        gastronomy=0.625,
        nightlife=1.0,
        beach=0.25,
        winter_sports=0.125,
        travel_pace="active",
        climate_preference="no_preference",
        comfort_preference="economy",
        crowd_tolerance="high",
        top5=(
            ("bucharest", "summer"),
            ("budapest", "summer"),
            ("prague", "spring"),
            ("istanbul", "autumn"),
            ("athens", None),
        ),
        visited=(
            ("mamaia", 4, "summer"),
            ("bansko", 4, "winter"),
            ("lisbon", 5, "summer"),
            ("venice", 2, "summer"),
        ),
        liked=("barcelona", "madrid", "amsterdam", "marrakech", "ibiza"),
        disliked=(
            "interlaken",
            "cortina-dampezzo",
            "tromso",
            "santorini",
            "dubai",
            "new-york-city",
            "punta-cana",
        ),
    ),
    SyntheticPersona(
        slug="modern_luxury_skylines_sun",
        label="Modern Luxury Skylines & Warmth Traveler",
        culture=0.5,
        nature=0.25,
        adventure=0.375,
        relaxation=0.75,
        gastronomy=0.875,
        nightlife=0.875,
        beach=0.75,
        winter_sports=0.0,
        travel_pace="balanced",
        climate_preference="warm",
        comfort_preference="premium",
        crowd_tolerance="high",
        top5=(
            ("dubai", "winter"),
            ("miami", "winter"),
            ("new-york-city", "spring"),
            ("mykonos", "summer"),
            ("barcelona", None),
        ),
        visited=(
            ("tokyo", 5, "spring"),
            ("ibiza", 5, "summer"),
            ("santorini", 4, "summer"),
            ("bansko", 1, "winter"),
        ),
        liked=("paris", "punta-cana", "madrid", "palma-de-mallorca", "rome"),
        disliked=(
            "tromso",
            "poiana-brasov",
            "val-thorens",
            "bled",
            "bucharest",
            "interlaken",
            "prague",
        ),
    ),
    SyntheticPersona(
        slug="coastal_city_lifestyle_lover",
        label="Coastal City, Food & Sunset Lifestyle Lover",
        culture=0.75,
        nature=0.5,
        adventure=0.375,
        relaxation=0.625,
        gastronomy=0.875,
        nightlife=0.75,
        beach=0.75,
        winter_sports=0.0,
        travel_pace="balanced",
        climate_preference="mild",
        comfort_preference="standard",
        crowd_tolerance="medium",
        top5=(
            ("lisbon", "spring"),
            ("barcelona", "autumn"),
            ("palma-de-mallorca", "spring"),
            ("athens", "autumn"),
            ("madrid", None),
        ),
        visited=(
            ("rome", 5, "spring"),
            ("tenerife", 4, "winter"),
            ("antalya", 4, "autumn"),
            ("val-thorens", 2, "winter"),
        ),
        liked=("santorini", "zakynthos", "istanbul", "florence", "miami"),
        disliked=(
            "tromso",
            "cortina-dampezzo",
            "bansko",
            "poiana-brasov",
            "interlaken",
            "vienna",
            "bucharest",
        ),
    ),
    SyntheticPersona(
        slug="crowd_averse_slow_traveler",
        label="Crowd-Averse Slow & Scenic Wanderer",
        culture=0.5,
        nature=0.875,
        adventure=0.5,
        relaxation=0.875,
        gastronomy=0.5,
        nightlife=0.125,
        beach=0.375,
        winter_sports=0.25,
        travel_pace="relaxed",
        climate_preference="cool",
        comfort_preference="standard",
        crowd_tolerance="low",
        top5=(
            ("bled", "spring"),
            ("tromso", "summer"),
            ("poiana-brasov", "autumn"),
            ("zakynthos", "spring"),
            ("bucharest", None),
        ),
        visited=(
            ("bansko", 4, "summer"),
            ("tenerife", 4, "spring"),
            ("vienna", 4, "autumn"),
            ("venice", 1, "summer"),
            ("santorini", 2, "summer"),
        ),
        liked=("cortina-dampezzo", "interlaken", "antalya", "budapest"),
        disliked=(
            "mykonos",
            "new-york-city",
            "ibiza",
            "rome",
            "dubai",
            "barcelona",
            "tokyo",
            "amsterdam",
        ),
    ),
    SyntheticPersona(
        slug="cool_nordic_western_explorer",
        label="Cool-Climate Nordic & Western Europe Explorer",
        culture=0.875,
        nature=0.75,
        adventure=0.5,
        relaxation=0.5,
        gastronomy=0.625,
        nightlife=0.5,
        beach=0.0,
        winter_sports=0.375,
        travel_pace="balanced",
        climate_preference="cool",
        comfort_preference="standard",
        crowd_tolerance="medium",
        top5=(
            ("amsterdam", "spring"),
            ("vienna", "autumn"),
            ("prague", "spring"),
            ("tromso", "summer"),
            ("interlaken", None),
        ),
        visited=(
            ("bled", 5, "autumn"),
            ("budapest", 4, "spring"),
            ("paris", 4, "autumn"),
            ("dubai", 1, "summer"),
            ("punta-cana", 2, "summer"),
        ),
        liked=("tokyo", "cortina-dampezzo", "florence", "poiana-brasov", "bucharest"),
        disliked=(
            "miami",
            "mamaia",
            "ibiza",
            "mykonos",
            "tenerife",
            "athens",
            "lisbon",
            "palma-de-mallorca",
            "marrakech",
            "zakynthos",
        ),
    ),
)


def load_seed_catalog(
    seed_path: Path = SEED_PATH,
) -> dict[str, tuple[dict[str, Any], dict[int, dict[str, Any]]]]:
    """Load the 35 destinations from ``destinations_v1.json`` in catalog_values() shape."""
    raw_items = json.loads(seed_path.read_text(encoding="utf-8"))
    catalog: dict[str, tuple[dict[str, Any], dict[int, dict[str, Any]]]] = {}
    for item in raw_items:
        feats = item["features"]
        scores = feats["interest_scores"]
        flat: dict[str, Any] = {
            "id": item["id"],
            "slug": item["slug"],
            "primary_category": item["primary_category"],
            "culture_score": scores["culture"],
            "nature_score": scores["nature"],
            "adventure_score": scores["adventure"],
            "relaxation_score": scores["relaxation"],
            "gastronomy_score": scores["gastronomy"],
            "nightlife_score": scores["nightlife"],
            "beach_score": scores["beach"],
            "winter_sports_score": scores["winter_sports"],
            "crowding_index": feats["crowding_index"],
            "indicative_daily_cost_eur": feats["indicative_daily_cost_eur"],
            "accommodation_economy_eur": feats["accommodation_economy_eur"],
            "accommodation_standard_eur": feats["accommodation_standard_eur"],
            "accommodation_premium_eur": feats["accommodation_premium_eur"],
            "daily_food_eur": feats["daily_food_eur"],
            "daily_local_transport_eur": feats["daily_local_transport_eur"],
        }
        climate_by_month = {
            int(m["month"]): {
                "month": int(m["month"]),
                "avg_temp_c": m["avg_temp_c"],
                "rainy_days": m["rainy_days"],
            }
            for m in item["monthly_climate"]
        }
        catalog[item["slug"]] = (flat, climate_by_month)
    return catalog


def validate_personas(
    personas: tuple[SyntheticPersona, ...],
    catalog: dict[str, tuple[dict[str, Any], dict[int, dict[str, Any]]]],
) -> None:
    """Ensure every persona follows v2 onboarding rules and covers the catalog cleanly."""
    seen_slugs: set[str] = set()
    positive_hits: dict[str, int] = {slug: 0 for slug in catalog}
    negative_hits: dict[str, int] = {slug: 0 for slug in catalog}

    for p in personas:
        if p.slug in seen_slugs:
            raise ValueError(f"Duplicate persona slug: {p.slug}")
        seen_slugs.add(p.slug)

        for field_name in (
            "culture",
            "nature",
            "adventure",
            "relaxation",
            "gastronomy",
            "nightlife",
            "beach",
            "winter_sports",
        ):
            val = round(getattr(p, field_name), 4)
            if val not in VALID_V2_SCORES:
                raise ValueError(f"{p.slug}.{field_name}={val} is not a valid v2 score.")

        if p.travel_pace not in VALID_TRAVEL_PACE:
            raise ValueError(f"{p.slug}: invalid travel_pace={p.travel_pace}")
        if p.climate_preference not in VALID_CLIMATE_PREF:
            raise ValueError(f"{p.slug}: invalid climate_preference={p.climate_preference}")
        if p.comfort_preference not in VALID_COMFORT_PREF:
            raise ValueError(f"{p.slug}: invalid comfort_preference={p.comfort_preference}")
        if p.crowd_tolerance not in VALID_CROWD_TOL:
            raise ValueError(f"{p.slug}: invalid crowd_tolerance={p.crowd_tolerance}")
        if len(p.top5) != 5:
            raise ValueError(f"{p.slug}: top5 must contain 5 destinations.")

        rated_slugs: set[str] = set()
        for r in p.ratings():
            if r.slug not in catalog:
                raise ValueError(f"{p.slug}: unknown destination slug '{r.slug}'")
            if r.slug in rated_slugs:
                raise ValueError(f"{p.slug}: duplicate destination '{r.slug}'")
            rated_slugs.add(r.slug)
            if r.season is not None and r.season not in VALID_SEASONS:
                raise ValueError(f"{p.slug}: invalid season '{r.season}'")

            lbl = label_values(r.answer, r.stars, r.top_rank)["label"]
            if lbl is not None and lbl >= 65:
                positive_hits[r.slug] += 1
            elif lbl is not None and lbl <= 30:
                negative_hits[r.slug] += 1

    missing_pos = [slug for slug, c in positive_hits.items() if c == 0]
    missing_neg = [slug for slug, c in negative_hits.items() if c == 0]
    if missing_pos:
        raise ValueError(f"Destinations with zero positive synthetic ratings: {missing_pos}")
    if missing_neg:
        raise ValueError(f"Destinations with zero negative synthetic ratings: {missing_neg}")


def build_rows(
    personas: tuple[SyntheticPersona, ...] = PERSONAS,
    seed_path: Path = SEED_PATH,
) -> list[dict[str, Any]]:
    """Build all synthetic training example rows using backend label & catalog helpers."""
    catalog = load_seed_catalog(seed_path)
    validate_personas(personas, catalog)

    rows: list[dict[str, Any]] = []
    for p in personas:
        profile_cols = {
            "user_id": p.user_id,
            "profile_revision": 1,
            "questionnaire_version": 2,
            "user_culture_score": p.culture,
            "user_nature_score": p.nature,
            "user_adventure_score": p.adventure,
            "user_relaxation_score": p.relaxation,
            "user_gastronomy_score": p.gastronomy,
            "user_nightlife_score": p.nightlife,
            "user_beach_score": p.beach,
            "user_winter_sports_score": p.winter_sports,
            "user_travel_pace": p.travel_pace,
            "user_climate_preference": p.climate_preference,
            "user_comfort_preference": p.comfort_preference,
            "user_crowd_tolerance": p.crowd_tolerance,
        }
        for r in p.ratings():
            dest_features, climate_by_month = catalog[r.slug]
            rows.append(
                {
                    "data_origin": "synthetic_curated",
                    "persona_slug": p.slug,
                    "persona_label": p.label,
                    **profile_cols,
                    "destination_id": dest_features["id"],
                    **catalog_values(dest_features, climate_by_month, r.season),
                    "answer": r.answer,
                    "stars": r.stars,
                    "season": r.season,
                    "top_rank": r.top_rank,
                    **label_values(r.answer, r.stars, r.top_rank),
                }
            )
    return rows


def write_csv(rows: list[dict[str, Any]], output_path: Path = DEFAULT_OUTPUT_PATH) -> None:
    """Write generated examples to a UTF-8 CSV with canonical column ordering."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    rows = build_rows()
    write_csv(rows, DEFAULT_OUTPUT_PATH)

    n_personas = len({r["persona_slug"] for r in rows})
    n_dests = len({r["destination_slug"] for r in rows})
    n_seasonal = sum(1 for r in rows if r["season"] is not None)
    print(f"Wrote {len(rows)} curated synthetic examples -> {DEFAULT_OUTPUT_PATH}")
    print(
        f"  Personas: {n_personas} | Destinations: {n_dests}/35 | With season: {n_seasonal}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
