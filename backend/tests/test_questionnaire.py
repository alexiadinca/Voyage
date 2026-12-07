import json
import math
from decimal import Decimal

import pytest

from app.services.questionnaire import (
    ALLOWED_PREFERENCE_VALUES,
    CURRENT_QUESTIONNAIRE_VERSION,
    QuestionnaireValidationError,
    evaluate_submission,
    get_public_questionnaire,
    load_questionnaire,
)

EXPECTED_INTEREST_MAPPING = {
    "culture": {"Q01", "Q12"},
    "nature": {"Q06", "Q13"},
    "adventure": {"Q02", "Q14"},
    "relaxation": {"Q08", "Q17"},
    "gastronomy": {"Q03", "Q11"},
    "nightlife": {"Q07", "Q19"},
    "beach": {"Q04", "Q16"},
    "winter_sports": {"Q09", "Q18"},
}

EXPECTED_PREFERENCE_MAPPING = {
    "travel_pace": "Q05",
    "climate_preference": "Q10",
    "comfort_preference": "Q15",
    "crowd_tolerance": "Q20",
}


def _baseline_answers(
    interest_option: str = "A03",
    pref_option: str = "A02",
    version: int = CURRENT_QUESTIONNAIRE_VERSION,
) -> dict[str, str]:
    definition = load_questionnaire(version)
    return {
        q.id: interest_option if q.kind == "interest" else pref_option for q in definition.questions
    }


def test_canonical_json_integrity():
    definition = load_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    assert definition.questionnaire_version == 2
    assert len(definition.questions) == 20

    orders = [q.display_order for q in definition.questions]
    assert orders == list(range(1, 21))

    ids = [q.id for q in definition.questions]
    assert len(set(ids)) == 20
    assert ids == [f"Q{i:02d}" for i in range(1, 21)]

    interest_questions = [q for q in definition.questions if q.kind == "interest"]
    preference_questions = [q for q in definition.questions if q.kind == "preference"]
    assert len(interest_questions) == 16
    assert len(preference_questions) == 4

    actual_interest_map: dict[str, set[str]] = {k: set() for k in definition.interest_keys}
    for q in interest_questions:
        option_ids = [o.id for o in q.options]
        assert len(set(option_ids)) == len(option_ids) == 5
        actual_interest_map[q.feature_key].add(q.id)
        for opt in q.options:
            assert opt.score_contributions
            for value in opt.score_contributions.values():
                assert math.isfinite(float(value))
                assert Decimal("0") <= value <= Decimal("1")

    assert actual_interest_map == EXPECTED_INTEREST_MAPPING

    actual_pref_map: dict[str, str] = {}
    for q in preference_questions:
        option_ids = [o.id for o in q.options]
        assert len(set(option_ids)) == len(option_ids)
        actual_pref_map[q.feature_key] = q.id
        allowed = ALLOWED_PREFERENCE_VALUES[q.feature_key]
        for opt in q.options:
            assert opt.preference_value in allowed

    assert actual_pref_map == EXPECTED_PREFERENCE_MAPPING


def test_public_questionnaire_strips_internal_scoring_metadata():
    public = get_public_questionnaire(CURRENT_QUESTIONNAIRE_VERSION)
    assert public.questionnaire_version == 2
    assert public.total_questions == 20
    assert [q.id for q in public.questions] == [f"Q{i:02d}" for i in range(1, 21)]

    raw_json = json.dumps(public.model_dump())
    for forbidden in ("feature_key", "score_contributions", "preference_value", "winter_sports"):
        assert forbidden not in raw_json


def test_scoring_all_minimum_maximum_and_moderate():
    all_min = evaluate_submission(2, _baseline_answers("A01", "A01"))
    assert all(score == Decimal("0.0000") for score in all_min.interest_scores.values())

    all_max = evaluate_submission(2, _baseline_answers("A05", "A03"))
    assert all(score == Decimal("1.0000") for score in all_max.interest_scores.values())
    # Independent scores must not be normalized to sum to 1.
    assert sum(all_max.interest_scores.values()) == Decimal("8.0000")

    all_mid = evaluate_submission(2, _baseline_answers("A03", "A02"))
    assert all(score == Decimal("0.5000") for score in all_mid.interest_scores.values())


def test_scoring_mixed_examples_with_half_up_rounding():
    answers = _baseline_answers("A01", "A01")
    # Culture: 1.00 + 0.50 = 1.50 / 2 = 0.7500
    answers["Q01"] = "A05"
    answers["Q12"] = "A03"
    # Beach: 0.00 + 0.25 = 0.25 / 2 = 0.1250
    answers["Q04"] = "A01"
    answers["Q16"] = "A02"

    result = evaluate_submission(2, answers)
    assert result.interest_scores["culture"] == Decimal("0.7500")
    assert result.interest_scores["beach"] == Decimal("0.1250")


def test_v1_historical_definition_still_evaluates_with_active_preferences():
    answers_v1 = _baseline_answers("A01", "A01", version=1)
    # Culture: 1.00 + 0.75 + 0.50 = 2.25 / 3 = 0.7500
    answers_v1["Q01"] = "A05"
    answers_v1["Q12"] = "A04"
    answers_v1["Q22"] = "A03"
    # Beach: 0.00 + 0.00 + 0.25 = 0.25 / 3 = 0.0833
    answers_v1["Q04"] = "A01"
    answers_v1["Q16"] = "A01"
    answers_v1["Q23"] = "A02"

    result = evaluate_submission(1, answers_v1)
    assert result.questionnaire_version == 1
    assert result.interest_scores["culture"] == Decimal("0.7500")
    assert result.interest_scores["beach"] == Decimal("0.0833")
    assert set(result.travel_preferences) == set(ALLOWED_PREFERENCE_VALUES)


def test_changing_one_answer_only_affects_its_own_feature():
    base_answers = _baseline_answers("A03", "A02")
    base_result = evaluate_submission(2, base_answers)

    changed_interest = dict(base_answers)
    changed_interest["Q01"] = "A05"
    interest_result = evaluate_submission(2, changed_interest)

    assert interest_result.interest_scores["culture"] != base_result.interest_scores["culture"]
    for key in base_result.interest_scores:
        if key != "culture":
            assert interest_result.interest_scores[key] == base_result.interest_scores[key]
    assert interest_result.travel_preferences == base_result.travel_preferences

    changed_pref = dict(base_answers)
    changed_pref["Q10"] = "A04"
    pref_result = evaluate_submission(2, changed_pref)

    assert pref_result.interest_scores == base_result.interest_scores
    assert pref_result.travel_preferences["climate_preference"] == "warm"
    for key in base_result.travel_preferences:
        if key != "climate_preference":
            assert pref_result.travel_preferences[key] == base_result.travel_preferences[key]


def test_validation_rejects_unsupported_version_and_bad_answers():
    with pytest.raises(QuestionnaireValidationError) as exc_info:
        evaluate_submission(99, _baseline_answers())
    assert exc_info.value.details[0].type == "unsupported_version"

    missing = _baseline_answers()
    del missing["Q15"]
    with pytest.raises(QuestionnaireValidationError) as exc_info:
        evaluate_submission(2, missing)
    assert any(
        d.field == "answers.Q15" and d.type == "missing_answer" for d in exc_info.value.details
    )

    extra = _baseline_answers()
    extra["Q99"] = "A01"
    with pytest.raises(QuestionnaireValidationError) as exc_info:
        evaluate_submission(2, extra)
    assert any(
        d.field == "answers.Q99" and d.type == "unknown_question" for d in exc_info.value.details
    )

    bad_option = _baseline_answers()
    bad_option["Q05"] = "A05"
    with pytest.raises(QuestionnaireValidationError) as exc_info:
        evaluate_submission(2, bad_option)
    assert any(
        d.field == "answers.Q05" and d.type == "invalid_option" for d in exc_info.value.details
    )
