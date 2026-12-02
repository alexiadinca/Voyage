-- Place tags the traveler enjoys (VOY-136).
-- Current selection only. These columns are not part of user_profiles_completed_fields_check
-- and saving them does not change profile_revision.
-- Clients have no update policy on public.user_profiles (dropped in 20261201180000), so tags are
-- written only by the backend, which validates them against backend/app/data/tags/.

alter table public.user_profiles
    add column if not exists place_tags text[] not null default '{}',
    add column if not exists place_tags_version integer,
    add column if not exists place_tags_updated_at timestamptz;

comment on column public.user_profiles.place_tags is
    'Ids of the place tags the user enjoys, from the versioned backend tag file.';
comment on column public.user_profiles.place_tags_version is
    'Version of the tag set the current selection was saved against.';
comment on column public.user_profiles.place_tags_updated_at is
    'When the user last saved their place tags.';
