-- Destination picks done flag (VOY-143, part of VOY-142).
-- Set by the backend the first time the traveler saves their three lists of five destination picks
-- (PUT /api/v1/profile/destination-picks) and never cleared afterwards, so retaking the
-- questionnaire does not ask for the picks again. GET /api/v1/profile exposes it as
-- destination_picks_completed.
-- Not part of user_profiles_completed_fields_check, and saving it does not change profile_revision.

alter table public.user_profiles
    add column if not exists destination_picks_completed_at timestamptz;

comment on column public.user_profiles.destination_picks_completed_at is
    'When the traveler first saved their top 5, also-liked 5 and least-appealing 5 destinations.';
