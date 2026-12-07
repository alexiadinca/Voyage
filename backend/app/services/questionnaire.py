"""Canonical travel preferences questionnaire loader, validator, and scorer."""

import json
import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.schemas.common import ErrorDetail
from app.schemas.profile import (
    PublicQuestion,
    PublicQuestionnaireResponse,
    PublicQuestionOption,
)

CURRENT_QUESTIONNAIRE_VERSION = 2

_QUESTIONNAIRE_DIR = Path(__file__).resolve().parents[1] / "data" / "questionnaires"

QUESTIONNAIRE_FILES: dict[int, Path] = {
    1: _QUESTIONNAIRE_DIR / "travel_preferences_v1.json",
    2: _QUESTIONNAIRE_DIR / "travel_preferences_v2.json",
}

ALLOWED_PREFERENCE_VALUES: dict[str, frozenset[str]] = {
    "travel_pace": frozenset({"relaxed", "balanced", "active"}),
    "climate_preference": frozenset({"cold", "cool", "mild", "warm", "no_preference"}),
    "comfort_preference": frozenset({"economy", "standard", "premium"}),
    "crowd_tolerance": frozenset({"low", "medium", "high"}),
}

# Preference keys present in historical v1 definitions that were retired in v2 (VOY-141).
_RETIRED_V1_PREFERENCE_VALUES: dict[str, frozenset[str]] = {
    "preferred_environment": frozenset({"urban", "nature", "mixed"}),
    "planning_style": frozenset({"structured", "flexible", "spontaneous"}),
}


class QuestionnaireDefinitionError(RuntimeError):
    """Raised when a canonical questionnaire JSON file fails structural validation."""


class QuestionnaireValidationError(ValueError):
    """Raised when a user submission fails version, completeness, or option validation."""

    def __init__(self, message: str, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


@dataclass(frozen=True)
class CanonicalOption:
    id: str
    label: str
    score_contributions: dict[str, Decimal]
    preference_value: str | None


@dataclass(frozen=True)
class CanonicalQuestion:
    id: str
    display_order: int
    kind: str
    feature_key: str
    required: bool
    prompt: str
    options: tuple[CanonicalOption, ...]
    options_by_id: dict[str, CanonicalOption]


@dataclass(frozen=True)
class QuestionnaireDefinition:
    schema_version: int
    questionnaire_version: int
    id: str
    locale: str
    title: str
    description: str
    interest_keys: tuple[str, ...]
    expected_contributions_per_interest: int
    round_decimal_places: int
    questions: tuple[CanonicalQuestion, ...]
    questions_by_id: dict[str, CanonicalQuestion]


@dataclass(frozen=True)
class ComputedProfile:
    questionnaire_version: int
    interest_scores: dict[str, Decimal]
    travel_preferences: dict[str, str]
    answers: dict[str, str]


def _parse_and_validate_definition(raw: dict[str, Any]) -> QuestionnaireDefinition:
    schema_version = raw.get("schema_version")
    questionnaire_version = raw.get("questionnaire_version")
    if not isinstance(schema_version, int) or schema_version < 1:
        raise QuestionnaireDefinitionError("Invalid schema_version.")
    if not isinstance(questionnaire_version, int) or questionnaire_version < 1:
        raise QuestionnaireDefinitionError("Invalid questionnaire_version.")

    interest_keys_raw = raw.get("interest_keys")
    if not isinstance(interest_keys_raw, list) or not interest_keys_raw:
        raise QuestionnaireDefinitionError("interest_keys must be a non-empty list.")
    interest_keys = tuple(interest_keys_raw)
    if len(set(interest_keys)) != len(interest_keys):
        raise QuestionnaireDefinitionError("interest_keys must be unique.")
    interest_key_set = set(interest_keys)

    scoring = raw.get("scoring") or {}
    expected_per_interest = scoring.get("expected_contributions_per_interest")
    round_places = scoring.get("round_decimal_places")
    if not isinstance(expected_per_interest, int) or expected_per_interest < 1:
        raise QuestionnaireDefinitionError("Invalid expected_contributions_per_interest.")
    if not isinstance(round_places, int) or round_places < 0:
        raise QuestionnaireDefinitionError("Invalid round_decimal_places.")

    raw_questions = raw.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise QuestionnaireDefinitionError("questions must be a non-empty list.")

    parsed_questions: list[CanonicalQuestion] = []
    seen_question_ids: set[str] = set()
    interest_question_counts: dict[str, int] = dict.fromkeys(interest_keys, 0)
    seen_preferences: set[str] = set()

    valid_preferences = (
        {**ALLOWED_PREFERENCE_VALUES, **_RETIRED_V1_PREFERENCE_VALUES}
        if questionnaire_version == 1
        else ALLOWED_PREFERENCE_VALUES
    )

    for expected_order, item in enumerate(raw_questions, start=1):
        qid = item.get("id")
        display_order = item.get("display_order")
        kind = item.get("kind")
        feature_key = item.get("feature_key")
        required = item.get("required")
        prompt = item.get("prompt")

        if not isinstance(qid, str) or not qid:
            raise QuestionnaireDefinitionError("Question id must be a non-empty string.")
        if qid in seen_question_ids:
            raise QuestionnaireDefinitionError(f"Duplicate question id: {qid}")
        seen_question_ids.add(qid)

        if display_order != expected_order:
            raise QuestionnaireDefinitionError(
                f"Question {qid} has display_order={display_order}, expected {expected_order}.",
            )
        if kind not in {"interest", "preference"}:
            raise QuestionnaireDefinitionError(f"Question {qid} has invalid kind: {kind}")
        if not isinstance(required, bool):
            raise QuestionnaireDefinitionError(f"Question {qid} must declare boolean required.")
        if not isinstance(prompt, str) or not prompt.strip():
            raise QuestionnaireDefinitionError(f"Question {qid} must have a non-empty prompt.")

        if kind == "interest":
            if feature_key not in interest_key_set:
                raise QuestionnaireDefinitionError(
                    f"Question {qid} references unknown interest feature_key: {feature_key}",
                )
            interest_question_counts[feature_key] += 1
        else:
            if feature_key not in valid_preferences:
                raise QuestionnaireDefinitionError(
                    f"Question {qid} references unknown preference feature_key: {feature_key}",
                )
            if feature_key in seen_preferences:
                raise QuestionnaireDefinitionError(f"Duplicate preference question: {feature_key}")
            seen_preferences.add(feature_key)

        raw_options = item.get("options")
        if not isinstance(raw_options, list) or not raw_options:
            raise QuestionnaireDefinitionError(f"Question {qid} must have non-empty options.")

        parsed_options: list[CanonicalOption] = []
        options_by_id: dict[str, CanonicalOption] = {}
        for opt in raw_options:
            oid = opt.get("id")
            label = opt.get("label")
            if not isinstance(oid, str) or not oid:
                raise QuestionnaireDefinitionError(f"Question {qid} has invalid option id.")
            if oid in options_by_id:
                raise QuestionnaireDefinitionError(f"Question {qid} has duplicate option id: {oid}")
            if not isinstance(label, str) or not label.strip():
                raise QuestionnaireDefinitionError(f"Question {qid}/{oid} has empty label.")

            contributions: dict[str, Decimal] = {}
            pref_value: str | None = None

            if kind == "interest":
                raw_contrib = opt.get("score_contributions")
                if not isinstance(raw_contrib, dict) or not raw_contrib:
                    raise QuestionnaireDefinitionError(
                        f"Question {qid}/{oid} must define score_contributions.",
                    )
                for key, value in raw_contrib.items():
                    if key not in interest_key_set:
                        raise QuestionnaireDefinitionError(
                            f"Question {qid}/{oid} has unknown contribution key: {key}",
                        )
                    if (
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(value)
                    ):
                        raise QuestionnaireDefinitionError(
                            f"Question {qid}/{oid} has non-finite contribution: {value}",
                        )
                    dec_value = Decimal(str(value))
                    if dec_value < Decimal("0") or dec_value > Decimal("1"):
                        raise QuestionnaireDefinitionError(
                            f"Question {qid}/{oid} contribution out of [0, 1]: {dec_value}",
                        )
                    contributions[key] = dec_value
            else:
                pref_value = opt.get("preference_value")
                allowed = valid_preferences[feature_key]
                if not isinstance(pref_value, str) or pref_value not in allowed:
                    raise QuestionnaireDefinitionError(
                        f"Question {qid}/{oid} has invalid preference_value: {pref_value}",
                    )

            parsed_option = CanonicalOption(
                id=oid,
                label=label,
                score_contributions=contributions,
                preference_value=pref_value,
            )
            parsed_options.append(parsed_option)
            options_by_id[oid] = parsed_option

        parsed_questions.append(
            CanonicalQuestion(
                id=qid,
                display_order=display_order,
                kind=kind,
                feature_key=feature_key,
                required=required,
                prompt=prompt,
                options=tuple(parsed_options),
                options_by_id=options_by_id,
            ),
        )

    for key, count in interest_question_counts.items():
        if count != expected_per_interest:
            raise QuestionnaireDefinitionError(
                f"Interest '{key}' has {count} questions, expected {expected_per_interest}.",
            )

    if not set(ALLOWED_PREFERENCE_VALUES).issubset(seen_preferences):
        missing = sorted(set(ALLOWED_PREFERENCE_VALUES) - seen_preferences)
        raise QuestionnaireDefinitionError(f"Missing preference questions: {missing}")

    questions_tuple = tuple(parsed_questions)
    return QuestionnaireDefinition(
        schema_version=schema_version,
        questionnaire_version=questionnaire_version,
        id=str(raw["id"]),
        locale=str(raw["locale"]),
        title=str(raw["title"]),
        description=str(raw["description"]),
        interest_keys=interest_keys,
        expected_contributions_per_interest=expected_per_interest,
        round_decimal_places=round_places,
        questions=questions_tuple,
        questions_by_id={q.id: q for q in questions_tuple},
    )


@lru_cache(maxsize=4)
def load_questionnaire(version: int = CURRENT_QUESTIONNAIRE_VERSION) -> QuestionnaireDefinition:
    """Load and validate a versioned canonical questionnaire definition."""
    path = QUESTIONNAIRE_FILES.get(version)
    if path is None:
        raise QuestionnaireValidationError(
            f"Unsupported questionnaire version: {version}.",
            details=[
                ErrorDetail(
                    field="questionnaire_version",
                    message=f"Questionnaire version {version} is not supported.",
                    type="unsupported_version",
                ),
            ],
        )

    raw = json.loads(path.read_text(encoding="utf-8"))
    definition = _parse_and_validate_definition(raw)
    if definition.questionnaire_version != version:
        raise QuestionnaireDefinitionError(
            f"Questionnaire file version mismatch: expected {version}, "
            f"found {definition.questionnaire_version}.",
        )
    return definition


def get_public_questionnaire(
    version: int = CURRENT_QUESTIONNAIRE_VERSION,
) -> PublicQuestionnaireResponse:
    """Build the public questionnaire payload with all internal scoring metadata stripped."""
    definition = load_questionnaire(version)
    return PublicQuestionnaireResponse(
        questionnaire_version=definition.questionnaire_version,
        id=definition.id,
        locale=definition.locale,
        title=definition.title,
        description=definition.description,
        total_questions=len(definition.questions),
        questions=[
            PublicQuestion(
                id=question.id,
                display_order=question.display_order,
                required=question.required,
                prompt=question.prompt,
                options=[
                    PublicQuestionOption(id=option.id, label=option.label)
                    for option in question.options
                ],
            )
            for question in definition.questions
        ],
    )


def evaluate_submission(version: int, answers: dict[str, str]) -> ComputedProfile:
    """Validate a complete submission and compute scores and categorical preferences."""
    definition = load_questionnaire(version)
    details: list[ErrorDetail] = []

    expected_ids = {q.id for q in definition.questions if q.required}
    known_ids = set(definition.questions_by_id)
    submitted_ids = set(answers)

    for missing_id in sorted(expected_ids - submitted_ids):
        details.append(
            ErrorDetail(
                field=f"answers.{missing_id}",
                message=f"Missing required answer for question {missing_id}.",
                type="missing_answer",
            ),
        )

    for extra_id in sorted(submitted_ids - known_ids):
        details.append(
            ErrorDetail(
                field=f"answers.{extra_id}",
                message=f"Unknown question id: {extra_id}.",
                type="unknown_question",
            ),
        )

    selected_options: dict[str, CanonicalOption] = {}
    for qid in sorted(submitted_ids & known_ids):
        question = definition.questions_by_id[qid]
        raw_option_id = answers[qid]
        option_id = raw_option_id.strip() if isinstance(raw_option_id, str) else ""
        option = question.options_by_id.get(option_id)
        if option is None:
            details.append(
                ErrorDetail(
                    field=f"answers.{qid}",
                    message=f"Invalid option '{raw_option_id}' for question {qid}.",
                    type="invalid_option",
                ),
            )
        else:
            selected_options[qid] = option

    if details:
        raise QuestionnaireValidationError(
            "Questionnaire submission validation failed.",
            details=details,
        )

    contributions_by_interest: dict[str, list[Decimal]] = {
        key: [] for key in definition.interest_keys
    }
    travel_preferences: dict[str, str] = {}

    for question in definition.questions:
        option = selected_options[question.id]
        if question.kind == "interest":
            for interest_key, contribution in option.score_contributions.items():
                contributions_by_interest[interest_key].append(contribution)
        else:
            assert option.preference_value is not None
            if question.feature_key in ALLOWED_PREFERENCE_VALUES:
                travel_preferences[question.feature_key] = option.preference_value

    quantizer = Decimal("1").scaleb(-definition.round_decimal_places)
    interest_scores: dict[str, Decimal] = {}
    for interest_key in definition.interest_keys:
        values = contributions_by_interest[interest_key]
        mean = sum(values, Decimal("0")) / Decimal(len(values))
        interest_scores[interest_key] = mean.quantize(quantizer, rounding=ROUND_HALF_UP)

    normalized_answers = {q.id: selected_options[q.id].id for q in definition.questions}
    return ComputedProfile(
        questionnaire_version=definition.questionnaire_version,
        interest_scores=interest_scores,
        travel_preferences=travel_preferences,
        answers=normalized_answers,
    )
