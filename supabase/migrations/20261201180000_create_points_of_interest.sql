-- Points of interest catalog and destination POI coverage (VOY-18 / Spec §6.3, §13.2).
-- Uses (destination_slug, osm_type, osm_id) as the natural source key so repeated offline
-- imports update existing rows without changing total counts.

create table public.points_of_interest (
    id                      uuid          primary key default extensions.gen_random_uuid(),
    destination_id          uuid,
    destination_slug        text          not null,
    osm_type                text          not null check (osm_type in ('node', 'way', 'relation')),
    osm_id                  bigint        not null check (osm_id > 0),
    name                    text          not null,
    category                text          not null check (
        category in (
            'museum',
            'landmark',
            'park',
            'restaurant',
            'cafe',
            'nature',
            'adventure',
            'entertainment',
            'nightlife',
            'other'
        )
    ),
    interest_tags           text[]        not null default '{}'::text[],
    latitude                double precision not null check (latitude between -90 and 90),
    longitude               double precision not null check (longitude between -180 and 180),
    description             text,
    admission_cost_eur      numeric(10, 2) check (admission_cost_eur is null or admission_cost_eur >= 0),
    admission_fee_status    text          not null default 'unknown' check (
        admission_fee_status in ('free', 'known_amount', 'paid_unknown_amount', 'unknown')
    ),
    opening_hours           text,
    website                 text,
    visit_duration_minutes  integer       not null check (visit_duration_minutes > 0),
    indoor_outdoor          text          not null default 'unknown' check (
        indoor_outdoor in ('indoor', 'outdoor', 'mixed', 'unknown')
    ),
    source                  text          not null default 'openstreetmap_overpass',
    source_attribution      text          not null default 'Data © OpenStreetMap contributors (ODbL)',
    source_imported_at      timestamptz   not null default timezone('utc', now()),
    source_tags             jsonb         not null default '{}'::jsonb,
    curated_estimates       jsonb         not null default '{}'::jsonb,
    verification_status     text          not null default 'auto_validated' check (
        verification_status in ('unverified', 'auto_validated', 'manually_verified')
    ),
    created_at              timestamptz   not null default timezone('utc', now()),
    updated_at              timestamptz   not null default timezone('utc', now()),
    constraint points_of_interest_source_unique unique (destination_slug, osm_type, osm_id)
);

comment on table public.points_of_interest is
    'Offline-imported OpenStreetMap POIs per destination. Imported facts and provenance are stored separately from curated estimates.';

create index points_of_interest_destination_slug_idx
    on public.points_of_interest (destination_slug);

create index points_of_interest_destination_category_idx
    on public.points_of_interest (destination_slug, category);

create index points_of_interest_destination_id_idx
    on public.points_of_interest (destination_id)
    where destination_id is not null;

create trigger points_of_interest_set_updated_at
    before update on public.points_of_interest
    for each row execute function public.set_updated_at();

-- Attach foreign key to public.destinations automatically if VOY-17 has already been applied.
do $$
begin
    if to_regclass('public.destinations') is not null then
        alter table public.points_of_interest
            add constraint points_of_interest_destination_id_fkey
            foreign key (destination_id)
            references public.destinations (id)
            on delete cascade;
    end if;
end;
$$;

-- Tracks per-destination POI coverage and full-planning eligibility (>= 30 usable POIs).
create table public.destination_poi_coverage (
    destination_slug            text        primary key,
    destination_id              uuid,
    usable_poi_count            integer     not null default 0 check (usable_poi_count >= 0),
    eligible_for_full_planning  boolean     not null default false,
    category_counts             jsonb       not null default '{}'::jsonb,
    manual_verification_status  text        not null default 'pending' check (
        manual_verification_status in ('pending', 'verified')
    ),
    manual_verification_notes   text,
    last_imported_at            timestamptz not null default timezone('utc', now()),
    created_at                  timestamptz not null default timezone('utc', now()),
    updated_at                  timestamptz not null default timezone('utc', now())
);

comment on table public.destination_poi_coverage is
    'Published POI coverage summary and full-planning eligibility per destination (VOY-66).';

create trigger destination_poi_coverage_set_updated_at
    before update on public.destination_poi_coverage
    for each row execute function public.set_updated_at();

-- Row Level Security: catalog data is publicly readable and writable only by backend import roles.
alter table public.points_of_interest enable row level security;
alter table public.destination_poi_coverage enable row level security;

create policy "Anyone can read points of interest"
    on public.points_of_interest for select
    to anon, authenticated
    using (true);

create policy "Anyone can read destination POI coverage"
    on public.destination_poi_coverage for select
    to anon, authenticated
    using (true);
