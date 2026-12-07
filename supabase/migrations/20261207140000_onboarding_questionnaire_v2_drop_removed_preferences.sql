-- Remove preferred_environment and planning_style for onboarding questionnaire v2 (VOY-141).
-- Drops the retired preference columns from user_profiles and ml_destination_examples,
-- updates the completion integrity check constraint, removes retired v1 answer rows,
-- and strips retired keys from stored JSONB preference objects on existing accounts and trips.

alter table public.user_profiles
    drop constraint if exists user_profiles_completed_fields_check;

alter table public.user_profiles
    drop column if exists preferred_environment,
    drop column if exists planning_style;

update public.user_profiles
set profile_preferences = profile_preferences - 'preferred_environment' - 'planning_style'
where profile_preferences ?| array['preferred_environment', 'planning_style'];

alter table public.user_profiles
    add constraint user_profiles_completed_fields_check
        check (
            not onboarding_completed
            or (
                culture_score is not null
                and nature_score is not null
                and adventure_score is not null
                and relaxation_score is not null
                and gastronomy_score is not null
                and nightlife_score is not null
                and beach_score is not null
                and winter_sports_score is not null
                and travel_pace is not null
                and climate_preference is not null
                and comfort_preference is not null
                and crowd_tolerance is not null
                and questionnaire_version is not null
                and profile_revision >= 1
                and completed_at is not null
            )
        );

delete from public.profile_answers
where questionnaire_version = 1
  and question_id in ('Q20', 'Q30');

alter table public.ml_destination_examples
    drop column if exists user_preferred_environment,
    drop column if exists user_planning_style;

update public.trips
set
    preference_overrides = preference_overrides - 'preferred_environment' - 'planning_style',
    effective_preferences = case
        when jsonb_typeof(effective_preferences -> 'overridden_fields') = 'array' then
            jsonb_set(
                effective_preferences - 'preferred_environment' - 'planning_style',
                '{overridden_fields}',
                coalesce(
                    (
                        select jsonb_agg(elem)
                        from jsonb_array_elements(effective_preferences -> 'overridden_fields') as elem
                        where elem #>> '{}' not in ('preferred_environment', 'planning_style')
                    ),
                    '[]'::jsonb
                )
            )
        else
            effective_preferences - 'preferred_environment' - 'planning_style'
    end
where preference_overrides ?| array['preferred_environment', 'planning_style']
   or effective_preferences ?| array['preferred_environment', 'planning_style']
   or (
       jsonb_typeof(effective_preferences -> 'overridden_fields') = 'array'
       and (effective_preferences -> 'overridden_fields') ?| array['preferred_environment', 'planning_style']
   );
