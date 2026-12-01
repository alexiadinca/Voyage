-- Onboarding questionnaire v1 schema and raw answer storage (VOY-15, VOY-49).
-- Extends public.user_profiles non-destructively with typed ML feature columns,
-- enforces completion integrity, restricts client-side mutations via RLS,
-- and adds public.profile_answers for versioned raw response persistence.

alter table public.user_profiles
    add column if not exists culture_score numeric(5, 4)
        check (culture_score is null or (culture_score >= 0 and culture_score <= 1)),
    add column if not exists nature_score numeric(5, 4)
        check (nature_score is null or (nature_score >= 0 and nature_score <= 1)),
    add column if not exists adventure_score numeric(5, 4)
        check (adventure_score is null or (adventure_score >= 0 and adventure_score <= 1)),
    add column if not exists relaxation_score numeric(5, 4)
        check (relaxation_score is null or (relaxation_score >= 0 and relaxation_score <= 1)),
    add column if not exists gastronomy_score numeric(5, 4)
        check (gastronomy_score is null or (gastronomy_score >= 0 and gastronomy_score <= 1)),
    add column if not exists nightlife_score numeric(5, 4)
        check (nightlife_score is null or (nightlife_score >= 0 and nightlife_score <= 1)),
    add column if not exists beach_score numeric(5, 4)
        check (beach_score is null or (beach_score >= 0 and beach_score <= 1)),
    add column if not exists winter_sports_score numeric(5, 4)
        check (winter_sports_score is null or (winter_sports_score >= 0 and winter_sports_score <= 1)),
    add column if not exists travel_pace text
        check (travel_pace is null or travel_pace in ('relaxed', 'balanced', 'active')),
    add column if not exists climate_preference text
        check (climate_preference is null or climate_preference in ('cold', 'cool', 'mild', 'warm', 'no_preference')),
    add column if not exists comfort_preference text
        check (comfort_preference is null or comfort_preference in ('economy', 'standard', 'premium')),
    add column if not exists preferred_environment text
        check (preferred_environment is null or preferred_environment in ('urban', 'nature', 'mixed')),
    add column if not exists crowd_tolerance text
        check (crowd_tolerance is null or crowd_tolerance in ('low', 'medium', 'high')),
    add column if not exists planning_style text
        check (planning_style is null or planning_style in ('structured', 'flexible', 'spontaneous')),
    add column if not exists profile_revision integer not null default 0
        check (profile_revision >= 0),
    add column if not exists completed_at timestamptz;

-- Convert questionnaire_version from text (20261201120000) to integer version number.
alter table public.user_profiles
    alter column questionnaire_version type integer
    using case
        when questionnaire_version ~ '^[0-9]+$' then questionnaire_version::integer
        else null
    end;

alter table public.user_profiles
    add constraint user_profiles_questionnaire_version_check
        check (questionnaire_version is null or questionnaire_version >= 1);

-- Ensure any existing incomplete rows remain marked incomplete until v1 is submitted.
update public.user_profiles
set onboarding_completed = false
where onboarding_completed = true
  and (
      culture_score is null
      or nature_score is null
      or adventure_score is null
      or relaxation_score is null
      or gastronomy_score is null
      or nightlife_score is null
      or beach_score is null
      or winter_sports_score is null
      or travel_pace is null
      or climate_preference is null
      or comfort_preference is null
      or preferred_environment is null
      or crowd_tolerance is null
      or planning_style is null
      or questionnaire_version is null
      or profile_revision < 1
      or completed_at is null
  );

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
                and preferred_environment is not null
                and crowd_tolerance is not null
                and planning_style is not null
                and questionnaire_version is not null
                and profile_revision >= 1
                and completed_at is not null
            )
        );

-- Restrict client-side direct updates to computed scores; writes must go through the backend.
drop policy if exists "Users can update their own profile" on public.user_profiles;

-- Store raw questionnaire answers independently of derived scores and versioned per submission.
create table public.profile_answers (
    user_id               uuid        not null references public.user_profiles (user_id) on delete cascade,
    questionnaire_version integer     not null check (questionnaire_version >= 1),
    question_id           text        not null,
    option_id             text        not null,
    updated_at            timestamptz not null default timezone('utc', now()),
    primary key (user_id, questionnaire_version, question_id)
);

comment on table public.profile_answers is
    'Raw single-choice answers per user and questionnaire version, retained independently of derived profile scores.';

create trigger profile_answers_set_updated_at
    before update on public.profile_answers
    for each row execute function public.set_updated_at();

alter table public.profile_answers enable row level security;

create policy "Users can read their own profile answers"
    on public.profile_answers for select
    to authenticated
    using ((select auth.uid()) = user_id);
