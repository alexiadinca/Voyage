"""Offline training and multi-split evaluation for Model 2 (personalized POI ranking, VOY-21).

Compares four POI ranking approaches on the 14 shared interaction features from
``app.ml.poi_features`` across three generalization splits:

1. ``curated_heuristic_v1`` baseline (PR #54 ``score_candidate_pois``).
2. ``RidgeCV`` (``StandardScaler`` + L2-regularized linear regression).
3. ``RandomForestRegressor`` (depth-capped tree ensemble).
4. ``HistGradientBoostingRegressor`` (regularized shallow GBDT).

Evaluation splits:
- Leave-One-Archetype-Out CV (all 28 unseen personas, 112 city ranking queries)
- Unseen-City Generalization (train on 6 cities -> test on held-out ``tokyo`` & ``interlaken``)
- Cold-Start Empty-``place_tags`` Slice (LOUO evaluated on the 4 empty-tag personas)

Run from the repository root (100% offline — no database or network access required):

    python ml/training/train_poi_model.py
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error, ndcg_score, root_mean_squared_error
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.destination_features import INTEREST_KEYS  # noqa: E402
from app.ml.poi_features import (  # noqa: E402
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    POIFeatureInput,
    POITravelerFeatureInput,
    build_poi_feature_frame_for_inference,
    build_poi_feature_frame_from_examples,
    parse_tag_collection,
)
from app.schemas.poi import POIItem  # noqa: E402
from app.schemas.profile import InterestScores  # noqa: E402
from app.schemas.trip import EffectiveTripPreferences  # noqa: E402
from app.services.itinerary_generation import score_candidate_pois  # noqa: E402

DATASET_VERSION = "v1"
RANDOM_SEED = 42
RIDGE_ALPHAS = np.logspace(-1, 3, 41)
RIDGE_PREFERENCE_MARGIN = 0.005
UNSEEN_EVAL_CITIES: tuple[str, ...] = ("tokyo", "interlaken")

POI_SNAPSHOT_PATH = REPO_ROOT / "ml" / "data" / "curated_poi_sample_v1.csv"
SYNTHETIC_POI_CSV_PATH = REPO_ROOT / "ml" / "data" / "synthetic_poi_examples_v1.csv"
POI_DATASET_NOTE_PATH = REPO_ROOT / "ml" / "data" / "poi_dataset_note_v1.md"
ARTIFACT_PATH = REPO_ROOT / "ml" / "artifacts" / "poi_ranker_v1.joblib"
METRICS_JSON_PATH = REPO_ROOT / "ml" / "evaluation" / "poi_model_v1_metrics.json"
EVAL_REPORT_PATH = REPO_ROOT / "ml" / "evaluation" / "poi_model_v1_report.md"


@dataclass(frozen=True)
class POIModelMetrics:
    """Query-averaged evaluation metrics for one candidate model on one split."""

    model_name: str
    split_name: str
    n_queries: int
    n_evaluated_rows: int
    ndcg_at_15: float
    top15_overlap: float
    mae: float
    rmse: float


def load_poi_dataset() -> pd.DataFrame:
    """Load the versioned offline POI examples CSV."""
    if not SYNTHETIC_POI_CSV_PATH.is_file():
        raise FileNotFoundError(
            f"Missing dataset {SYNTHETIC_POI_CSV_PATH}. "
            "Run `python ml/data/generate_poi_examples.py` first."
        )
    return pd.read_csv(SYNTHETIC_POI_CSV_PATH, keep_default_na=True)


def _predict_heuristic_baseline(frame: pd.DataFrame) -> np.ndarray:
    """Evaluate PR #54's ``curated_heuristic_v1`` scorer on every row of ``frame``."""
    preds = np.empty(len(frame), dtype=float)
    grouped = frame.groupby(["user_id", "destination_slug"], sort=False)

    for (_uid, slug), group in grouped:
        first = group.iloc[0]
        eff_prefs = EffectiveTripPreferences(
            travel_pace="balanced",
            climate_preference="no_preference",
            crowd_tolerance=str(first["user_crowd_tolerance"]),
            comfort_preference=str(first["user_comfort_preference"]),
            interest_scores=InterestScores(
                **{key: float(first[f"user_{key}_score"]) for key in INTEREST_KEYS}
            ),
        )
        user_tags = parse_tag_collection(first["user_place_tags"])
        poi_items: list[POIItem] = []
        row_positions: list[int] = []
        for idx, rec in group.iterrows():
            pop_val = rec["poi_popularity_score"]
            rating_val = rec["poi_rating"]
            reviews_val = rec["poi_review_count"]
            cost_val = rec["poi_admission_cost_eur"]
            poi_items.append(
                POIItem(
                    id=str(rec["poi_id"]),
                    destination_slug=str(slug),
                    name=str(rec["poi_name"]),
                    category=str(rec["poi_category"]),
                    interest_tags=list(parse_tag_collection(rec["poi_interest_tags"])),
                    latitude=0.0,
                    longitude=0.0,
                    visit_duration_minutes=60,
                    popularity_score=None if pd.isna(pop_val) else float(pop_val),
                    is_hidden_gem=bool(rec["poi_is_hidden_gem"]),
                    rating=None if pd.isna(rating_val) else float(rating_val),
                    review_count=None if pd.isna(reviews_val) else int(float(reviews_val)),
                    admission_fee_status=str(rec["poi_admission_fee_status"] or "unknown"),
                    admission_cost_eur=None if pd.isna(cost_val) else float(cost_val),
                    opening_hours="Mo-Su 09:00-18:00"
                    if bool(rec["poi_has_opening_hours"])
                    else None,
                    image_url="https://example.com/p.webp" if bool(rec["poi_has_image"]) else None,
                    source=str(rec.get("poi_source", "curated")),
                    source_attribution="Curated",
                )
            )
            row_positions.append(frame.index.get_loc(idx))

        score_map = score_candidate_pois(poi_items, eff_prefs, user_place_tags=user_tags)
        for pos, item in zip(row_positions, poi_items, strict=True):
            preds[pos] = score_map[item.id]

    return np.clip(preds, 0.0, 100.0)


def make_ridge_pipeline() -> Pipeline:
    return Pipeline(
        [
            ("scaler", StandardScaler()),
            ("regressor", RidgeCV(alphas=RIDGE_ALPHAS)),
        ]
    )


def make_rf_pipeline() -> Pipeline:
    return Pipeline(
        [
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=200,
                    max_depth=6,
                    min_samples_leaf=8,
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                ),
            ),
        ]
    )


def make_hgb_pipeline() -> Pipeline:
    return Pipeline(
        [
            (
                "regressor",
                HistGradientBoostingRegressor(
                    max_iter=150,
                    max_depth=4,
                    learning_rate=0.06,
                    min_samples_leaf=20,
                    l2_regularization=2.0,
                    random_state=RANDOM_SEED,
                ),
            ),
        ]
    )


MODEL_FACTORIES: dict[str, Callable[[], Pipeline]] = {
    "RidgeCV": make_ridge_pipeline,
    "RandomForest": make_rf_pipeline,
    "HistGradientBoosting": make_hgb_pipeline,
}

MODEL_VERSION_BY_NAME: dict[str, str] = {
    "RidgeCV": "poi_ranker_ridge_v1",
    "RandomForest": "poi_ranker_rf_v1",
    "HistGradientBoosting": "poi_ranker_hgb_v1",
}


def compute_ranking_metrics(
    frame: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    *,
    model_name: str,
    split_name: str,
    k: int = 15,
) -> POIModelMetrics:
    """Compute query-averaged NDCG@k, Top-k overlap, MAE, and RMSE per (user, city)."""
    clipped = np.clip(y_pred, 0.0, 100.0)
    work = frame[["user_id", "destination_slug", "poi_id"]].copy()
    work["y_true"] = y_true
    work["y_pred"] = clipped

    ndcgs: list[float] = []
    overlaps: list[float] = []
    for _key, group in work.groupby(["user_id", "destination_slug"], sort=True):
        if len(group) < 2:
            continue
        true_vals = group["y_true"].to_numpy(dtype=float)
        pred_vals = group["y_pred"].to_numpy(dtype=float)
        ndcgs.append(float(ndcg_score([true_vals], [pred_vals], k=min(k, len(group)))))

        top_k = min(k, len(group))
        true_top = set(group.nlargest(top_k, "y_true")["poi_id"])
        pred_top = set(group.nlargest(top_k, "y_pred")["poi_id"])
        overlaps.append(float(len(true_top & pred_top)))

    return POIModelMetrics(
        model_name=model_name,
        split_name=split_name,
        n_queries=len(ndcgs),
        n_evaluated_rows=len(work),
        ndcg_at_15=round(float(np.mean(ndcgs)) if ndcgs else 0.0, 4),
        top15_overlap=round(float(np.mean(overlaps)) if overlaps else 0.0, 2),
        mae=round(float(mean_absolute_error(y_true, clipped)), 2),
        rmse=round(float(root_mean_squared_error(y_true, clipped)), 2),
    )


def evaluate_louo(
    frame: pd.DataFrame,
    X: pd.DataFrame,
    y: np.ndarray,
    sample_weight: np.ndarray,
    heuristic_preds: np.ndarray,
) -> tuple[list[POIModelMetrics], list[POIModelMetrics]]:
    """Run Leave-One-Archetype-Out CV across all 28 personas + extract the 4 cold-start slice."""
    logo = LeaveOneGroupOut()
    groups = frame["user_id"].astype(str).to_numpy()
    cold_mask = frame["is_cold_start"].astype(bool).to_numpy()

    all_metrics: list[POIModelMetrics] = [
        compute_ranking_metrics(
            frame,
            y,
            heuristic_preds,
            model_name="curated_heuristic_v1 (baseline)",
            split_name="louo_all_archetypes",
        )
    ]
    cold_metrics: list[POIModelMetrics] = [
        compute_ranking_metrics(
            frame.loc[cold_mask],
            y[cold_mask],
            heuristic_preds[cold_mask],
            model_name="curated_heuristic_v1 (baseline)",
            split_name="louo_cold_start_no_tags",
        )
    ]

    for model_name, factory in MODEL_FACTORIES.items():
        oof_preds = np.empty(len(frame), dtype=float)
        for train_idx, test_idx in logo.split(X, y, groups):
            pipe = factory()
            pipe.fit(
                X.iloc[train_idx],
                y[train_idx],
                regressor__sample_weight=sample_weight[train_idx],
            )
            oof_preds[test_idx] = pipe.predict(X.iloc[test_idx])

        all_metrics.append(
            compute_ranking_metrics(
                frame,
                y,
                oof_preds,
                model_name=model_name,
                split_name="louo_all_archetypes",
            )
        )
        cold_metrics.append(
            compute_ranking_metrics(
                frame.loc[cold_mask],
                y[cold_mask],
                oof_preds[cold_mask],
                model_name=model_name,
                split_name="louo_cold_start_no_tags",
            )
        )

    return all_metrics, cold_metrics


def evaluate_unseen_cities(
    frame: pd.DataFrame,
    X: pd.DataFrame,
    y: np.ndarray,
    sample_weight: np.ndarray,
    heuristic_preds: np.ndarray,
) -> list[POIModelMetrics]:
    """Train on 6 cities and evaluate on completely held-out ``tokyo`` & ``interlaken``."""
    test_mask = frame["destination_slug"].isin(UNSEEN_EVAL_CITIES).to_numpy()
    train_mask = ~test_mask

    results: list[POIModelMetrics] = [
        compute_ranking_metrics(
            frame.loc[test_mask],
            y[test_mask],
            heuristic_preds[test_mask],
            model_name="curated_heuristic_v1 (baseline)",
            split_name="unseen_cities",
        )
    ]

    for model_name, factory in MODEL_FACTORIES.items():
        pipe = factory()
        pipe.fit(
            X.loc[train_mask],
            y[train_mask],
            regressor__sample_weight=sample_weight[train_mask],
        )
        preds = pipe.predict(X.loc[test_mask])
        results.append(
            compute_ranking_metrics(
                frame.loc[test_mask],
                y[test_mask],
                preds,
                model_name=model_name,
                split_name="unseen_cities",
            )
        )

    return results


def select_winning_model(
    louo_metrics: list[POIModelMetrics],
    unseen_city_metrics: list[POIModelMetrics],
    cold_metrics: list[POIModelMetrics],
) -> str:
    """Pick the best generalizer; prefer RidgeCV if within ``RIDGE_PREFERENCE_MARGIN`` NDCG@15."""
    louo_by_name = {m.model_name: m for m in louo_metrics if m.model_name in MODEL_FACTORIES}
    city_by_name = {m.model_name: m for m in unseen_city_metrics if m.model_name in MODEL_FACTORIES}
    cold_by_name = {m.model_name: m for m in cold_metrics if m.model_name in MODEL_FACTORIES}

    def combined_ndcg(name: str) -> float:
        return (
            0.50 * louo_by_name[name].ndcg_at_15
            + 0.35 * city_by_name[name].ndcg_at_15
            + 0.15 * cold_by_name[name].ndcg_at_15
        )

    def combined_mae(name: str) -> float:
        return (
            0.50 * louo_by_name[name].mae
            + 0.35 * city_by_name[name].mae
            + 0.15 * cold_by_name[name].mae
        )

    best_name = max(MODEL_FACTORIES.keys(), key=combined_ndcg)
    if (
        best_name != "RidgeCV"
        and combined_ndcg(best_name) - combined_ndcg("RidgeCV") <= RIDGE_PREFERENCE_MARGIN
        and combined_mae("RidgeCV") - combined_mae(best_name) <= 1.0
    ):
        return "RidgeCV"
    return best_name


def _format_metrics_table(metrics: list[POIModelMetrics]) -> str:
    best_ndcg = max(m.ndcg_at_15 for m in metrics)
    lines = [
        "| Model | NDCG@15 | Top-15 Overlap (of 15) | MAE | RMSE |",
        "|---|---:|---:|---:|---:|",
    ]
    for m in metrics:
        if m.ndcg_at_15 == best_ndcg:
            lines.append(
                f"| **{m.model_name}** | **{m.ndcg_at_15:.4f}** | **{m.top15_overlap:.2f}** | "
                f"{m.mae:.2f} | {m.rmse:.2f} |"
            )
        else:
            lines.append(
                f"| {m.model_name} | {m.ndcg_at_15:.4f} | {m.top15_overlap:.2f} | "
                f"{m.mae:.2f} | {m.rmse:.2f} |"
            )
    return "\n".join(lines)


def _run_sanity_checks(pipeline: Pipeline, poi_snapshot: pd.DataFrame) -> list[dict[str, Any]]:
    """Run 3 contrasting traveler profiles on real Bucharest & Paris POIs."""
    profiles = [
        (
            "Quiet History & Specialty Coffee Explorer (Bucharest)",
            "bucharest",
            POITravelerFeatureInput(
                culture=0.95,
                nature=0.40,
                adventure=0.15,
                relaxation=0.80,
                gastronomy=0.90,
                nightlife=0.10,
                beach=0.15,
                winter_sports=0.0,
                crowd_tolerance="low",
                comfort_preference="standard",
                place_tags=("history", "art_galleries", "specialty_coffee", "bakery_dessert"),
            ),
        ),
        (
            "Underground Techno & Street Food Night Owl (Bucharest)",
            "bucharest",
            POITravelerFeatureInput(
                culture=0.35,
                nature=0.10,
                adventure=0.35,
                relaxation=0.25,
                gastronomy=0.80,
                nightlife=1.0,
                beach=0.20,
                winter_sports=0.0,
                crowd_tolerance="high",
                comfort_preference="economy",
                place_tags=("electronic_clubs", "cocktail_bars", "street_food", "street_art"),
            ),
        ),
        (
            "Alpine Hiker & Viewpoints Seeker (Interlaken — Unseen Eval City)",
            "interlaken",
            POITravelerFeatureInput(
                culture=0.25,
                nature=1.0,
                adventure=0.95,
                relaxation=0.50,
                gastronomy=0.55,
                nightlife=0.10,
                beach=0.15,
                winter_sports=0.85,
                crowd_tolerance="low",
                comfort_preference="economy",
                place_tags=("hiking", "viewpoints", "parks_gardens", "local_cuisine"),
            ),
        ),
    ]

    checks: list[dict[str, Any]] = []
    for title, slug, traveler in profiles:
        city_df = poi_snapshot[poi_snapshot["destination_slug"] == slug]
        poi_inputs: list[POIFeatureInput] = []
        for rec in city_df.to_dict(orient="records"):
            poi_inputs.append(
                POIFeatureInput(
                    poi_id=str(rec["poi_id"]),
                    name=str(rec["name"]),
                    category=str(rec["category"]),
                    interest_tags=parse_tag_collection(rec["poi_interest_tags"]),
                    popularity_score=(
                        None
                        if pd.isna(rec["poi_popularity_score"])
                        else float(rec["poi_popularity_score"])
                    ),
                    is_hidden_gem=bool(rec["poi_is_hidden_gem"]),
                    rating=None if pd.isna(rec["poi_rating"]) else float(rec["poi_rating"]),
                    review_count=(
                        None
                        if pd.isna(rec["poi_review_count"])
                        else int(float(rec["poi_review_count"]))
                    ),
                    admission_fee_status=str(rec["poi_admission_fee_status"] or "unknown"),
                    admission_cost_eur=(
                        None
                        if pd.isna(rec["poi_admission_cost_eur"])
                        else float(rec["poi_admission_cost_eur"])
                    ),
                    has_opening_hours=bool(rec["poi_has_opening_hours"]),
                    has_image=bool(rec["poi_has_image"]),
                )
            )
        X_inf = build_poi_feature_frame_for_inference(traveler, poi_inputs)
        preds = np.clip(pipeline.predict(X_inf), 0.0, 100.0)
        order = np.argsort(-preds)
        top5 = [
            {
                "name": poi_inputs[i].name,
                "category": poi_inputs[i].category,
                "tags": list(poi_inputs[i].interest_tags),
                "score": round(float(preds[i]), 1),
            }
            for i in order[:5]
        ]
        checks.append({"title": title, "slug": slug, "top5": top5})
    return checks


def main() -> None:
    frame = load_poi_dataset()
    X = build_poi_feature_frame_from_examples(frame)
    y = frame["label"].to_numpy(dtype=float)
    sample_weight = frame["sample_weight"].to_numpy(dtype=float)

    heuristic_preds = _predict_heuristic_baseline(frame)
    louo_metrics, cold_metrics = evaluate_louo(frame, X, y, sample_weight, heuristic_preds)
    unseen_city_metrics = evaluate_unseen_cities(frame, X, y, sample_weight, heuristic_preds)

    winner_name = select_winning_model(louo_metrics, unseen_city_metrics, cold_metrics)
    model_version = MODEL_VERSION_BY_NAME[winner_name]

    # Fit final model on full v1 dataset.
    final_pipeline = MODEL_FACTORIES[winner_name]()
    final_pipeline.fit(X, y, regressor__sample_weight=sample_weight)

    # Compute interpretable feature importances (standardized coefs for RidgeCV, permutation else).
    feature_importance: list[dict[str, Any]] = []
    if winner_name == "RidgeCV":
        reg = final_pipeline.named_steps["regressor"]
        for col, coef in sorted(
            zip(FEATURE_COLUMNS, reg.coef_, strict=True),
            key=lambda pair: abs(pair[1]),
            reverse=True,
        ):
            feature_importance.append(
                {
                    "feature": col,
                    "importance": round(float(coef), 3),
                    "direction": "Higher score" if coef >= 0 else "Lower score (penalty)",
                }
            )
        extra_model_meta: dict[str, Any] = {
            "alpha": round(float(reg.alpha_), 4),
            "intercept": round(float(reg.intercept_), 4),
        }
    else:
        perm = permutation_importance(
            final_pipeline,
            X,
            y,
            n_repeats=8,
            random_state=RANDOM_SEED,
            scoring="neg_mean_absolute_error",
        )
        for col, imp in sorted(
            zip(FEATURE_COLUMNS, perm.importances_mean, strict=True),
            key=lambda pair: abs(pair[1]),
            reverse=True,
        ):
            feature_importance.append(
                {
                    "feature": col,
                    "importance": round(float(imp), 3),
                    "direction": "MAE impact (pts)",
                }
            )
        extra_model_meta = {}

    trained_at = datetime.now(UTC).isoformat()
    artifact_payload = {
        "model_version": model_version,
        "selected_algorithm": winner_name,
        "dataset_version": DATASET_VERSION,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_columns": list(FEATURE_COLUMNS),
        "pipeline": final_pipeline,
        "trained_at": trained_at,
        "extra_meta": extra_model_meta,
    }
    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact_payload, ARTIFACT_PATH, compress=3)

    poi_snapshot = pd.read_csv(POI_SNAPSHOT_PATH, keep_default_na=True)
    sanity_checks = _run_sanity_checks(final_pipeline, poi_snapshot)

    metrics_payload = {
        "model_version": model_version,
        "selected_algorithm": winner_name,
        "dataset_version": DATASET_VERSION,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "trained_at": trained_at,
        "artifact_path": str(ARTIFACT_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "artifact_size_bytes": ARTIFACT_PATH.stat().st_size,
        "extra_meta": extra_model_meta,
        "splits": {
            "louo_all_archetypes": [asdict(m) for m in louo_metrics],
            "unseen_cities": [asdict(m) for m in unseen_city_metrics],
            "louo_cold_start_no_tags": [asdict(m) for m in cold_metrics],
        },
        "feature_importance": feature_importance,
        "sanity_checks": sanity_checks,
    }
    METRICS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    METRICS_JSON_PATH.write_text(json.dumps(metrics_payload, indent=2) + "\n", encoding="utf-8")

    imp_lines = [
        "| Feature | Importance | Interpretation |",
        "|---|---:|---|",
        *[
            f"| `{item['feature']}` | `{item['importance']:+.3f}` | {item['direction']} |"
            if winner_name == "RidgeCV"
            else f"| `{item['feature']}` | `{item['importance']:.3f}` | {item['direction']} |"
            for item in feature_importance
        ],
    ]

    sanity_sections = []
    for chk in sanity_checks:
        rows = [
            (
                f"  {rank}. **{p['name']}** (`{p['category']}`, tags: "
                f"`{', '.join(p['tags']) or 'none'}`) — **{p['score']}/100**"
            )
            for rank, p in enumerate(chk["top5"], start=1)
        ]
        sanity_sections.append(f"### {chk['title']}\n\n" + "\n".join(rows))

    artifact_kb = ARTIFACT_PATH.stat().st_size / 1024
    unseen_cities_str = ", ".join(UNSEEN_EVAL_CITIES)
    report_lines = [
        f"# Model 2 POI Ranking — Evaluation Report (`{model_version}`)",
        "",
        f"- **Date:** {datetime.now(UTC).strftime('%Y-%m-%d')}",
        (
            f"- **Selected model:** `{winner_name}` (`{model_version}`, "
            f"artifact size: `{artifact_kb:.1f} KB`)"
        ),
        (
            f"- **Dataset:** `{DATASET_VERSION}` (`{len(frame)}` labeled rows across "
            f"`{frame['user_id'].nunique()}` contrasting personas and "
            f"`{frame['destination_slug'].nunique()}` curated cities)"
        ),
        (
            f"- **Feature schema:** `FEATURE_SCHEMA_VERSION = {FEATURE_SCHEMA_VERSION}` "
            f"(`{len(FEATURE_COLUMNS)}` User × Curated POI interaction features, "
            "zero `poi_id` / city-slug shortcuts)"
        ),
        "- **Artifact:** `ml/artifacts/poi_ranker_v1.joblib`",
        "",
        (
            "> **Disclosure:** All POI records are real curated Voyage places from Supabase "
            "(`VOY-18` / `D-05`), while traveler relevance labels come from `28` explicitly "
            "authored synthetic personas (`data_origin = synthetic_curated`, `24` tagged + "
            "`4` cold-start) because production per-POI ratings have not yet been collected."
        ),
        "",
        (
            f"## 1. Leave-One-Archetype-Out CV (`28` unseen personas, "
            f"`{louo_metrics[0].n_queries}` city ranking queries)"
        ),
        "",
        _format_metrics_table(louo_metrics),
        "",
        f"## 2. Unseen-City Generalization (`6` train cities → held-out `{unseen_cities_str}`)",
        "",
        _format_metrics_table(unseen_city_metrics),
        "",
        "## 3. Cold-Start Empty-`place_tags` Slice (`4` unseen personas with `place_tags = []`)",
        "",
        _format_metrics_table(cold_metrics),
        "",
        f"## 4. Feature Importance (`{winner_name}`)",
        "",
        *imp_lines,
        "",
        "## 5. Contrasting Traveler Sanity Checks on Real Curated POIs",
        "",
        *sanity_sections,
        "",
    ]
    EVAL_REPORT_PATH.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"Selected Model 2 winner: {winner_name} ({model_version})")
    print(f"Artifact written: {ARTIFACT_PATH} ({ARTIFACT_PATH.stat().st_size / 1024:.1f} KB)")
    print("\n--- LOUO All Archetypes ---")
    for m in louo_metrics:
        print(
            f"  {m.model_name:32} | NDCG@15={m.ndcg_at_15:.4f} | "
            f"Top15={m.top15_overlap:.2f} | MAE={m.mae:.2f} | RMSE={m.rmse:.2f}"
        )
    print("\n--- Unseen Cities (tokyo, interlaken) ---")
    for m in unseen_city_metrics:
        print(
            f"  {m.model_name:32} | NDCG@15={m.ndcg_at_15:.4f} | "
            f"Top15={m.top15_overlap:.2f} | MAE={m.mae:.2f} | RMSE={m.rmse:.2f}"
        )
    print("\n--- Cold-Start Empty place_tags ---")
    for m in cold_metrics:
        print(
            f"  {m.model_name:32} | NDCG@15={m.ndcg_at_15:.4f} | "
            f"Top15={m.top15_overlap:.2f} | MAE={m.mae:.2f} | RMSE={m.rmse:.2f}"
        )


if __name__ == "__main__":
    main()
