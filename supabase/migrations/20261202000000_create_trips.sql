-- Trip drafts and effective trip preferences (VOY-16, VOY-58, VOY-59).
-- Stores user-owned trip drafts with validated date windows, computed days and per-person budget,
-- optional per-trip preference overrides, and snapshot of effective preferences.

create table public.trips (
    id                      uuid           primary key default extensions.gen_random_uuid(),
    user_id                 uuid           not null references auth.users (id) on delete cascade,
    destination_id          uuid,
    start_date              date           not null,
    end_date                date           not null,
    trip_days               integer        not null check (trip_days >= 1),
    total_budget_eur        numeric(12, 2) not null check (total_budget_eur > 0),
    traveler_count          integer        not null check (traveler_count >= 1),
    budget_per_person_eur   numeric(12, 2) not null check (budget_per_person_eur > 0),
    status                  text           not null default 'draft' check (
        status in ('draft', 'saved', 'archived')
    ),
    preference_overrides    jsonb          not null default '{}'::jsonb,
    effective_preferences   jsonb          not null default '{}'::jsonb,
    profile_revision        integer        check (profile_revision is null or profile_revision >= 0),
    created_at              timestamptz    not null default timezone('utc', now()),
    updated_at              timestamptz    not null default timezone('utc', now()),
    constraint trips_dates_order_check check (end_date >= start_date),
    constraint trips_days_matches_dates_check check (trip_days = (end_date - start_date) + 1)
);

comment on table public.trips is
    'User-owned trip drafts and saved trips with computed duration, per-person budget, and effective preferences.';

-- Attach foreign key to public.destinations if VOY-17 has been applied.
do $$
begin
    if to_regclass('public.destinations') is not null
        and not exists (
            select 1
            from pg_constraint
            where conname = 'trips_destination_id_fkey'
              and conrelid = 'public.trips'::regclass
        ) then
        alter table public.trips
            add constraint trips_destination_id_fkey
            foreign key (destination_id)
            references public.destinations (id)
            on delete restrict;
    end if;
end;
$$;

create index trips_user_id_created_at_idx
    on public.trips (user_id, created_at desc);

create index trips_user_id_status_idx
    on public.trips (user_id, status);

create index trips_destination_id_idx
    on public.trips (destination_id)
    where destination_id is not null;

create trigger trips_set_updated_at
    before update on public.trips
    for each row execute function public.set_updated_at();

-- Row Level Security: users can only read their own trips; writes go through FastAPI validation.
alter table public.trips enable row level security;

create policy "Users can read their own trips"
    on public.trips for select
    to authenticated
    using ((select auth.uid()) = user_id);
