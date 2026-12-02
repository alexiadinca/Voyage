-- Trip POI shortlist selections and pins (VOY-22, VOY-77, VOY-49 / Spec §13.2).
-- Stores user-selected and pinned POIs per trip draft with owner-scoped RLS via public.trips.

create table public.trip_poi_selections (
    trip_id           uuid        not null references public.trips (id) on delete cascade,
    poi_id            uuid        not null references public.points_of_interest (id) on delete cascade,
    selected_by_user  boolean     not null default true,
    pinned            boolean     not null default false,
    created_at        timestamptz not null default timezone('utc', now()),
    updated_at        timestamptz not null default timezone('utc', now()),
    primary key (trip_id, poi_id),
    constraint trip_poi_selections_pinned_requires_selected_check check (
        not pinned or selected_by_user
    )
);

comment on table public.trip_poi_selections is
    'User-curated POI shortlist selections and pinned priority visits per trip.';

create index trip_poi_selections_poi_id_idx
    on public.trip_poi_selections (poi_id);

create index trip_poi_selections_trip_pinned_idx
    on public.trip_poi_selections (trip_id, pinned)
    where pinned = true;

create trigger trip_poi_selections_set_updated_at
    before update on public.trip_poi_selections
    for each row execute function public.set_updated_at();

-- Row Level Security: users can read selections only for trips they own; writes go through FastAPI.
alter table public.trip_poi_selections enable row level security;

create policy "Users can read their own trip POI selections"
    on public.trip_poi_selections for select
    to authenticated
    using (
        exists (
            select 1
            from public.trips t
            where t.id = trip_id
              and t.user_id = (select auth.uid())
        )
    );
