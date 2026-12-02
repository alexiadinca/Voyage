-- Destination ratings and self-contained ranking training examples (VOY-135 / Spec §5.3–5.4).
-- destination_ratings holds the current state shown to the user.
-- ml_destination_examples is the append-only history used to train the destination ranking model.

create table public.destination_ratings (
    user_id         uuid        not null references public.user_profiles (user_id) on delete cascade,
    destination_id  uuid        not null references public.destinations (id) on delete cascade,
    answer          text        not null check (
        answer in ('visited', 'want_to_go', 'not_for_me', 'no_opinion')
    ),
    stars           smallint,
    season          text        check (season in ('spring', 'summer', 'autumn', 'winter')),
    top_rank        smallint,
    updated_at      timestamptz not null default timezone('utc', now()),
    primary key (user_id, destination_id),
    -- A CHECK passes when it evaluates to NULL, so the stars test must be explicit about NULL.
    constraint destination_ratings_visit_details_check check (
        (answer = 'visited' and stars is not null and stars between 1 and 5)
        or (answer <> 'visited' and stars is null and season is null)
    ),
    constraint destination_ratings_top_rank_check check (
        top_rank is null
        or (top_rank between 1 and 5 and answer in ('visited', 'want_to_go'))
    ),
    -- Deferred to commit so that ranks can be swapped inside one transaction.
    constraint destination_ratings_user_top_rank_key
        unique (user_id, top_rank) deferrable initially deferred
);

comment on table public.destination_ratings is
    'Current destination answer and optional top-five rank per user. Written only by the backend.';

create index destination_ratings_destination_id_idx
    on public.destination_ratings (destination_id);

create trigger destination_ratings_set_updated_at
    before update on public.destination_ratings
    for each row execute function public.set_updated_at();

create table public.ml_destination_examples (
    id                               bigint        generated always as identity primary key,
    -- clock_timestamp() instead of now(): now() is the transaction start, so a transaction that
    -- waited for a lock would be stamped earlier than the one that it waited for.
    created_at                       timestamptz   not null default clock_timestamp(),

    -- Plain UUID on purpose: account deletion removes these rows explicitly (VOY-133).
    user_id                          uuid          not null,
    profile_revision                 integer       not null check (profile_revision >= 1),
    questionnaire_version            integer       not null check (questionnaire_version >= 1),

    -- Profile snapshot
    user_culture_score               numeric(5, 4) not null,
    user_nature_score                numeric(5, 4) not null,
    user_adventure_score             numeric(5, 4) not null,
    user_relaxation_score            numeric(5, 4) not null,
    user_gastronomy_score            numeric(5, 4) not null,
    user_nightlife_score             numeric(5, 4) not null,
    user_beach_score                 numeric(5, 4) not null,
    user_winter_sports_score         numeric(5, 4) not null,
    user_travel_pace                 text          not null,
    user_climate_preference          text          not null,
    user_comfort_preference          text          not null,
    user_preferred_environment       text          not null,
    user_crowd_tolerance             text          not null,
    user_planning_style              text          not null,

    -- Destination identity
    destination_id                   uuid          not null
        references public.destinations (id) on delete restrict,
    destination_slug                 text          not null,

    -- Destination snapshot
    dest_primary_category            text           not null,
    dest_culture_score               numeric(5, 4)  not null,
    dest_nature_score                numeric(5, 4)  not null,
    dest_adventure_score             numeric(5, 4)  not null,
    dest_relaxation_score            numeric(5, 4)  not null,
    dest_gastronomy_score            numeric(5, 4)  not null,
    dest_nightlife_score             numeric(5, 4)  not null,
    dest_beach_score                 numeric(5, 4)  not null,
    dest_winter_sports_score         numeric(5, 4)  not null,
    dest_crowding_index              numeric(5, 4)  not null,
    dest_indicative_daily_cost_eur   numeric(10, 2) not null,
    dest_accommodation_economy_eur   numeric(10, 2) not null,
    dest_accommodation_standard_eur  numeric(10, 2) not null,
    dest_accommodation_premium_eur   numeric(10, 2) not null,
    dest_daily_food_eur              numeric(10, 2) not null,
    dest_daily_local_transport_eur   numeric(10, 2) not null,
    dest_year_avg_temp_c             numeric(7, 4)  not null,
    dest_year_avg_rainy_days         numeric(7, 4)  not null,

    -- Seasonal snapshot
    season_avg_temp_c                numeric(7, 4),
    season_avg_rainy_days            numeric(7, 4),

    -- Raw response
    answer                           text           not null check (
        answer in ('visited', 'want_to_go', 'not_for_me', 'no_opinion')
    ),
    stars                            smallint,
    season                           text           check (
        season in ('spring', 'summer', 'autumn', 'winter')
    ),
    top_rank                         smallint,

    -- Derived target
    label                            smallint       check (label between 0 and 100),
    sample_weight                    numeric(3, 2)  check (sample_weight > 0 and sample_weight <= 1),
    label_source                     text           check (label_source in ('top5', 'visit', 'wish')),
    label_version                    integer        not null check (label_version >= 1),

    constraint ml_destination_examples_visit_details_check check (
        (answer = 'visited' and stars is not null and stars between 1 and 5)
        or (answer <> 'visited' and stars is null and season is null)
    ),
    constraint ml_destination_examples_top_rank_check check (
        top_rank is null
        or (top_rank between 1 and 5 and answer in ('visited', 'want_to_go'))
    ),
    constraint ml_destination_examples_season_values_check check (
        (season is null and season_avg_temp_c is null and season_avg_rainy_days is null)
        or (
            season is not null
            and season_avg_temp_c is not null
            and season_avg_rainy_days is not null
        )
    ),
    constraint ml_destination_examples_label_complete_check check (
        (label is null and sample_weight is null and label_source is null)
        or (label is not null and sample_weight is not null and label_source is not null)
    ),
    constraint ml_destination_examples_no_opinion_unlabeled_check check (
        answer <> 'no_opinion' or label is null
    )
);

comment on table public.ml_destination_examples is
    'Self-contained training examples for the destination ranking model. Newest row per (user_id, destination_id) wins; exclude NULL labels only after that selection.';

-- Newest example per (user_id, destination_id).
create index ml_destination_examples_latest_idx
    on public.ml_destination_examples (user_id, destination_id, created_at desc, id desc);

create index ml_destination_examples_destination_id_idx
    on public.ml_destination_examples (destination_id);

-- Row Level Security: users read their own ratings; all writes go through FastAPI.
alter table public.destination_ratings enable row level security;

create policy "Users can read their own destination ratings"
    on public.destination_ratings for select
    to authenticated
    using ((select auth.uid()) = user_id);

-- No client policies: only the backend may access training examples.
alter table public.ml_destination_examples enable row level security;

revoke all on table public.ml_destination_examples from anon, authenticated;
