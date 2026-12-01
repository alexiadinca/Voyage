-- User profiles (Technical Specification §13.2–13.5).
-- Supabase Auth owns identities and credentials (auth.users); this table holds the travel profile
-- for each user. A row is created automatically when a user registers.

create table public.user_profiles (
    user_id               uuid primary key references auth.users (id) on delete cascade,
    interest_scores       jsonb       not null default '{}'::jsonb,
    profile_preferences   jsonb       not null default '{}'::jsonb,
    onboarding_completed  boolean     not null default false,
    questionnaire_version text,
    created_at            timestamptz not null default now(),
    updated_at            timestamptz not null default now()
);

comment on table public.user_profiles is
    'One travel preference profile per authenticated user. Created on sign-up, filled by onboarding.';

-- Keep updated_at current on every update.
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

create trigger user_profiles_set_updated_at
    before update on public.user_profiles
    for each row execute function public.set_updated_at();

-- Create an empty profile for every new Supabase Auth user.
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    insert into public.user_profiles (user_id)
    values (new.id)
    on conflict (user_id) do nothing;
    return new;
end;
$$;

create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- Row Level Security: users can read and update only their own profile.
-- Rows are created by the trigger above and removed with the auth user (on delete cascade).
alter table public.user_profiles enable row level security;

create policy "Users can read their own profile"
    on public.user_profiles for select
    to authenticated
    using ((select auth.uid()) = user_id);

create policy "Users can update their own profile"
    on public.user_profiles for update
    to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

-- Backfill profiles for users who registered before this migration.
insert into public.user_profiles (user_id)
select id from auth.users
on conflict (user_id) do nothing;
