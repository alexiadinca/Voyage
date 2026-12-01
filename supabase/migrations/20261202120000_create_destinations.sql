-- Destination catalog (Technical Specification §4.1, §13.2; decision D-01).
-- One row per supported destination in docs/architecture/final-destination-catalog.md.
-- Rows are loaded by supabase/seed.sql. Feature scores, affordability, monthly climate and POIs
-- live in their own tables (VOY-61 and later tasks).

create table public.destinations (
    id                uuid primary key default gen_random_uuid(),
    slug              text        not null unique
                                  check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    -- Position in the final destination catalog (1–35); keeps a stable, documented order.
    catalog_order     smallint    not null unique check (catalog_order > 0),
    name              text        not null,
    country           text        not null,
    country_code      char(2)     not null check (country_code ~ '^[A-Z]{2}$'),
    primary_category  text        not null
                                  check (primary_category in (
                                      'city_break_cultural',
                                      'beach_seaside',
                                      'mountain_ski',
                                      'nature_adventure'
                                  )),
    -- Reference point (city or resort centre). Coverage areas are defined before POI import.
    latitude          numeric(8, 5) not null check (latitude between -90 and 90),
    longitude         numeric(8, 5) not null check (longitude between -180 and 180),
    timezone          text        not null,
    -- Listed in the catalog and shown in the destination selector.
    active            boolean     not null default true,
    -- Enabled for complete trip planning only after POI coverage is validated (§4.3, VOY-66).
    planning_enabled  boolean     not null default false,
    created_at        timestamptz not null default now(),
    updated_at        timestamptz not null default now()
);

comment on table public.destinations is
    'Supported PoC destinations (decision D-01). Publicly readable; written only by seeds and import jobs.';

create trigger destinations_set_updated_at
    before update on public.destinations
    for each row execute function public.set_updated_at();

-- Catalog data is public to read and writable only by privileged processes (§13.5).
-- No insert/update/delete policies: only the service role and migrations/seeds can write.
alter table public.destinations enable row level security;

create policy "Destinations are readable by everyone"
    on public.destinations for select
    to anon, authenticated
    using (true);
