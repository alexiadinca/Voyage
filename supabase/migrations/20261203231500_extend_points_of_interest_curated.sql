-- Extend points_of_interest for multi-source curated places (VOY-18 / VOY-65).
-- Supports OpenStreetMap sights ranked with Wikidata and Google Maps food/nightlife
-- keyed by (destination_slug, source, source_id) so re-imports update rows in place.

-- Clear rows from the first OSM-only import before tightening the new source key.
delete from public.points_of_interest;

alter table public.points_of_interest
    add column source_id text,
    add column price_level smallint check (price_level between 1 and 4),
    add column rating numeric(2, 1) check (rating between 0 and 5),
    add column review_count integer check (review_count >= 0),
    add column popularity_score numeric(5, 4) check (popularity_score between 0 and 1),
    add column is_hidden_gem boolean not null default false,
    add column wikidata_id text,
    add column wikipedia_url text,
    add column google_maps_url text,
    add column image_url text,
    add column image_attribution text;

update public.points_of_interest
set source_id = osm_type || '/' || osm_id::text
where source_id is null
  and osm_type is not null
  and osm_id is not null;

alter table public.points_of_interest
    alter column source_id set not null,
    alter column osm_type drop not null,
    alter column osm_id drop not null,
    add constraint points_of_interest_source_id_nonempty_check check (length(trim(source_id)) > 0),
    add constraint points_of_interest_osm_identity_check check (
        (source = 'openstreetmap_overpass' and osm_type is not null and osm_id is not null)
        or (source <> 'openstreetmap_overpass' and (osm_type is null) = (osm_id is null))
    );

alter table public.points_of_interest
    drop constraint points_of_interest_source_unique;

alter table public.points_of_interest
    add constraint points_of_interest_source_unique
    unique (destination_slug, source, source_id);

create index points_of_interest_destination_popularity_idx
    on public.points_of_interest (destination_slug, popularity_score desc nulls last);

comment on table public.points_of_interest is
    'Offline-imported curated POIs per destination from OpenStreetMap/Wikidata and Google Maps.';
