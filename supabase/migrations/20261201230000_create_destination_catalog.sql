-- Destination catalog, feature scores, and monthly climate normals (VOY-17, VOY-61).
-- Defines public.destinations, public.destination_features, and public.destination_monthly_climate
-- with public read-only RLS policies and attaches foreign keys from VOY-18 POI tables if present.

create table public.destinations (
    id                    uuid              primary key default extensions.gen_random_uuid(),
    slug                  text              not null unique,
    city                  text              not null,
    country               text              not null,
    primary_category      text              not null check (
        primary_category in (
            'city_break_cultural',
            'beach_seaside',
            'mountain_ski',
            'nature_adventure'
        )
    ),
    latitude              double precision  not null check (latitude between -90 and 90),
    longitude             double precision  not null check (longitude between -180 and 180),
    timezone              text              not null,
    description           text              not null,
    supported_categories  text[]            not null default '{}'::text[],
    active                boolean           not null default true,
    created_at            timestamptz       not null default timezone('utc', now()),
    updated_at            timestamptz       not null default timezone('utc', now())
);

comment on table public.destinations is
    'Supported Voyage destinations across City Break, Beach, Mountain & Ski, and Nature & Adventure categories.';

create index destinations_primary_category_idx
    on public.destinations (primary_category);

create index destinations_active_idx
    on public.destinations (active);

create trigger destinations_set_updated_at
    before update on public.destinations
    for each row execute function public.set_updated_at();

create table public.destination_features (
    destination_id              uuid           primary key references public.destinations (id) on delete cascade,
    culture_score               numeric(5, 4)  not null check (culture_score >= 0 and culture_score <= 1),
    nature_score                numeric(5, 4)  not null check (nature_score >= 0 and nature_score <= 1),
    adventure_score             numeric(5, 4)  not null check (adventure_score >= 0 and adventure_score <= 1),
    relaxation_score            numeric(5, 4)  not null check (relaxation_score >= 0 and relaxation_score <= 1),
    gastronomy_score            numeric(5, 4)  not null check (gastronomy_score >= 0 and gastronomy_score <= 1),
    nightlife_score             numeric(5, 4)  not null check (nightlife_score >= 0 and nightlife_score <= 1),
    beach_score                 numeric(5, 4)  not null check (beach_score >= 0 and beach_score <= 1),
    winter_sports_score         numeric(5, 4)  not null check (winter_sports_score >= 0 and winter_sports_score <= 1),
    interest_category_scores    jsonb          not null default '{}'::jsonb,
    indicative_daily_cost_eur   numeric(10, 2) not null check (indicative_daily_cost_eur > 0),
    accommodation_economy_eur   numeric(10, 2) not null check (accommodation_economy_eur > 0),
    accommodation_standard_eur  numeric(10, 2) not null check (accommodation_standard_eur > 0),
    accommodation_premium_eur   numeric(10, 2) not null check (accommodation_premium_eur > 0),
    daily_food_eur              numeric(10, 2) not null check (daily_food_eur > 0),
    daily_local_transport_eur   numeric(10, 2) not null check (daily_local_transport_eur >= 0),
    affordability_indicators    jsonb          not null default '{}'::jsonb,
    crowding_index              numeric(5, 4)  not null check (crowding_index >= 0 and crowding_index <= 1),
    created_at                  timestamptz    not null default timezone('utc', now()),
    updated_at                  timestamptz    not null default timezone('utc', now()),
    constraint destination_features_accommodation_order_check check (
        accommodation_economy_eur <= accommodation_standard_eur
        and accommodation_standard_eur <= accommodation_premium_eur
    )
);

comment on table public.destination_features is
    'Eight interest suitability scores, EUR indicative cost references, and crowding indicators per destination.';

create trigger destination_features_set_updated_at
    before update on public.destination_features
    for each row execute function public.set_updated_at();

create table public.destination_monthly_climate (
    destination_id            uuid          not null references public.destinations (id) on delete cascade,
    month                     smallint      not null check (month between 1 and 12),
    avg_temp_c                numeric(5, 2) not null,
    avg_precipitation_mm      numeric(6, 2) not null check (avg_precipitation_mm >= 0),
    rainy_days                numeric(4, 1) not null check (rainy_days >= 0 and rainy_days <= 31),
    precipitation_indicators  jsonb         not null default '{}'::jsonb,
    created_at                timestamptz   not null default timezone('utc', now()),
    updated_at                timestamptz   not null default timezone('utc', now()),
    primary key (destination_id, month)
);

comment on table public.destination_monthly_climate is
    'Historical monthly temperature and precipitation characteristics for each destination.';

create trigger destination_monthly_climate_set_updated_at
    before update on public.destination_monthly_climate
    for each row execute function public.set_updated_at();

-- Attach foreign keys from VOY-18 POI tables if they already exist without the constraint.
do $$
begin
    if to_regclass('public.points_of_interest') is not null
        and not exists (
            select 1
            from pg_constraint
            where conname = 'points_of_interest_destination_id_fkey'
              and conrelid = 'public.points_of_interest'::regclass
        ) then
        alter table public.points_of_interest
            add constraint points_of_interest_destination_id_fkey
            foreign key (destination_id)
            references public.destinations (id)
            on delete cascade;
    end if;

    if to_regclass('public.destination_poi_coverage') is not null
        and not exists (
            select 1
            from pg_constraint
            where conname = 'destination_poi_coverage_destination_id_fkey'
              and conrelid = 'public.destination_poi_coverage'::regclass
        ) then
        alter table public.destination_poi_coverage
            add constraint destination_poi_coverage_destination_id_fkey
            foreign key (destination_id)
            references public.destinations (id)
            on delete cascade;
    end if;
end;
$$;

-- Row Level Security: destination catalog is publicly readable and writable only by backend/seed roles.
alter table public.destinations enable row level security;
alter table public.destination_features enable row level security;
alter table public.destination_monthly_climate enable row level security;

create policy "Anyone can read destinations"
    on public.destinations for select
    to anon, authenticated
    using (true);

create policy "Anyone can read destination features"
    on public.destination_features for select
    to anon, authenticated
    using (true);

create policy "Anyone can read destination monthly climate"
    on public.destination_monthly_climate for select
    to anon, authenticated
    using (true);
