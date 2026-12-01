-- Seed data for the destination catalog (Section 4). Applied after migrations.
--
-- Source of truth: docs/architecture/final-destination-catalog.md (35 destinations, decision D-01).
-- Keep this file, the catalog and the decision log in sync.
--
-- Coordinates are reference points for the city or resort centre. Geographic coverage areas
-- (especially for islands and resorts) are defined separately before POI collection.
-- planning_enabled stays false until POI coverage is validated (Specification §4.3).
--
-- Idempotent: re-running updates existing rows by slug instead of duplicating them.

insert into public.destinations
    (catalog_order, slug, name, country, country_code, primary_category, latitude, longitude, timezone)
values
    -- 1. City Break & Cultural Tourism (17)
    ( 1, 'paris',             'Paris',             'France',               'FR', 'city_break_cultural', 48.85661,    2.35222, 'Europe/Paris'),
    ( 2, 'rome',              'Rome',              'Italy',                'IT', 'city_break_cultural', 41.90278,   12.49637, 'Europe/Rome'),
    ( 3, 'barcelona',         'Barcelona',         'Spain',                'ES', 'city_break_cultural', 41.38740,    2.16860, 'Europe/Madrid'),
    ( 4, 'madrid',            'Madrid',            'Spain',                'ES', 'city_break_cultural', 40.41678,   -3.70379, 'Europe/Madrid'),
    ( 5, 'lisbon',            'Lisbon',            'Portugal',             'PT', 'city_break_cultural', 38.72225,   -9.13934, 'Europe/Lisbon'),
    ( 6, 'amsterdam',         'Amsterdam',         'Netherlands',          'NL', 'city_break_cultural', 52.36757,    4.90414, 'Europe/Amsterdam'),
    ( 7, 'prague',            'Prague',            'Czechia',              'CZ', 'city_break_cultural', 50.07554,   14.43780, 'Europe/Prague'),
    ( 8, 'vienna',            'Vienna',            'Austria',              'AT', 'city_break_cultural', 48.20817,   16.37382, 'Europe/Vienna'),
    ( 9, 'florence',          'Florence',          'Italy',                'IT', 'city_break_cultural', 43.76956,   11.25581, 'Europe/Rome'),
    (10, 'venice',            'Venice',            'Italy',                'IT', 'city_break_cultural', 45.44085,   12.31552, 'Europe/Rome'),
    (11, 'athens',            'Athens',            'Greece',               'GR', 'city_break_cultural', 37.98381,   23.72754, 'Europe/Athens'),
    (12, 'istanbul',          'Istanbul',          'Türkiye',              'TR', 'city_break_cultural', 41.00824,   28.97836, 'Europe/Istanbul'),
    (13, 'tokyo',             'Tokyo',             'Japan',                'JP', 'city_break_cultural', 35.67620,  139.65031, 'Asia/Tokyo'),
    (14, 'new-york-city',     'New York City',     'United States',        'US', 'city_break_cultural', 40.71278,  -74.00597, 'America/New_York'),
    (15, 'marrakech',         'Marrakech',         'Morocco',              'MA', 'city_break_cultural', 31.62947,   -7.98108, 'Africa/Casablanca'),
    (16, 'budapest',          'Budapest',          'Hungary',              'HU', 'city_break_cultural', 47.49791,   19.04023, 'Europe/Budapest'),
    (17, 'bucharest',         'Bucharest',         'Romania',              'RO', 'city_break_cultural', 44.42676,   26.10254, 'Europe/Bucharest'),

    -- 2. Beach & Seaside Tourism (11)
    (18, 'santorini',         'Santorini',         'Greece',               'GR', 'beach_seaside',       36.39320,   25.46151, 'Europe/Athens'),
    (19, 'palma-de-mallorca', 'Palma de Mallorca', 'Spain',                'ES', 'beach_seaside',       39.56958,    2.65016, 'Europe/Madrid'),
    (20, 'zakynthos',         'Zakynthos',         'Greece',               'GR', 'beach_seaside',       37.78700,   20.89990, 'Europe/Athens'),
    (21, 'antalya',           'Antalya',           'Türkiye',              'TR', 'beach_seaside',       36.89689,   30.71328, 'Europe/Istanbul'),
    (22, 'dubai',             'Dubai',             'United Arab Emirates', 'AE', 'beach_seaside',       25.20485,   55.27078, 'Asia/Dubai'),
    (23, 'mamaia',            'Mamaia',            'Romania',              'RO', 'beach_seaside',       44.24600,   28.62000, 'Europe/Bucharest'),
    (24, 'ibiza',             'Ibiza',             'Spain',                'ES', 'beach_seaside',       38.90674,    1.42063, 'Europe/Madrid'),
    (25, 'tenerife',          'Tenerife',          'Spain',                'ES', 'beach_seaside',       28.29156,  -16.62913, 'Atlantic/Canary'),
    (26, 'mykonos',           'Mykonos',           'Greece',               'GR', 'beach_seaside',       37.44670,   25.32890, 'Europe/Athens'),
    (27, 'miami',             'Miami',             'United States',        'US', 'beach_seaside',       25.76168,  -80.19179, 'America/New_York'),
    (28, 'punta-cana',        'Punta Cana',        'Dominican Republic',   'DO', 'beach_seaside',       18.58182,  -68.40431, 'America/Santo_Domingo'),

    -- 3. Mountain & Ski Tourism (4)
    (29, 'val-thorens',       'Val Thorens',       'France',               'FR', 'mountain_ski',        45.29790,    6.58000, 'Europe/Paris'),
    (30, 'cortina-dampezzo',  'Cortina d''Ampezzo', 'Italy',               'IT', 'mountain_ski',        46.54050,   12.13570, 'Europe/Rome'),
    (31, 'bansko',            'Bansko',            'Bulgaria',             'BG', 'mountain_ski',        41.83830,   23.48850, 'Europe/Sofia'),
    (32, 'poiana-brasov',     'Poiana Brașov',     'Romania',              'RO', 'mountain_ski',        45.59400,   25.55400, 'Europe/Bucharest'),

    -- 4. Nature & Adventure Tourism (3)
    (33, 'interlaken',        'Interlaken',        'Switzerland',          'CH', 'nature_adventure',    46.68630,    7.86320, 'Europe/Zurich'),
    (34, 'bled',              'Bled',              'Slovenia',             'SI', 'nature_adventure',    46.36830,   14.11460, 'Europe/Ljubljana'),
    (35, 'tromso',            'Tromsø',            'Norway',               'NO', 'nature_adventure',    69.64920,   18.95530, 'Europe/Oslo')
on conflict (slug) do update set
    catalog_order    = excluded.catalog_order,
    name             = excluded.name,
    country          = excluded.country,
    country_code     = excluded.country_code,
    primary_category = excluded.primary_category,
    latitude         = excluded.latitude,
    longitude        = excluded.longitude,
    timezone         = excluded.timezone;
