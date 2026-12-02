-- Itinerary items and trip cost estimates with owner-scoped RLS (VOY-49, VOY-89 / Spec §13.2).
-- Adds saved_at timestamp to public.trips and stores scheduled visits and cost breakdowns
-- persisted atomically when a traveler saves an itinerary.

alter table public.trips
    add column if not exists saved_at timestamptz;

create table public.itinerary_items (
    id                    uuid        primary key default extensions.gen_random_uuid(),
    trip_id               uuid        not null references public.trips (id) on delete cascade,
    poi_id                uuid        not null references public.points_of_interest (id) on delete restrict,
    scheduled_date        date        not null,
    time_slot             text        not null default 'morning' check (
        time_slot in ('morning', 'afternoon', 'evening')
    ),
    start_time            time        not null,
    end_time              time        not null,
    position              integer     not null check (position >= 1),
    opening_hours_status  text        not null default 'unknown' check (
        opening_hours_status in ('known', 'unknown', 'unverified')
    ),
    opening_hours_warning text,
    notes                 text,
    created_at            timestamptz not null default timezone('utc', now()),
    updated_at            timestamptz not null default timezone('utc', now()),
    constraint itinerary_items_time_order_check check (end_time > start_time),
    constraint itinerary_items_trip_day_position_unique unique (
        trip_id,
        scheduled_date,
        position
    )
);

comment on table public.itinerary_items is
    'Ordered, non-overlapping scheduled POI visits belonging to a saved or draft trip.';

create index itinerary_items_trip_schedule_idx
    on public.itinerary_items (trip_id, scheduled_date, start_time, position);

create index itinerary_items_poi_id_idx
    on public.itinerary_items (poi_id);

create trigger itinerary_items_set_updated_at
    before update on public.itinerary_items
    for each row execute function public.set_updated_at();

alter table public.itinerary_items enable row level security;

create policy "Users can read their own itinerary items"
    on public.itinerary_items for select
    to authenticated
    using (
        exists (
            select 1
            from public.trips t
            where t.id = trip_id
              and t.user_id = (select auth.uid())
        )
    );

create table public.trip_cost_estimates (
    trip_id              uuid           primary key references public.trips (id) on delete cascade,
    estimated_total_eur  numeric(12, 2) not null check (estimated_total_eur >= 0),
    cost_breakdown       jsonb          not null default '{}'::jsonb,
    warnings             jsonb          not null default '[]'::jsonb,
    exclusions           jsonb          not null default '[]'::jsonb,
    is_indicative        boolean        not null default true,
    calculated_at        timestamptz    not null default timezone('utc', now()),
    created_at           timestamptz    not null default timezone('utc', now()),
    updated_at           timestamptz    not null default timezone('utc', now())
);

comment on table public.trip_cost_estimates is
    'Indicative EUR cost breakdown and warnings calculated for a saved trip.';

create trigger trip_cost_estimates_set_updated_at
    before update on public.trip_cost_estimates
    for each row execute function public.set_updated_at();

alter table public.trip_cost_estimates enable row level security;

create policy "Users can read their own trip cost estimates"
    on public.trip_cost_estimates for select
    to authenticated
    using (
        exists (
            select 1
            from public.trips t
            where t.id = trip_id
              and t.user_id = (select auth.uid())
        )
    );
