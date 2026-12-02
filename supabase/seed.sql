-- Idempotent seed data for the 35 supported Voyage destinations (VOY-17, VOY-61).
-- Re-running preserves existing destination UUIDs and updates catalog metadata safely.

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '85f3c61e-e0b5-5682-bac6-8c9312390c0c'::uuid,
    'paris',
    'Paris',
    'France',
    'city_break_cultural',
    48.8566,
    2.3522,
    'Europe/Paris',
    'Grand boulevards, world-class museums, riverside walks, and historic neighborhoods across the Seine.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'paris'),
    0.9600,
    0.3500,
    0.3000,
    0.5500,
    0.9400,
    0.8000,
    0.0000,
    0.0000,
    '{"culture": 0.96, "nature": 0.35, "adventure": 0.3, "relaxation": 0.55, "gastronomy": 0.94, "nightlife": 0.8, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    237.00,
    95.00,
    165.00,
    320.00,
    58.00,
    14.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 237.0, "accommodation_economy_eur": 95.0, "accommodation_standard_eur": 165.0, "accommodation_premium_eur": 320.0, "daily_food_eur": 58.0, "daily_local_transport_eur": 14.0, "crowding_index": 0.88}'::jsonb,
    0.8800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'paris'), 1, 4.90, 51.00, 10.2, '{"avg_precipitation_mm": 51.0, "rainy_days": 10.2}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 2, 5.60, 41.00, 8.9, '{"avg_precipitation_mm": 41.0, "rainy_days": 8.9}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 3, 8.80, 48.00, 9.6, '{"avg_precipitation_mm": 48.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 4, 11.50, 52.00, 9.2, '{"avg_precipitation_mm": 52.0, "rainy_days": 9.2}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 5, 15.20, 63.00, 9.8, '{"avg_precipitation_mm": 63.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 6, 18.40, 54.00, 8.3, '{"avg_precipitation_mm": 54.0, "rainy_days": 8.3}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 7, 20.50, 62.00, 7.6, '{"avg_precipitation_mm": 62.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 8, 20.20, 53.00, 7.2, '{"avg_precipitation_mm": 53.0, "rainy_days": 7.2}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 9, 16.70, 49.00, 7.6, '{"avg_precipitation_mm": 49.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 10, 12.60, 62.00, 9.8, '{"avg_precipitation_mm": 62.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 11, 8.10, 51.00, 10.1, '{"avg_precipitation_mm": 51.0, "rainy_days": 10.1}'::jsonb),
    ((select id from public.destinations where slug = 'paris'), 12, 5.50, 58.00, 10.8, '{"avg_precipitation_mm": 58.0, "rainy_days": 10.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'ab14e530-a43e-5cf8-aee3-436001350d84'::uuid,
    'rome',
    'Rome',
    'Italy',
    'city_break_cultural',
    41.9028,
    12.4964,
    'Europe/Rome',
    'Ancient monuments, Renaissance piazzas, neighborhood trattorias, and sunlit hillside gardens.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'rome'),
    0.9800,
    0.3200,
    0.2800,
    0.5200,
    0.9400,
    0.7200,
    0.1500,
    0.0000,
    '{"culture": 0.98, "nature": 0.32, "adventure": 0.28, "relaxation": 0.52, "gastronomy": 0.94, "nightlife": 0.72, "beach": 0.15, "winter_sports": 0.0}'::jsonb,
    205.00,
    80.00,
    145.00,
    280.00,
    50.00,
    10.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 205.0, "accommodation_economy_eur": 80.0, "accommodation_standard_eur": 145.0, "accommodation_premium_eur": 280.0, "daily_food_eur": 50.0, "daily_local_transport_eur": 10.0, "crowding_index": 0.9}'::jsonb,
    0.9000
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'rome'), 1, 7.80, 67.00, 7.4, '{"avg_precipitation_mm": 67.0, "rainy_days": 7.4}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 2, 8.50, 73.00, 7.5, '{"avg_precipitation_mm": 73.0, "rainy_days": 7.5}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 3, 11.10, 58.00, 6.9, '{"avg_precipitation_mm": 58.0, "rainy_days": 6.9}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 4, 13.80, 66.00, 6.8, '{"avg_precipitation_mm": 66.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 5, 18.10, 48.00, 5.0, '{"avg_precipitation_mm": 48.0, "rainy_days": 5.0}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 6, 22.30, 22.00, 2.8, '{"avg_precipitation_mm": 22.0, "rainy_days": 2.8}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 7, 25.10, 19.00, 1.8, '{"avg_precipitation_mm": 19.0, "rainy_days": 1.8}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 8, 25.00, 25.00, 2.3, '{"avg_precipitation_mm": 25.0, "rainy_days": 2.3}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 9, 21.30, 69.00, 5.1, '{"avg_precipitation_mm": 69.0, "rainy_days": 5.1}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 10, 16.90, 105.00, 7.5, '{"avg_precipitation_mm": 105.0, "rainy_days": 7.5}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 11, 12.30, 112.00, 9.1, '{"avg_precipitation_mm": 112.0, "rainy_days": 9.1}'::jsonb),
    ((select id from public.destinations where slug = 'rome'), 12, 8.80, 94.00, 8.4, '{"avg_precipitation_mm": 94.0, "rainy_days": 8.4}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '9989482c-4940-5cd1-b5da-3e79648b7237'::uuid,
    'barcelona',
    'Barcelona',
    'Spain',
    'city_break_cultural',
    41.3874,
    2.1686,
    'Europe/Madrid',
    'Modernist architecture, Gothic alleys, Mediterranean city beaches, and lively tapas bars.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'barcelona'),
    0.8000,
    0.4500,
    0.4800,
    0.6500,
    0.8800,
    0.8800,
    0.6800,
    0.0000,
    '{"culture": 0.8, "nature": 0.45, "adventure": 0.48, "relaxation": 0.65, "gastronomy": 0.88, "nightlife": 0.88, "beach": 0.68, "winter_sports": 0.0}'::jsonb,
    207.00,
    82.00,
    148.00,
    285.00,
    48.00,
    11.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 207.0, "accommodation_economy_eur": 82.0, "accommodation_standard_eur": 148.0, "accommodation_premium_eur": 285.0, "daily_food_eur": 48.0, "daily_local_transport_eur": 11.0, "crowding_index": 0.86}'::jsonb,
    0.8600
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'barcelona'), 1, 9.80, 43.00, 4.5, '{"avg_precipitation_mm": 43.0, "rainy_days": 4.5}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 2, 10.40, 32.00, 3.8, '{"avg_precipitation_mm": 32.0, "rainy_days": 3.8}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 3, 12.50, 41.00, 4.7, '{"avg_precipitation_mm": 41.0, "rainy_days": 4.7}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 4, 14.80, 46.00, 5.4, '{"avg_precipitation_mm": 46.0, "rainy_days": 5.4}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 5, 18.10, 49.00, 5.1, '{"avg_precipitation_mm": 49.0, "rainy_days": 5.1}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 6, 21.90, 31.00, 3.5, '{"avg_precipitation_mm": 31.0, "rainy_days": 3.5}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 7, 24.80, 25.00, 2.6, '{"avg_precipitation_mm": 25.0, "rainy_days": 2.6}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 8, 25.00, 42.00, 4.1, '{"avg_precipitation_mm": 42.0, "rainy_days": 4.1}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 9, 22.10, 78.00, 5.6, '{"avg_precipitation_mm": 78.0, "rainy_days": 5.6}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 10, 18.20, 88.00, 6.3, '{"avg_precipitation_mm": 88.0, "rainy_days": 6.3}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 11, 13.60, 54.00, 4.9, '{"avg_precipitation_mm": 54.0, "rainy_days": 4.9}'::jsonb),
    ((select id from public.destinations where slug = 'barcelona'), 12, 10.60, 42.00, 4.3, '{"avg_precipitation_mm": 42.0, "rainy_days": 4.3}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '5a7710f2-419f-539c-bbd3-4e82ac9b49f0'::uuid,
    'madrid',
    'Madrid',
    'Spain',
    'city_break_cultural',
    40.4168,
    -3.7038,
    'Europe/Madrid',
    'Royal palaces, major art museums, leafy Retiro Park, and late-evening dining culture.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'madrid'),
    0.8600,
    0.3500,
    0.3000,
    0.5200,
    0.8800,
    0.9000,
    0.0000,
    0.0000,
    '{"culture": 0.86, "nature": 0.35, "adventure": 0.3, "relaxation": 0.52, "gastronomy": 0.88, "nightlife": 0.9, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    186.00,
    72.00,
    132.00,
    255.00,
    44.00,
    10.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 186.0, "accommodation_economy_eur": 72.0, "accommodation_standard_eur": 132.0, "accommodation_premium_eur": 255.0, "daily_food_eur": 44.0, "daily_local_transport_eur": 10.0, "crowding_index": 0.75}'::jsonb,
    0.7500
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'madrid'), 1, 5.80, 33.00, 5.2, '{"avg_precipitation_mm": 33.0, "rainy_days": 5.2}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 2, 7.30, 35.00, 4.9, '{"avg_precipitation_mm": 35.0, "rainy_days": 4.9}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 3, 10.60, 28.00, 4.5, '{"avg_precipitation_mm": 28.0, "rainy_days": 4.5}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 4, 12.90, 44.00, 6.2, '{"avg_precipitation_mm": 44.0, "rainy_days": 6.2}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 5, 17.20, 47.00, 5.9, '{"avg_precipitation_mm": 47.0, "rainy_days": 5.9}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 6, 22.30, 23.00, 3.2, '{"avg_precipitation_mm": 23.0, "rainy_days": 3.2}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 7, 25.70, 10.00, 1.6, '{"avg_precipitation_mm": 10.0, "rainy_days": 1.6}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 8, 25.20, 11.00, 1.8, '{"avg_precipitation_mm": 11.0, "rainy_days": 1.8}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 9, 20.90, 28.00, 3.6, '{"avg_precipitation_mm": 28.0, "rainy_days": 3.6}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 10, 15.20, 56.00, 6.5, '{"avg_precipitation_mm": 56.0, "rainy_days": 6.5}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 11, 9.70, 54.00, 6.3, '{"avg_precipitation_mm": 54.0, "rainy_days": 6.3}'::jsonb),
    ((select id from public.destinations where slug = 'madrid'), 12, 6.50, 42.00, 5.6, '{"avg_precipitation_mm": 42.0, "rainy_days": 5.6}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '9e8f7932-09ff-592e-91aa-4fc36d5cbbfa'::uuid,
    'lisbon',
    'Lisbon',
    'Portugal',
    'city_break_cultural',
    38.7223,
    -9.1393,
    'Europe/Lisbon',
    'Hillside tram routes, tiled facades, Atlantic viewpoints, and pastéis and seafood spots.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'lisbon'),
    0.7400,
    0.5200,
    0.4500,
    0.6800,
    0.8400,
    0.8000,
    0.5200,
    0.0000,
    '{"culture": 0.74, "nature": 0.52, "adventure": 0.45, "relaxation": 0.68, "gastronomy": 0.84, "nightlife": 0.8, "beach": 0.52, "winter_sports": 0.0}'::jsonb,
    174.00,
    68.00,
    125.00,
    240.00,
    40.00,
    9.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 174.0, "accommodation_economy_eur": 68.0, "accommodation_standard_eur": 125.0, "accommodation_premium_eur": 240.0, "daily_food_eur": 40.0, "daily_local_transport_eur": 9.0, "crowding_index": 0.76}'::jsonb,
    0.7600
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'lisbon'), 1, 11.40, 98.00, 9.6, '{"avg_precipitation_mm": 98.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 2, 12.30, 84.00, 8.2, '{"avg_precipitation_mm": 84.0, "rainy_days": 8.2}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 3, 14.20, 58.00, 6.8, '{"avg_precipitation_mm": 58.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 4, 15.50, 63.00, 7.2, '{"avg_precipitation_mm": 63.0, "rainy_days": 7.2}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 5, 17.80, 47.00, 5.3, '{"avg_precipitation_mm": 47.0, "rainy_days": 5.3}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 6, 20.60, 16.00, 2.3, '{"avg_precipitation_mm": 16.0, "rainy_days": 2.3}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 7, 22.60, 4.00, 0.8, '{"avg_precipitation_mm": 4.0, "rainy_days": 0.8}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 8, 23.00, 6.00, 1.1, '{"avg_precipitation_mm": 6.0, "rainy_days": 1.1}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 9, 21.60, 31.00, 3.8, '{"avg_precipitation_mm": 31.0, "rainy_days": 3.8}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 10, 18.40, 95.00, 8.3, '{"avg_precipitation_mm": 95.0, "rainy_days": 8.3}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 11, 14.70, 118.00, 9.9, '{"avg_precipitation_mm": 118.0, "rainy_days": 9.9}'::jsonb),
    ((select id from public.destinations where slug = 'lisbon'), 12, 12.10, 122.00, 10.4, '{"avg_precipitation_mm": 122.0, "rainy_days": 10.4}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '57edd95d-60f9-596e-b386-d2840d26a2e3'::uuid,
    'amsterdam',
    'Amsterdam',
    'Netherlands',
    'city_break_cultural',
    52.3676,
    4.9041,
    'Europe/Amsterdam',
    'Concentric canals, cycling lanes, Golden Age art museums, and lively waterfront cafes.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'amsterdam'),
    0.8100,
    0.4200,
    0.3800,
    0.5800,
    0.6400,
    0.8400,
    0.0500,
    0.0000,
    '{"culture": 0.81, "nature": 0.42, "adventure": 0.38, "relaxation": 0.58, "gastronomy": 0.64, "nightlife": 0.84, "beach": 0.05, "winter_sports": 0.0}'::jsonb,
    226.00,
    92.00,
    162.00,
    310.00,
    52.00,
    12.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 226.0, "accommodation_economy_eur": 92.0, "accommodation_standard_eur": 162.0, "accommodation_premium_eur": 310.0, "daily_food_eur": 52.0, "daily_local_transport_eur": 12.0, "crowding_index": 0.84}'::jsonb,
    0.8400
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'amsterdam'), 1, 3.50, 68.00, 11.5, '{"avg_precipitation_mm": 68.0, "rainy_days": 11.5}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 2, 3.90, 53.00, 9.4, '{"avg_precipitation_mm": 53.0, "rainy_days": 9.4}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 3, 6.40, 58.00, 10.1, '{"avg_precipitation_mm": 58.0, "rainy_days": 10.1}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 4, 9.50, 43.00, 8.4, '{"avg_precipitation_mm": 43.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 5, 13.40, 56.00, 9.2, '{"avg_precipitation_mm": 56.0, "rainy_days": 9.2}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 6, 16.00, 67.00, 9.8, '{"avg_precipitation_mm": 67.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 7, 18.00, 78.00, 10.4, '{"avg_precipitation_mm": 78.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 8, 17.80, 84.00, 10.8, '{"avg_precipitation_mm": 84.0, "rainy_days": 10.8}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 9, 14.90, 79.00, 10.6, '{"avg_precipitation_mm": 79.0, "rainy_days": 10.6}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 10, 11.10, 86.00, 11.9, '{"avg_precipitation_mm": 86.0, "rainy_days": 11.9}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 11, 7.10, 84.00, 12.6, '{"avg_precipitation_mm": 84.0, "rainy_days": 12.6}'::jsonb),
    ((select id from public.destinations where slug = 'amsterdam'), 12, 4.30, 77.00, 12.1, '{"avg_precipitation_mm": 77.0, "rainy_days": 12.1}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '3a3e4320-c625-5ee6-bef4-5a1d28ec7793'::uuid,
    'prague',
    'Prague',
    'Czechia',
    'city_break_cultural',
    50.0755,
    14.4378,
    'Europe/Prague',
    'Medieval bridges, hilltop castle courtyards, Baroque spires, and historic beer halls.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'prague'),
    0.8400,
    0.3800,
    0.3200,
    0.5200,
    0.6600,
    0.8400,
    0.0000,
    0.0000,
    '{"culture": 0.84, "nature": 0.38, "adventure": 0.32, "relaxation": 0.52, "gastronomy": 0.66, "nightlife": 0.84, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    143.00,
    55.00,
    102.00,
    198.00,
    34.00,
    7.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 143.0, "accommodation_economy_eur": 55.0, "accommodation_standard_eur": 102.0, "accommodation_premium_eur": 198.0, "daily_food_eur": 34.0, "daily_local_transport_eur": 7.0, "crowding_index": 0.82}'::jsonb,
    0.8200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'prague'), 1, -0.40, 24.00, 6.8, '{"avg_precipitation_mm": 24.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 2, 0.80, 21.00, 5.9, '{"avg_precipitation_mm": 21.0, "rainy_days": 5.9}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 3, 4.70, 28.00, 7.1, '{"avg_precipitation_mm": 28.0, "rainy_days": 7.1}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 4, 9.40, 34.00, 7.3, '{"avg_precipitation_mm": 34.0, "rainy_days": 7.3}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 5, 14.30, 62.00, 9.6, '{"avg_precipitation_mm": 62.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 6, 17.50, 72.00, 10.2, '{"avg_precipitation_mm": 72.0, "rainy_days": 10.2}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 7, 19.40, 74.00, 10.1, '{"avg_precipitation_mm": 74.0, "rainy_days": 10.1}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 8, 19.00, 67.00, 9.2, '{"avg_precipitation_mm": 67.0, "rainy_days": 9.2}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 9, 14.70, 42.00, 7.4, '{"avg_precipitation_mm": 42.0, "rainy_days": 7.4}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 10, 9.40, 31.00, 6.8, '{"avg_precipitation_mm": 31.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 11, 4.20, 30.00, 7.3, '{"avg_precipitation_mm": 30.0, "rainy_days": 7.3}'::jsonb),
    ((select id from public.destinations where slug = 'prague'), 12, 0.70, 26.00, 7.1, '{"avg_precipitation_mm": 26.0, "rainy_days": 7.1}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '7902702d-04d4-5a6f-bbaa-b5bd9bcddd8b'::uuid,
    'vienna',
    'Vienna',
    'Austria',
    'city_break_cultural',
    48.2082,
    16.3738,
    'Europe/Vienna',
    'Imperial palaces, classical concert halls, grand coffeehouses, and manicured parks.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'vienna'),
    0.9000,
    0.4200,
    0.2500,
    0.6500,
    0.7400,
    0.6200,
    0.0000,
    0.0000,
    '{"culture": 0.9, "nature": 0.42, "adventure": 0.25, "relaxation": 0.65, "gastronomy": 0.74, "nightlife": 0.62, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    189.00,
    74.00,
    134.00,
    260.00,
    46.00,
    9.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 189.0, "accommodation_economy_eur": 74.0, "accommodation_standard_eur": 134.0, "accommodation_premium_eur": 260.0, "daily_food_eur": 46.0, "daily_local_transport_eur": 9.0, "crowding_index": 0.72}'::jsonb,
    0.7200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'vienna'), 1, 0.30, 37.00, 7.2, '{"avg_precipitation_mm": 37.0, "rainy_days": 7.2}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 2, 1.80, 36.00, 6.8, '{"avg_precipitation_mm": 36.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 3, 5.90, 45.00, 7.9, '{"avg_precipitation_mm": 45.0, "rainy_days": 7.9}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 4, 10.90, 49.00, 8.0, '{"avg_precipitation_mm": 49.0, "rainy_days": 8.0}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 5, 15.60, 64.00, 9.3, '{"avg_precipitation_mm": 64.0, "rainy_days": 9.3}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 6, 19.00, 71.00, 9.6, '{"avg_precipitation_mm": 71.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 7, 21.00, 70.00, 9.1, '{"avg_precipitation_mm": 70.0, "rainy_days": 9.1}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 8, 20.50, 62.00, 8.4, '{"avg_precipitation_mm": 62.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 9, 16.00, 56.00, 7.5, '{"avg_precipitation_mm": 56.0, "rainy_days": 7.5}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 10, 10.60, 44.00, 6.9, '{"avg_precipitation_mm": 44.0, "rainy_days": 6.9}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 11, 5.10, 46.00, 7.8, '{"avg_precipitation_mm": 46.0, "rainy_days": 7.8}'::jsonb),
    ((select id from public.destinations where slug = 'vienna'), 12, 1.40, 42.00, 7.6, '{"avg_precipitation_mm": 42.0, "rainy_days": 7.6}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'e904a623-fecc-592b-8089-251eed92be68'::uuid,
    'florence',
    'Florence',
    'Italy',
    'city_break_cultural',
    43.7696,
    11.2558,
    'Europe/Rome',
    'Renaissance galleries, stone bridges over the Arno, Tuscan markets, and hillside vistas.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'florence'),
    0.9700,
    0.4200,
    0.2800,
    0.6000,
    0.8700,
    0.5400,
    0.0000,
    0.0000,
    '{"culture": 0.97, "nature": 0.42, "adventure": 0.28, "relaxation": 0.6, "gastronomy": 0.87, "nightlife": 0.54, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    198.00,
    78.00,
    142.00,
    275.00,
    48.00,
    8.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 198.0, "accommodation_economy_eur": 78.0, "accommodation_standard_eur": 142.0, "accommodation_premium_eur": 275.0, "daily_food_eur": 48.0, "daily_local_transport_eur": 8.0, "crowding_index": 0.85}'::jsonb,
    0.8500
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'florence'), 1, 6.00, 65.00, 7.8, '{"avg_precipitation_mm": 65.0, "rainy_days": 7.8}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 2, 7.10, 61.00, 7.3, '{"avg_precipitation_mm": 61.0, "rainy_days": 7.3}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 3, 10.10, 64.00, 7.6, '{"avg_precipitation_mm": 64.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 4, 13.30, 76.00, 8.4, '{"avg_precipitation_mm": 76.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 5, 17.80, 68.00, 7.8, '{"avg_precipitation_mm": 68.0, "rainy_days": 7.8}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 6, 21.90, 49.00, 5.4, '{"avg_precipitation_mm": 49.0, "rainy_days": 5.4}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 7, 24.80, 34.00, 3.6, '{"avg_precipitation_mm": 34.0, "rainy_days": 3.6}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 8, 24.60, 44.00, 4.3, '{"avg_precipitation_mm": 44.0, "rainy_days": 4.3}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 9, 20.50, 74.00, 6.4, '{"avg_precipitation_mm": 74.0, "rainy_days": 6.4}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 10, 15.60, 102.00, 8.3, '{"avg_precipitation_mm": 102.0, "rainy_days": 8.3}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 11, 10.50, 114.00, 9.6, '{"avg_precipitation_mm": 114.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'florence'), 12, 6.80, 83.00, 8.5, '{"avg_precipitation_mm": 83.0, "rainy_days": 8.5}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '8c7b48e0-6f9f-5b17-a027-c8ca5cddd452'::uuid,
    'venice',
    'Venice',
    'Italy',
    'city_break_cultural',
    45.4408,
    12.3155,
    'Europe/Rome',
    'Pedestrian lagoon islands, Byzantine mosaics, vaporetto routes, and quiet neighborhood bacari.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'venice'),
    0.8900,
    0.3600,
    0.2200,
    0.6400,
    0.7600,
    0.3800,
    0.2500,
    0.0000,
    '{"culture": 0.89, "nature": 0.36, "adventure": 0.22, "relaxation": 0.64, "gastronomy": 0.76, "nightlife": 0.38, "beach": 0.25, "winter_sports": 0.0}'::jsonb,
    226.00,
    88.00,
    160.00,
    315.00,
    52.00,
    14.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 226.0, "accommodation_economy_eur": 88.0, "accommodation_standard_eur": 160.0, "accommodation_premium_eur": 315.0, "daily_food_eur": 52.0, "daily_local_transport_eur": 14.0, "crowding_index": 0.95}'::jsonb,
    0.9500
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'venice'), 1, 3.30, 47.00, 5.8, '{"avg_precipitation_mm": 47.0, "rainy_days": 5.8}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 2, 4.70, 46.00, 5.5, '{"avg_precipitation_mm": 46.0, "rainy_days": 5.5}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 3, 8.30, 56.00, 6.4, '{"avg_precipitation_mm": 56.0, "rainy_days": 6.4}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 4, 12.50, 68.00, 7.6, '{"avg_precipitation_mm": 68.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 5, 17.20, 74.00, 8.1, '{"avg_precipitation_mm": 74.0, "rainy_days": 8.1}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 6, 21.10, 72.00, 7.6, '{"avg_precipitation_mm": 72.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 7, 23.40, 65.00, 6.4, '{"avg_precipitation_mm": 65.0, "rainy_days": 6.4}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 8, 23.00, 69.00, 6.3, '{"avg_precipitation_mm": 69.0, "rainy_days": 6.3}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 9, 19.00, 77.00, 6.5, '{"avg_precipitation_mm": 77.0, "rainy_days": 6.5}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 10, 13.80, 82.00, 7.2, '{"avg_precipitation_mm": 82.0, "rainy_days": 7.2}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 11, 8.20, 86.00, 7.8, '{"avg_precipitation_mm": 86.0, "rainy_days": 7.8}'::jsonb),
    ((select id from public.destinations where slug = 'venice'), 12, 4.20, 58.00, 6.3, '{"avg_precipitation_mm": 58.0, "rainy_days": 6.3}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '62c2787a-953b-5769-8eee-712de81ff21e'::uuid,
    'athens',
    'Athens',
    'Greece',
    'city_break_cultural',
    37.9838,
    23.7275,
    'Europe/Athens',
    'Classical ruins crowning limestone hills, lively Plaka lanes, and nearby Aegean coastline.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'athens'),
    0.9400,
    0.4000,
    0.3600,
    0.5600,
    0.8400,
    0.7800,
    0.4800,
    0.0000,
    '{"culture": 0.94, "nature": 0.4, "adventure": 0.36, "relaxation": 0.56, "gastronomy": 0.84, "nightlife": 0.78, "beach": 0.48, "winter_sports": 0.0}'::jsonb,
    156.00,
    60.00,
    110.00,
    215.00,
    38.00,
    8.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 156.0, "accommodation_economy_eur": 60.0, "accommodation_standard_eur": 110.0, "accommodation_premium_eur": 215.0, "daily_food_eur": 38.0, "daily_local_transport_eur": 8.0, "crowding_index": 0.76}'::jsonb,
    0.7600
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'athens'), 1, 9.80, 52.00, 6.8, '{"avg_precipitation_mm": 52.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 2, 10.30, 42.00, 6.1, '{"avg_precipitation_mm": 42.0, "rainy_days": 6.1}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 3, 12.40, 41.00, 5.7, '{"avg_precipitation_mm": 41.0, "rainy_days": 5.7}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 4, 16.00, 28.00, 4.3, '{"avg_precipitation_mm": 28.0, "rainy_days": 4.3}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 5, 20.80, 17.00, 3.0, '{"avg_precipitation_mm": 17.0, "rainy_days": 3.0}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 6, 25.50, 7.00, 1.5, '{"avg_precipitation_mm": 7.0, "rainy_days": 1.5}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 7, 28.40, 5.00, 0.9, '{"avg_precipitation_mm": 5.0, "rainy_days": 0.9}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 8, 28.20, 6.00, 1.0, '{"avg_precipitation_mm": 6.0, "rainy_days": 1.0}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 9, 24.40, 15.00, 2.2, '{"avg_precipitation_mm": 15.0, "rainy_days": 2.2}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 10, 19.40, 44.00, 4.8, '{"avg_precipitation_mm": 44.0, "rainy_days": 4.8}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 11, 14.80, 59.00, 6.5, '{"avg_precipitation_mm": 59.0, "rainy_days": 6.5}'::jsonb),
    ((select id from public.destinations where slug = 'athens'), 12, 11.20, 66.00, 7.8, '{"avg_precipitation_mm": 66.0, "rainy_days": 7.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'da8a2828-dc8c-54d6-aba5-96c97ca818d2'::uuid,
    'istanbul',
    'Istanbul',
    'Türkiye',
    'city_break_cultural',
    41.0082,
    28.9784,
    'Europe/Istanbul',
    'Transcontinental strait views, Ottoman domes, grand bazaars, and ferry-linked quarters.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'istanbul'),
    0.9300,
    0.3600,
    0.3800,
    0.5000,
    0.9200,
    0.7400,
    0.1200,
    0.0000,
    '{"culture": 0.93, "nature": 0.36, "adventure": 0.38, "relaxation": 0.5, "gastronomy": 0.92, "nightlife": 0.74, "beach": 0.12, "winter_sports": 0.0}'::jsonb,
    117.00,
    45.00,
    85.00,
    195.00,
    26.00,
    6.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 117.0, "accommodation_economy_eur": 45.0, "accommodation_standard_eur": 85.0, "accommodation_premium_eur": 195.0, "daily_food_eur": 26.0, "daily_local_transport_eur": 6.0, "crowding_index": 0.82}'::jsonb,
    0.8200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'istanbul'), 1, 6.00, 94.00, 11.4, '{"avg_precipitation_mm": 94.0, "rainy_days": 11.4}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 2, 6.30, 74.00, 9.6, '{"avg_precipitation_mm": 74.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 3, 8.20, 65.00, 8.7, '{"avg_precipitation_mm": 65.0, "rainy_days": 8.7}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 4, 12.40, 47.00, 6.8, '{"avg_precipitation_mm": 47.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 5, 17.10, 33.00, 4.9, '{"avg_precipitation_mm": 33.0, "rainy_days": 4.9}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 6, 21.80, 27.00, 3.8, '{"avg_precipitation_mm": 27.0, "rainy_days": 3.8}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 7, 24.40, 23.00, 2.7, '{"avg_precipitation_mm": 23.0, "rainy_days": 2.7}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 8, 24.60, 27.00, 2.8, '{"avg_precipitation_mm": 27.0, "rainy_days": 2.8}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 9, 20.90, 47.00, 5.1, '{"avg_precipitation_mm": 47.0, "rainy_days": 5.1}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 10, 16.20, 79.00, 8.2, '{"avg_precipitation_mm": 79.0, "rainy_days": 8.2}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 11, 11.70, 96.00, 9.8, '{"avg_precipitation_mm": 96.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'istanbul'), 12, 7.90, 112.00, 12.1, '{"avg_precipitation_mm": 112.0, "rainy_days": 12.1}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'ec693d9a-be63-5ce5-bdc8-6a6ee8818c88'::uuid,
    'tokyo',
    'Tokyo',
    'Japan',
    'city_break_cultural',
    35.6762,
    139.6503,
    'Asia/Tokyo',
    'Shrines beside neon districts, precision transit, quiet gardens, and unmatched culinary depth.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'tokyo'),
    0.8500,
    0.4200,
    0.5000,
    0.5200,
    0.9600,
    0.8600,
    0.0500,
    0.0000,
    '{"culture": 0.85, "nature": 0.42, "adventure": 0.5, "relaxation": 0.52, "gastronomy": 0.96, "nightlife": 0.86, "beach": 0.05, "winter_sports": 0.0}'::jsonb,
    192.00,
    78.00,
    142.00,
    285.00,
    38.00,
    12.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 192.0, "accommodation_economy_eur": 78.0, "accommodation_standard_eur": 142.0, "accommodation_premium_eur": 285.0, "daily_food_eur": 38.0, "daily_local_transport_eur": 12.0, "crowding_index": 0.88}'::jsonb,
    0.8800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'tokyo'), 1, 5.40, 52.00, 4.9, '{"avg_precipitation_mm": 52.0, "rainy_days": 4.9}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 2, 6.10, 56.00, 5.3, '{"avg_precipitation_mm": 56.0, "rainy_days": 5.3}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 3, 9.40, 117.00, 9.2, '{"avg_precipitation_mm": 117.0, "rainy_days": 9.2}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 4, 14.30, 124.00, 9.6, '{"avg_precipitation_mm": 124.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 5, 18.80, 152.00, 10.3, '{"avg_precipitation_mm": 152.0, "rainy_days": 10.3}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 6, 21.90, 167.00, 11.8, '{"avg_precipitation_mm": 167.0, "rainy_days": 11.8}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 7, 25.70, 153.00, 10.4, '{"avg_precipitation_mm": 153.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 8, 26.90, 168.00, 9.8, '{"avg_precipitation_mm": 168.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 9, 23.30, 209.00, 11.6, '{"avg_precipitation_mm": 209.0, "rainy_days": 11.6}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 10, 18.00, 198.00, 10.5, '{"avg_precipitation_mm": 198.0, "rainy_days": 10.5}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 11, 12.70, 93.00, 7.2, '{"avg_precipitation_mm": 93.0, "rainy_days": 7.2}'::jsonb),
    ((select id from public.destinations where slug = 'tokyo'), 12, 7.80, 51.00, 4.7, '{"avg_precipitation_mm": 51.0, "rainy_days": 4.7}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '7bd1ab02-a2af-5862-a030-e7f6a9f72e5f'::uuid,
    'new-york-city',
    'New York City',
    'United States',
    'city_break_cultural',
    40.7128,
    -74.0060,
    'America/New_York',
    'Skyline landmarks, Broadway stages, Central Park trails, and global neighborhood kitchens.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'new-york-city'),
    0.8200,
    0.3400,
    0.4600,
    0.3600,
    0.9000,
    0.9200,
    0.1500,
    0.0000,
    '{"culture": 0.82, "nature": 0.34, "adventure": 0.46, "relaxation": 0.36, "gastronomy": 0.9, "nightlife": 0.92, "beach": 0.15, "winter_sports": 0.0}'::jsonb,
    305.00,
    125.00,
    220.00,
    420.00,
    70.00,
    15.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 305.0, "accommodation_economy_eur": 125.0, "accommodation_standard_eur": 220.0, "accommodation_premium_eur": 420.0, "daily_food_eur": 70.0, "daily_local_transport_eur": 15.0, "crowding_index": 0.92}'::jsonb,
    0.9200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'new-york-city'), 1, 0.70, 92.00, 9.8, '{"avg_precipitation_mm": 92.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 2, 2.00, 79.00, 8.6, '{"avg_precipitation_mm": 79.0, "rainy_days": 8.6}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 3, 5.90, 109.00, 10.1, '{"avg_precipitation_mm": 109.0, "rainy_days": 10.1}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 4, 11.80, 108.00, 10.4, '{"avg_precipitation_mm": 108.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 5, 17.30, 106.00, 10.8, '{"avg_precipitation_mm": 106.0, "rainy_days": 10.8}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 6, 22.30, 112.00, 10.3, '{"avg_precipitation_mm": 112.0, "rainy_days": 10.3}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 7, 25.30, 116.00, 9.8, '{"avg_precipitation_mm": 116.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 8, 24.60, 113.00, 9.4, '{"avg_precipitation_mm": 113.0, "rainy_days": 9.4}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 9, 20.60, 109.00, 8.6, '{"avg_precipitation_mm": 109.0, "rainy_days": 8.6}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 10, 14.40, 104.00, 8.4, '{"avg_precipitation_mm": 104.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 11, 8.90, 96.00, 8.9, '{"avg_precipitation_mm": 96.0, "rainy_days": 8.9}'::jsonb),
    ((select id from public.destinations where slug = 'new-york-city'), 12, 3.60, 104.00, 9.9, '{"avg_precipitation_mm": 104.0, "rainy_days": 9.9}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '0158dff5-9ee0-58c1-b45a-a2f72f79b8ce'::uuid,
    'marrakech',
    'Marrakech',
    'Morocco',
    'city_break_cultural',
    31.6295,
    -7.9811,
    'Africa/Casablanca',
    'Walled medina souks, courtyard riads, spice markets, and botanical gardens beneath Atlas peaks.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure', 'entertainment']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'marrakech'),
    0.8000,
    0.4600,
    0.5600,
    0.6200,
    0.8000,
    0.4400,
    0.0000,
    0.0000,
    '{"culture": 0.8, "nature": 0.46, "adventure": 0.56, "relaxation": 0.62, "gastronomy": 0.8, "nightlife": 0.44, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    100.00,
    36.00,
    72.00,
    170.00,
    22.00,
    6.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 100.0, "accommodation_economy_eur": 36.0, "accommodation_standard_eur": 72.0, "accommodation_premium_eur": 170.0, "daily_food_eur": 22.0, "daily_local_transport_eur": 6.0, "crowding_index": 0.74}'::jsonb,
    0.7400
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'marrakech'), 1, 12.30, 32.00, 4.2, '{"avg_precipitation_mm": 32.0, "rainy_days": 4.2}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 2, 14.00, 37.00, 4.5, '{"avg_precipitation_mm": 37.0, "rainy_days": 4.5}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 3, 16.60, 38.00, 4.6, '{"avg_precipitation_mm": 38.0, "rainy_days": 4.6}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 4, 18.60, 31.00, 4.1, '{"avg_precipitation_mm": 31.0, "rainy_days": 4.1}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 5, 21.90, 18.00, 2.5, '{"avg_precipitation_mm": 18.0, "rainy_days": 2.5}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 6, 25.70, 5.00, 0.9, '{"avg_precipitation_mm": 5.0, "rainy_days": 0.9}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 7, 29.30, 2.00, 0.4, '{"avg_precipitation_mm": 2.0, "rainy_days": 0.4}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 8, 29.20, 3.00, 0.6, '{"avg_precipitation_mm": 3.0, "rainy_days": 0.6}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 9, 25.80, 9.00, 1.4, '{"avg_precipitation_mm": 9.0, "rainy_days": 1.4}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 10, 21.60, 21.00, 2.9, '{"avg_precipitation_mm": 21.0, "rainy_days": 2.9}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 11, 16.70, 36.00, 4.1, '{"avg_precipitation_mm": 36.0, "rainy_days": 4.1}'::jsonb),
    ((select id from public.destinations where slug = 'marrakech'), 12, 13.30, 29.00, 3.8, '{"avg_precipitation_mm": 29.0, "rainy_days": 3.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '852c2ff8-054a-5640-a45b-a9bc0886d6cf'::uuid,
    'budapest',
    'Budapest',
    'Hungary',
    'city_break_cultural',
    47.4979,
    19.0402,
    'Europe/Budapest',
    'Danube panoramas, historic thermal baths, grand parliament architecture, and ruin pubs.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'budapest'),
    0.7800,
    0.4000,
    0.3400,
    0.7400,
    0.7400,
    0.8400,
    0.0000,
    0.0000,
    '{"culture": 0.78, "nature": 0.4, "adventure": 0.34, "relaxation": 0.74, "gastronomy": 0.74, "nightlife": 0.84, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    135.00,
    52.00,
    96.00,
    188.00,
    32.00,
    7.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 135.0, "accommodation_economy_eur": 52.0, "accommodation_standard_eur": 96.0, "accommodation_premium_eur": 188.0, "daily_food_eur": 32.0, "daily_local_transport_eur": 7.0, "crowding_index": 0.72}'::jsonb,
    0.7200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'budapest'), 1, 0.10, 37.00, 6.8, '{"avg_precipitation_mm": 37.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 2, 2.10, 32.00, 5.9, '{"avg_precipitation_mm": 32.0, "rainy_days": 5.9}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 3, 6.70, 34.00, 6.5, '{"avg_precipitation_mm": 34.0, "rainy_days": 6.5}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 4, 12.10, 41.00, 7.1, '{"avg_precipitation_mm": 41.0, "rainy_days": 7.1}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 5, 16.90, 62.00, 8.7, '{"avg_precipitation_mm": 62.0, "rainy_days": 8.7}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 6, 20.30, 69.00, 8.8, '{"avg_precipitation_mm": 69.0, "rainy_days": 8.8}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 7, 22.30, 55.00, 7.6, '{"avg_precipitation_mm": 55.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 8, 21.90, 52.00, 7.1, '{"avg_precipitation_mm": 52.0, "rainy_days": 7.1}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 9, 17.20, 46.00, 6.5, '{"avg_precipitation_mm": 46.0, "rainy_days": 6.5}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 10, 11.60, 41.00, 6.4, '{"avg_precipitation_mm": 41.0, "rainy_days": 6.4}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 11, 5.80, 52.00, 7.9, '{"avg_precipitation_mm": 52.0, "rainy_days": 7.9}'::jsonb),
    ((select id from public.destinations where slug = 'budapest'), 12, 1.40, 45.00, 7.5, '{"avg_precipitation_mm": 45.0, "rainy_days": 7.5}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'b718af4c-90ee-5640-9050-f43bf7929faf'::uuid,
    'bucharest',
    'Bucharest',
    'Romania',
    'city_break_cultural',
    44.4268,
    26.1025,
    'Europe/Bucharest',
    'Belle Epoque boulevards, monumental landmarks, large lakeside parks, and vibrant dining.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'bucharest'),
    0.6600,
    0.4200,
    0.3400,
    0.5600,
    0.7000,
    0.8400,
    0.0000,
    0.0000,
    '{"culture": 0.66, "nature": 0.42, "adventure": 0.34, "relaxation": 0.56, "gastronomy": 0.7, "nightlife": 0.84, "beach": 0.0, "winter_sports": 0.0}'::jsonb,
    115.00,
    45.00,
    82.00,
    160.00,
    28.00,
    5.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 115.0, "accommodation_economy_eur": 45.0, "accommodation_standard_eur": 82.0, "accommodation_premium_eur": 160.0, "daily_food_eur": 28.0, "daily_local_transport_eur": 5.0, "crowding_index": 0.54}'::jsonb,
    0.5400
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'bucharest'), 1, -1.30, 39.00, 6.9, '{"avg_precipitation_mm": 39.0, "rainy_days": 6.9}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 2, 1.10, 34.00, 6.2, '{"avg_precipitation_mm": 34.0, "rainy_days": 6.2}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 3, 6.20, 41.00, 7.1, '{"avg_precipitation_mm": 41.0, "rainy_days": 7.1}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 4, 12.10, 51.00, 7.8, '{"avg_precipitation_mm": 51.0, "rainy_days": 7.8}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 5, 17.40, 68.00, 9.2, '{"avg_precipitation_mm": 68.0, "rainy_days": 9.2}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 6, 21.20, 78.00, 9.5, '{"avg_precipitation_mm": 78.0, "rainy_days": 9.5}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 7, 23.20, 63.00, 7.9, '{"avg_precipitation_mm": 63.0, "rainy_days": 7.9}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 8, 22.90, 51.00, 6.6, '{"avg_precipitation_mm": 51.0, "rainy_days": 6.6}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 9, 18.10, 46.00, 6.1, '{"avg_precipitation_mm": 46.0, "rainy_days": 6.1}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 10, 11.90, 41.00, 6.0, '{"avg_precipitation_mm": 41.0, "rainy_days": 6.0}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 11, 5.60, 46.00, 7.0, '{"avg_precipitation_mm": 46.0, "rainy_days": 7.0}'::jsonb),
    ((select id from public.destinations where slug = 'bucharest'), 12, 0.50, 44.00, 7.3, '{"avg_precipitation_mm": 44.0, "rainy_days": 7.3}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '1d0e01fb-e38e-5b82-b0fd-f2509117ed42'::uuid,
    'santorini',
    'Santorini',
    'Greece',
    'beach_seaside',
    36.3932,
    25.4615,
    'Europe/Athens',
    'Cliffside whitewashed villages overlooking a volcanic caldera, beaches, and sunset terraces.',
    array['landmark', 'restaurant', 'cafe', 'nature', 'adventure', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'santorini'),
    0.6800,
    0.6000,
    0.4400,
    0.8800,
    0.7800,
    0.5600,
    0.6800,
    0.0000,
    '{"culture": 0.68, "nature": 0.6, "adventure": 0.44, "relaxation": 0.88, "gastronomy": 0.78, "nightlife": 0.56, "beach": 0.68, "winter_sports": 0.0}'::jsonb,
    239.00,
    95.00,
    175.00,
    360.00,
    52.00,
    12.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 239.0, "accommodation_economy_eur": 95.0, "accommodation_standard_eur": 175.0, "accommodation_premium_eur": 360.0, "daily_food_eur": 52.0, "daily_local_transport_eur": 12.0, "crowding_index": 0.94}'::jsonb,
    0.9400
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'santorini'), 1, 11.60, 66.00, 8.2, '{"avg_precipitation_mm": 66.0, "rainy_days": 8.2}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 2, 11.80, 52.00, 7.1, '{"avg_precipitation_mm": 52.0, "rainy_days": 7.1}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 3, 13.30, 42.00, 5.8, '{"avg_precipitation_mm": 42.0, "rainy_days": 5.8}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 4, 16.00, 21.00, 3.2, '{"avg_precipitation_mm": 21.0, "rainy_days": 3.2}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 5, 19.70, 11.00, 1.8, '{"avg_precipitation_mm": 11.0, "rainy_days": 1.8}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 6, 23.60, 2.00, 0.5, '{"avg_precipitation_mm": 2.0, "rainy_days": 0.5}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 7, 25.70, 1.00, 0.2, '{"avg_precipitation_mm": 1.0, "rainy_days": 0.2}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 8, 25.80, 1.00, 0.2, '{"avg_precipitation_mm": 1.0, "rainy_days": 0.2}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 9, 23.20, 11.00, 1.4, '{"avg_precipitation_mm": 11.0, "rainy_days": 1.4}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 10, 19.60, 35.00, 4.1, '{"avg_precipitation_mm": 35.0, "rainy_days": 4.1}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 11, 16.00, 58.00, 6.6, '{"avg_precipitation_mm": 58.0, "rainy_days": 6.6}'::jsonb),
    ((select id from public.destinations where slug = 'santorini'), 12, 13.00, 72.00, 8.5, '{"avg_precipitation_mm": 72.0, "rainy_days": 8.5}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '7fdffe7a-83e7-5952-b8ff-ee0894a5c98d'::uuid,
    'palma-de-mallorca',
    'Palma de Mallorca',
    'Spain',
    'beach_seaside',
    39.5696,
    2.6502,
    'Europe/Madrid',
    'Gothic cathedral waterfront, sandy Balearic coves, scenic cycling paths, and harbor dining.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'palma-de-mallorca'),
    0.6800,
    0.6800,
    0.5400,
    0.8400,
    0.7800,
    0.7200,
    0.8800,
    0.0000,
    '{"culture": 0.68, "nature": 0.68, "adventure": 0.54, "relaxation": 0.84, "gastronomy": 0.78, "nightlife": 0.72, "beach": 0.88, "winter_sports": 0.0}'::jsonb,
    196.00,
    78.00,
    142.00,
    275.00,
    44.00,
    10.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 196.0, "accommodation_economy_eur": 78.0, "accommodation_standard_eur": 142.0, "accommodation_premium_eur": 275.0, "daily_food_eur": 44.0, "daily_local_transport_eur": 10.0, "crowding_index": 0.78}'::jsonb,
    0.7800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 1, 10.20, 42.00, 5.2, '{"avg_precipitation_mm": 42.0, "rainy_days": 5.2}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 2, 10.60, 36.00, 4.8, '{"avg_precipitation_mm": 36.0, "rainy_days": 4.8}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 3, 12.50, 29.00, 4.3, '{"avg_precipitation_mm": 29.0, "rainy_days": 4.3}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 4, 14.80, 34.00, 4.6, '{"avg_precipitation_mm": 34.0, "rainy_days": 4.6}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 5, 18.30, 31.00, 4.1, '{"avg_precipitation_mm": 31.0, "rainy_days": 4.1}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 6, 22.40, 14.00, 2.2, '{"avg_precipitation_mm": 14.0, "rainy_days": 2.2}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 7, 25.40, 6.00, 1.1, '{"avg_precipitation_mm": 6.0, "rainy_days": 1.1}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 8, 25.80, 17.00, 2.1, '{"avg_precipitation_mm": 17.0, "rainy_days": 2.1}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 9, 22.80, 51.00, 4.8, '{"avg_precipitation_mm": 51.0, "rainy_days": 4.8}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 10, 18.80, 68.00, 6.2, '{"avg_precipitation_mm": 68.0, "rainy_days": 6.2}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 11, 14.20, 56.00, 5.9, '{"avg_precipitation_mm": 56.0, "rainy_days": 5.9}'::jsonb),
    ((select id from public.destinations where slug = 'palma-de-mallorca'), 12, 11.40, 48.00, 5.6, '{"avg_precipitation_mm": 48.0, "rainy_days": 5.6}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'd9a52aee-5fb7-51a9-9abe-7a863323ef92'::uuid,
    'zakynthos',
    'Zakynthos',
    'Greece',
    'beach_seaside',
    37.7870,
    20.8999,
    'Europe/Athens',
    'Turquoise Ionian coves, sea caves, olive-covered hills, and relaxed seaside tavernas.',
    array['landmark', 'restaurant', 'cafe', 'nature', 'adventure', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'zakynthos'),
    0.4200,
    0.7400,
    0.5600,
    0.8800,
    0.6600,
    0.5800,
    0.9400,
    0.0000,
    '{"culture": 0.42, "nature": 0.74, "adventure": 0.56, "relaxation": 0.88, "gastronomy": 0.66, "nightlife": 0.58, "beach": 0.94, "winter_sports": 0.0}'::jsonb,
    153.00,
    58.00,
    108.00,
    215.00,
    36.00,
    9.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 153.0, "accommodation_economy_eur": 58.0, "accommodation_standard_eur": 108.0, "accommodation_premium_eur": 215.0, "daily_food_eur": 36.0, "daily_local_transport_eur": 9.0, "crowding_index": 0.68}'::jsonb,
    0.6800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'zakynthos'), 1, 11.30, 128.00, 11.2, '{"avg_precipitation_mm": 128.0, "rainy_days": 11.2}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 2, 11.60, 106.00, 9.8, '{"avg_precipitation_mm": 106.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 3, 13.20, 78.00, 8.1, '{"avg_precipitation_mm": 78.0, "rainy_days": 8.1}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 4, 16.00, 46.00, 5.6, '{"avg_precipitation_mm": 46.0, "rainy_days": 5.6}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 5, 20.10, 24.00, 3.2, '{"avg_precipitation_mm": 24.0, "rainy_days": 3.2}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 6, 24.30, 9.00, 1.4, '{"avg_precipitation_mm": 9.0, "rainy_days": 1.4}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 7, 26.80, 4.00, 0.7, '{"avg_precipitation_mm": 4.0, "rainy_days": 0.7}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 8, 27.10, 9.00, 1.1, '{"avg_precipitation_mm": 9.0, "rainy_days": 1.1}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 9, 23.90, 42.00, 4.1, '{"avg_precipitation_mm": 42.0, "rainy_days": 4.1}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 10, 19.80, 108.00, 8.3, '{"avg_precipitation_mm": 108.0, "rainy_days": 8.3}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 11, 15.80, 156.00, 11.4, '{"avg_precipitation_mm": 156.0, "rainy_days": 11.4}'::jsonb),
    ((select id from public.destinations where slug = 'zakynthos'), 12, 12.60, 158.00, 12.3, '{"avg_precipitation_mm": 158.0, "rainy_days": 12.3}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '4d8713aa-d004-5425-b2cc-30c84bf697c4'::uuid,
    'antalya',
    'Antalya',
    'Türkiye',
    'beach_seaside',
    36.8969,
    30.7133,
    'Europe/Istanbul',
    'Long pebble and sand beaches, cliffside old harbor, waterfalls, and ancient ruins nearby.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'antalya'),
    0.6600,
    0.6400,
    0.5200,
    0.8600,
    0.7600,
    0.5800,
    0.8800,
    0.0000,
    '{"culture": 0.66, "nature": 0.64, "adventure": 0.52, "relaxation": 0.86, "gastronomy": 0.76, "nightlife": 0.58, "beach": 0.88, "winter_sports": 0.0}'::jsonb,
    122.00,
    46.00,
    88.00,
    180.00,
    28.00,
    6.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 122.0, "accommodation_economy_eur": 46.0, "accommodation_standard_eur": 88.0, "accommodation_premium_eur": 180.0, "daily_food_eur": 28.0, "daily_local_transport_eur": 6.0, "crowding_index": 0.7}'::jsonb,
    0.7000
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'antalya'), 1, 10.00, 218.00, 10.8, '{"avg_precipitation_mm": 218.0, "rainy_days": 10.8}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 2, 10.60, 152.00, 8.9, '{"avg_precipitation_mm": 152.0, "rainy_days": 8.9}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 3, 13.00, 96.00, 6.8, '{"avg_precipitation_mm": 96.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 4, 16.40, 56.00, 4.9, '{"avg_precipitation_mm": 56.0, "rainy_days": 4.9}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 5, 20.70, 31.00, 3.2, '{"avg_precipitation_mm": 31.0, "rainy_days": 3.2}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 6, 25.40, 9.00, 1.3, '{"avg_precipitation_mm": 9.0, "rainy_days": 1.3}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 7, 28.60, 3.00, 0.6, '{"avg_precipitation_mm": 3.0, "rainy_days": 0.6}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 8, 28.50, 4.00, 0.7, '{"avg_precipitation_mm": 4.0, "rainy_days": 0.7}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 9, 25.10, 16.00, 1.9, '{"avg_precipitation_mm": 16.0, "rainy_days": 1.9}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 10, 20.40, 74.00, 4.8, '{"avg_precipitation_mm": 74.0, "rainy_days": 4.8}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 11, 15.20, 148.00, 7.6, '{"avg_precipitation_mm": 148.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'antalya'), 12, 11.50, 246.00, 10.9, '{"avg_precipitation_mm": 246.0, "rainy_days": 10.9}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'cc6e4992-4a6c-58f8-a908-820aa824c7e7'::uuid,
    'dubai',
    'Dubai',
    'United Arab Emirates',
    'beach_seaside',
    25.2048,
    55.2708,
    'Asia/Dubai',
    'Futuristic skyline, warm Arabian Gulf beaches, desert dunes, and global dining districts.',
    array['landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'dubai'),
    0.4400,
    0.2800,
    0.5800,
    0.7800,
    0.8200,
    0.7800,
    0.7800,
    0.0000,
    '{"culture": 0.44, "nature": 0.28, "adventure": 0.58, "relaxation": 0.78, "gastronomy": 0.82, "nightlife": 0.78, "beach": 0.78, "winter_sports": 0.0}'::jsonb,
    237.00,
    95.00,
    175.00,
    420.00,
    52.00,
    10.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 237.0, "accommodation_economy_eur": 95.0, "accommodation_standard_eur": 175.0, "accommodation_premium_eur": 420.0, "daily_food_eur": 52.0, "daily_local_transport_eur": 10.0, "crowding_index": 0.84}'::jsonb,
    0.8400
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'dubai'), 1, 19.30, 16.00, 2.4, '{"avg_precipitation_mm": 16.0, "rainy_days": 2.4}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 2, 20.60, 24.00, 2.9, '{"avg_precipitation_mm": 24.0, "rainy_days": 2.9}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 3, 23.40, 22.00, 2.7, '{"avg_precipitation_mm": 22.0, "rainy_days": 2.7}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 4, 27.30, 8.00, 1.3, '{"avg_precipitation_mm": 8.0, "rainy_days": 1.3}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 5, 31.60, 1.00, 0.3, '{"avg_precipitation_mm": 1.0, "rainy_days": 0.3}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 6, 34.10, 0.00, 0.1, '{"avg_precipitation_mm": 0.0, "rainy_days": 0.1}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 7, 35.90, 1.00, 0.2, '{"avg_precipitation_mm": 1.0, "rainy_days": 0.2}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 8, 36.10, 0.00, 0.1, '{"avg_precipitation_mm": 0.0, "rainy_days": 0.1}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 9, 33.40, 0.00, 0.1, '{"avg_precipitation_mm": 0.0, "rainy_days": 0.1}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 10, 29.80, 2.00, 0.4, '{"avg_precipitation_mm": 2.0, "rainy_days": 0.4}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 11, 25.20, 4.00, 0.8, '{"avg_precipitation_mm": 4.0, "rainy_days": 0.8}'::jsonb),
    ((select id from public.destinations where slug = 'dubai'), 12, 21.10, 15.00, 2.2, '{"avg_precipitation_mm": 15.0, "rainy_days": 2.2}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'dcf7bf89-92a3-51bf-93c7-26662312063e'::uuid,
    'mamaia',
    'Mamaia',
    'Romania',
    'beach_seaside',
    44.2440,
    28.6227,
    'Europe/Bucharest',
    'Wide Black Sea sandy strip bordered by Lake Siutghiol, boardwalks, and summer beach clubs.',
    array['landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'mamaia'),
    0.2800,
    0.3400,
    0.3600,
    0.6800,
    0.5500,
    0.8400,
    0.8200,
    0.0000,
    '{"culture": 0.28, "nature": 0.34, "adventure": 0.36, "relaxation": 0.68, "gastronomy": 0.55, "nightlife": 0.84, "beach": 0.82, "winter_sports": 0.0}'::jsonb,
    115.00,
    44.00,
    82.00,
    165.00,
    28.00,
    5.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 115.0, "accommodation_economy_eur": 44.0, "accommodation_standard_eur": 82.0, "accommodation_premium_eur": 165.0, "daily_food_eur": 28.0, "daily_local_transport_eur": 5.0, "crowding_index": 0.66}'::jsonb,
    0.6600
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'mamaia'), 1, 1.10, 31.00, 6.1, '{"avg_precipitation_mm": 31.0, "rainy_days": 6.1}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 2, 2.30, 27.00, 5.4, '{"avg_precipitation_mm": 27.0, "rainy_days": 5.4}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 3, 5.80, 29.00, 5.8, '{"avg_precipitation_mm": 29.0, "rainy_days": 5.8}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 4, 10.70, 34.00, 6.2, '{"avg_precipitation_mm": 34.0, "rainy_days": 6.2}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 5, 16.20, 41.00, 6.7, '{"avg_precipitation_mm": 41.0, "rainy_days": 6.7}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 6, 20.80, 46.00, 6.5, '{"avg_precipitation_mm": 46.0, "rainy_days": 6.5}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 7, 23.20, 38.00, 5.1, '{"avg_precipitation_mm": 38.0, "rainy_days": 5.1}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 8, 23.00, 34.00, 4.6, '{"avg_precipitation_mm": 34.0, "rainy_days": 4.6}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 9, 18.60, 38.00, 4.9, '{"avg_precipitation_mm": 38.0, "rainy_days": 4.9}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 10, 13.10, 36.00, 5.2, '{"avg_precipitation_mm": 36.0, "rainy_days": 5.2}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 11, 7.50, 39.00, 6.4, '{"avg_precipitation_mm": 39.0, "rainy_days": 6.4}'::jsonb),
    ((select id from public.destinations where slug = 'mamaia'), 12, 3.00, 36.00, 6.5, '{"avg_precipitation_mm": 36.0, "rainy_days": 6.5}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'aa509866-bdba-5be8-9ffb-48579bc21afc'::uuid,
    'ibiza',
    'Ibiza',
    'Spain',
    'beach_seaside',
    38.9067,
    1.4206,
    'Europe/Madrid',
    'Pine-fringed coves, fortified Dalt Vila streets, sunset beaches, and world-famous clubs.',
    array['landmark', 'restaurant', 'cafe', 'nature', 'adventure', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'ibiza'),
    0.4600,
    0.6200,
    0.4800,
    0.6800,
    0.7000,
    0.9800,
    0.9400,
    0.0000,
    '{"culture": 0.46, "nature": 0.62, "adventure": 0.48, "relaxation": 0.68, "gastronomy": 0.7, "nightlife": 0.98, "beach": 0.94, "winter_sports": 0.0}'::jsonb,
    230.00,
    92.00,
    170.00,
    355.00,
    48.00,
    12.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 230.0, "accommodation_economy_eur": 92.0, "accommodation_standard_eur": 170.0, "accommodation_premium_eur": 355.0, "daily_food_eur": 48.0, "daily_local_transport_eur": 12.0, "crowding_index": 0.88}'::jsonb,
    0.8800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'ibiza'), 1, 11.60, 38.00, 5.1, '{"avg_precipitation_mm": 38.0, "rainy_days": 5.1}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 2, 11.90, 32.00, 4.6, '{"avg_precipitation_mm": 32.0, "rainy_days": 4.6}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 3, 13.40, 31.00, 4.2, '{"avg_precipitation_mm": 31.0, "rainy_days": 4.2}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 4, 15.60, 32.00, 4.3, '{"avg_precipitation_mm": 32.0, "rainy_days": 4.3}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 5, 18.80, 27.00, 3.6, '{"avg_precipitation_mm": 27.0, "rainy_days": 3.6}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 6, 22.60, 12.00, 1.9, '{"avg_precipitation_mm": 12.0, "rainy_days": 1.9}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 7, 25.50, 5.00, 0.9, '{"avg_precipitation_mm": 5.0, "rainy_days": 0.9}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 8, 26.10, 16.00, 1.8, '{"avg_precipitation_mm": 16.0, "rainy_days": 1.8}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 9, 23.50, 48.00, 4.3, '{"avg_precipitation_mm": 48.0, "rainy_days": 4.3}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 10, 19.80, 62.00, 5.8, '{"avg_precipitation_mm": 62.0, "rainy_days": 5.8}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 11, 15.40, 51.00, 5.4, '{"avg_precipitation_mm": 51.0, "rainy_days": 5.4}'::jsonb),
    ((select id from public.destinations where slug = 'ibiza'), 12, 12.70, 44.00, 5.3, '{"avg_precipitation_mm": 44.0, "rainy_days": 5.3}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'f78eee6d-4453-5d33-bbdb-3b7594440445'::uuid,
    'tenerife',
    'Tenerife',
    'Spain',
    'beach_seaside',
    28.2916,
    -16.6291,
    'Atlantic/Canary',
    'Year-round mild Atlantic coast, volcanic Teide landscapes, black-sand beaches, and forests.',
    array['landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure', 'entertainment']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'tenerife'),
    0.4200,
    0.8800,
    0.7800,
    0.8600,
    0.6800,
    0.5600,
    0.8200,
    0.0000,
    '{"culture": 0.42, "nature": 0.88, "adventure": 0.78, "relaxation": 0.86, "gastronomy": 0.68, "nightlife": 0.56, "beach": 0.82, "winter_sports": 0.0}'::jsonb,
    163.00,
    64.00,
    118.00,
    230.00,
    36.00,
    9.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 163.0, "accommodation_economy_eur": 64.0, "accommodation_standard_eur": 118.0, "accommodation_premium_eur": 230.0, "daily_food_eur": 36.0, "daily_local_transport_eur": 9.0, "crowding_index": 0.72}'::jsonb,
    0.7200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'tenerife'), 1, 17.60, 36.00, 4.6, '{"avg_precipitation_mm": 36.0, "rainy_days": 4.6}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 2, 17.70, 33.00, 4.2, '{"avg_precipitation_mm": 33.0, "rainy_days": 4.2}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 3, 18.40, 27.00, 3.8, '{"avg_precipitation_mm": 27.0, "rainy_days": 3.8}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 4, 19.20, 16.00, 2.7, '{"avg_precipitation_mm": 16.0, "rainy_days": 2.7}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 5, 20.60, 7.00, 1.4, '{"avg_precipitation_mm": 7.0, "rainy_days": 1.4}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 6, 22.50, 2.00, 0.6, '{"avg_precipitation_mm": 2.0, "rainy_days": 0.6}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 7, 24.40, 1.00, 0.4, '{"avg_precipitation_mm": 1.0, "rainy_days": 0.4}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 8, 25.10, 2.00, 0.5, '{"avg_precipitation_mm": 2.0, "rainy_days": 0.5}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 9, 24.50, 8.00, 1.4, '{"avg_precipitation_mm": 8.0, "rainy_days": 1.4}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 10, 22.80, 26.00, 3.5, '{"avg_precipitation_mm": 26.0, "rainy_days": 3.5}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 11, 20.50, 41.00, 4.9, '{"avg_precipitation_mm": 41.0, "rainy_days": 4.9}'::jsonb),
    ((select id from public.destinations where slug = 'tenerife'), 12, 18.60, 44.00, 5.2, '{"avg_precipitation_mm": 44.0, "rainy_days": 5.2}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '515345bf-3309-5a8a-8d9d-8eb2ebf98da9'::uuid,
    'mykonos',
    'Mykonos',
    'Greece',
    'beach_seaside',
    37.4467,
    25.3289,
    'Europe/Athens',
    'Cycladic windmills, Little Venice waterfronts, sheltered sandy bays, and vibrant nightlife.',
    array['landmark', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'mykonos'),
    0.4500,
    0.4600,
    0.4000,
    0.6600,
    0.7800,
    0.9500,
    0.9000,
    0.0000,
    '{"culture": 0.45, "nature": 0.46, "adventure": 0.4, "relaxation": 0.66, "gastronomy": 0.78, "nightlife": 0.95, "beach": 0.9, "winter_sports": 0.0}'::jsonb,
    263.00,
    105.00,
    195.00,
    410.00,
    56.00,
    12.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 263.0, "accommodation_economy_eur": 105.0, "accommodation_standard_eur": 195.0, "accommodation_premium_eur": 410.0, "daily_food_eur": 56.0, "daily_local_transport_eur": 12.0, "crowding_index": 0.92}'::jsonb,
    0.9200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'mykonos'), 1, 11.20, 72.00, 8.6, '{"avg_precipitation_mm": 72.0, "rainy_days": 8.6}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 2, 11.40, 58.00, 7.4, '{"avg_precipitation_mm": 58.0, "rainy_days": 7.4}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 3, 12.80, 46.00, 6.1, '{"avg_precipitation_mm": 46.0, "rainy_days": 6.1}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 4, 15.40, 22.00, 3.4, '{"avg_precipitation_mm": 22.0, "rainy_days": 3.4}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 5, 19.20, 12.00, 2.0, '{"avg_precipitation_mm": 12.0, "rainy_days": 2.0}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 6, 23.00, 3.00, 0.6, '{"avg_precipitation_mm": 3.0, "rainy_days": 0.6}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 7, 24.90, 1.00, 0.2, '{"avg_precipitation_mm": 1.0, "rainy_days": 0.2}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 8, 25.00, 1.00, 0.2, '{"avg_precipitation_mm": 1.0, "rainy_days": 0.2}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 9, 22.60, 12.00, 1.5, '{"avg_precipitation_mm": 12.0, "rainy_days": 1.5}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 10, 19.00, 38.00, 4.3, '{"avg_precipitation_mm": 38.0, "rainy_days": 4.3}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 11, 15.50, 62.00, 6.9, '{"avg_precipitation_mm": 62.0, "rainy_days": 6.9}'::jsonb),
    ((select id from public.destinations where slug = 'mykonos'), 12, 12.60, 78.00, 8.9, '{"avg_precipitation_mm": 78.0, "rainy_days": 8.9}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '3177fbe0-bfc1-554f-a523-380ca9e5bda3'::uuid,
    'miami',
    'Miami',
    'United States',
    'beach_seaside',
    25.7617,
    -80.1918,
    'America/New_York',
    'Art Deco oceanfront, warm Atlantic beaches, Latin-influenced neighborhoods, and nightlife.',
    array['museum', 'landmark', 'park', 'restaurant', 'cafe', 'nature', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'miami'),
    0.5800,
    0.4800,
    0.4600,
    0.7800,
    0.8200,
    0.9000,
    0.8800,
    0.0000,
    '{"culture": 0.58, "nature": 0.48, "adventure": 0.46, "relaxation": 0.78, "gastronomy": 0.82, "nightlife": 0.9, "beach": 0.88, "winter_sports": 0.0}'::jsonb,
    271.00,
    105.00,
    195.00,
    360.00,
    62.00,
    14.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 271.0, "accommodation_economy_eur": 105.0, "accommodation_standard_eur": 195.0, "accommodation_premium_eur": 360.0, "daily_food_eur": 62.0, "daily_local_transport_eur": 14.0, "crowding_index": 0.82}'::jsonb,
    0.8200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'miami'), 1, 20.10, 44.00, 5.4, '{"avg_precipitation_mm": 44.0, "rainy_days": 5.4}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 2, 21.10, 54.00, 5.6, '{"avg_precipitation_mm": 54.0, "rainy_days": 5.6}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 3, 22.60, 68.00, 6.1, '{"avg_precipitation_mm": 68.0, "rainy_days": 6.1}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 4, 24.40, 84.00, 6.8, '{"avg_precipitation_mm": 84.0, "rainy_days": 6.8}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 5, 26.60, 138.00, 10.4, '{"avg_precipitation_mm": 138.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 6, 28.20, 246.00, 15.6, '{"avg_precipitation_mm": 246.0, "rainy_days": 15.6}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 7, 28.90, 165.00, 13.8, '{"avg_precipitation_mm": 165.0, "rainy_days": 13.8}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 8, 29.00, 224.00, 16.1, '{"avg_precipitation_mm": 224.0, "rainy_days": 16.1}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 9, 28.20, 249.00, 16.4, '{"avg_precipitation_mm": 249.0, "rainy_days": 16.4}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 10, 26.30, 161.00, 12.2, '{"avg_precipitation_mm": 161.0, "rainy_days": 12.2}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 11, 23.60, 83.00, 7.6, '{"avg_precipitation_mm": 83.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'miami'), 12, 21.40, 52.00, 5.8, '{"avg_precipitation_mm": 52.0, "rainy_days": 5.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'bdffe258-9a31-5c44-aaca-280bd5d2909a'::uuid,
    'punta-cana',
    'Punta Cana',
    'Dominican Republic',
    'beach_seaside',
    18.5601,
    -68.3725,
    'America/Santo_Domingo',
    'Palm-lined Caribbean white sands, turquoise reefs, water sports, and coastal relaxation.',
    array['restaurant', 'cafe', 'nature', 'adventure', 'entertainment', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'punta-cana'),
    0.2000,
    0.6800,
    0.5600,
    0.9600,
    0.5600,
    0.5400,
    0.9800,
    0.0000,
    '{"culture": 0.2, "nature": 0.68, "adventure": 0.56, "relaxation": 0.96, "gastronomy": 0.56, "nightlife": 0.54, "beach": 0.98, "winter_sports": 0.0}'::jsonb,
    188.00,
    72.00,
    140.00,
    290.00,
    38.00,
    10.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 188.0, "accommodation_economy_eur": 72.0, "accommodation_standard_eur": 140.0, "accommodation_premium_eur": 290.0, "daily_food_eur": 38.0, "daily_local_transport_eur": 10.0, "crowding_index": 0.74}'::jsonb,
    0.7400
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'punta-cana'), 1, 24.80, 62.00, 8.4, '{"avg_precipitation_mm": 62.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 2, 24.90, 51.00, 7.1, '{"avg_precipitation_mm": 51.0, "rainy_days": 7.1}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 3, 25.40, 52.00, 6.9, '{"avg_precipitation_mm": 52.0, "rainy_days": 6.9}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 4, 26.10, 66.00, 7.6, '{"avg_precipitation_mm": 66.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 5, 27.00, 114.00, 10.4, '{"avg_precipitation_mm": 114.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 6, 27.80, 96.00, 9.2, '{"avg_precipitation_mm": 96.0, "rainy_days": 9.2}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 7, 28.10, 84.00, 9.1, '{"avg_precipitation_mm": 84.0, "rainy_days": 9.1}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 8, 28.30, 106.00, 10.2, '{"avg_precipitation_mm": 106.0, "rainy_days": 10.2}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 9, 28.00, 124.00, 11.1, '{"avg_precipitation_mm": 124.0, "rainy_days": 11.1}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 10, 27.40, 138.00, 11.6, '{"avg_precipitation_mm": 138.0, "rainy_days": 11.6}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 11, 26.30, 116.00, 10.8, '{"avg_precipitation_mm": 116.0, "rainy_days": 10.8}'::jsonb),
    ((select id from public.destinations where slug = 'punta-cana'), 12, 25.30, 79.00, 9.2, '{"avg_precipitation_mm": 79.0, "rainy_days": 9.2}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'ffb1f1ba-2374-52aa-829b-36ae0c1c5d83'::uuid,
    'val-thorens',
    'Val Thorens',
    'France',
    'mountain_ski',
    45.2980,
    6.5800,
    'Europe/Paris',
    'High-altitude French Alps ski resort with extensive slopes, mountain huts, and alpine trails.',
    array['restaurant', 'cafe', 'nature', 'adventure', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'val-thorens'),
    0.1800,
    0.8400,
    0.8800,
    0.5600,
    0.5800,
    0.7400,
    0.0000,
    0.9800,
    '{"culture": 0.18, "nature": 0.84, "adventure": 0.88, "relaxation": 0.56, "gastronomy": 0.58, "nightlife": 0.74, "beach": 0.0, "winter_sports": 0.98}'::jsonb,
    245.00,
    95.00,
    185.00,
    340.00,
    52.00,
    8.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 245.0, "accommodation_economy_eur": 95.0, "accommodation_standard_eur": 185.0, "accommodation_premium_eur": 340.0, "daily_food_eur": 52.0, "daily_local_transport_eur": 8.0, "crowding_index": 0.74}'::jsonb,
    0.7400
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'val-thorens'), 1, -6.20, 86.00, 11.4, '{"avg_precipitation_mm": 86.0, "rainy_days": 11.4}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 2, -5.80, 78.00, 10.2, '{"avg_precipitation_mm": 78.0, "rainy_days": 10.2}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 3, -3.10, 82.00, 10.6, '{"avg_precipitation_mm": 82.0, "rainy_days": 10.6}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 4, 0.20, 76.00, 10.1, '{"avg_precipitation_mm": 76.0, "rainy_days": 10.1}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 5, 4.80, 89.00, 11.8, '{"avg_precipitation_mm": 89.0, "rainy_days": 11.8}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 6, 9.10, 92.00, 11.4, '{"avg_precipitation_mm": 92.0, "rainy_days": 11.4}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 7, 11.80, 84.00, 9.8, '{"avg_precipitation_mm": 84.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 8, 11.60, 88.00, 10.1, '{"avg_precipitation_mm": 88.0, "rainy_days": 10.1}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 9, 7.90, 82.00, 9.6, '{"avg_precipitation_mm": 82.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 10, 3.60, 86.00, 10.4, '{"avg_precipitation_mm": 86.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 11, -1.80, 94.00, 11.6, '{"avg_precipitation_mm": 94.0, "rainy_days": 11.6}'::jsonb),
    ((select id from public.destinations where slug = 'val-thorens'), 12, -5.10, 92.00, 11.8, '{"avg_precipitation_mm": 92.0, "rainy_days": 11.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '19ba8d55-db96-5028-9127-762632d5340b'::uuid,
    'cortina-dampezzo',
    'Cortina d''Ampezzo',
    'Italy',
    'mountain_ski',
    46.5405,
    12.1357,
    'Europe/Rome',
    'Dramatic Dolomite peaks, winter ski runs, summer via ferrata routes, and alpine cafes.',
    array['landmark', 'restaurant', 'cafe', 'nature', 'adventure']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'cortina-dampezzo'),
    0.3600,
    0.9200,
    0.8600,
    0.7000,
    0.7800,
    0.4400,
    0.0000,
    0.9400,
    '{"culture": 0.36, "nature": 0.92, "adventure": 0.86, "relaxation": 0.7, "gastronomy": 0.78, "nightlife": 0.44, "beach": 0.0, "winter_sports": 0.94}'::jsonb,
    247.00,
    88.00,
    185.00,
    365.00,
    54.00,
    8.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 247.0, "accommodation_economy_eur": 88.0, "accommodation_standard_eur": 185.0, "accommodation_premium_eur": 365.0, "daily_food_eur": 54.0, "daily_local_transport_eur": 8.0, "crowding_index": 0.68}'::jsonb,
    0.6800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 1, -4.50, 48.00, 7.2, '{"avg_precipitation_mm": 48.0, "rainy_days": 7.2}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 2, -3.20, 44.00, 6.6, '{"avg_precipitation_mm": 44.0, "rainy_days": 6.6}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 3, 0.80, 58.00, 7.8, '{"avg_precipitation_mm": 58.0, "rainy_days": 7.8}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 4, 4.90, 78.00, 9.4, '{"avg_precipitation_mm": 78.0, "rainy_days": 9.4}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 5, 9.70, 108.00, 11.8, '{"avg_precipitation_mm": 108.0, "rainy_days": 11.8}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 6, 13.60, 124.00, 12.6, '{"avg_precipitation_mm": 124.0, "rainy_days": 12.6}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 7, 15.80, 132.00, 12.2, '{"avg_precipitation_mm": 132.0, "rainy_days": 12.2}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 8, 15.30, 121.00, 11.6, '{"avg_precipitation_mm": 121.0, "rainy_days": 11.6}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 9, 11.40, 96.00, 9.4, '{"avg_precipitation_mm": 96.0, "rainy_days": 9.4}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 10, 6.40, 89.00, 8.9, '{"avg_precipitation_mm": 89.0, "rainy_days": 8.9}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 11, 0.80, 82.00, 9.1, '{"avg_precipitation_mm": 82.0, "rainy_days": 9.1}'::jsonb),
    ((select id from public.destinations where slug = 'cortina-dampezzo'), 12, -3.40, 56.00, 7.6, '{"avg_precipitation_mm": 56.0, "rainy_days": 7.6}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '6408d479-b643-5ebd-80f0-607d8a31a097'::uuid,
    'bansko',
    'Bansko',
    'Bulgaria',
    'mountain_ski',
    41.8383,
    23.4885,
    'Europe/Sofia',
    'Pirin Mountain ski slopes, stone-built old town taverns, and scenic summer pine trails.',
    array['landmark', 'restaurant', 'cafe', 'nature', 'adventure', 'nightlife']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'bansko'),
    0.3800,
    0.8200,
    0.8000,
    0.6600,
    0.6000,
    0.6600,
    0.0000,
    0.8400,
    '{"culture": 0.38, "nature": 0.82, "adventure": 0.8, "relaxation": 0.66, "gastronomy": 0.6, "nightlife": 0.66, "beach": 0.0, "winter_sports": 0.84}'::jsonb,
    95.00,
    38.00,
    68.00,
    135.00,
    22.00,
    5.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 95.0, "accommodation_economy_eur": 38.0, "accommodation_standard_eur": 68.0, "accommodation_premium_eur": 135.0, "daily_food_eur": 22.0, "daily_local_transport_eur": 5.0, "crowding_index": 0.56}'::jsonb,
    0.5600
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'bansko'), 1, -2.40, 52.00, 8.4, '{"avg_precipitation_mm": 52.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 2, -0.80, 46.00, 7.6, '{"avg_precipitation_mm": 46.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 3, 3.10, 48.00, 8.1, '{"avg_precipitation_mm": 48.0, "rainy_days": 8.1}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 4, 8.00, 56.00, 8.6, '{"avg_precipitation_mm": 56.0, "rainy_days": 8.6}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 5, 12.80, 74.00, 10.4, '{"avg_precipitation_mm": 74.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 6, 16.50, 72.00, 9.8, '{"avg_precipitation_mm": 72.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 7, 18.80, 58.00, 7.8, '{"avg_precipitation_mm": 58.0, "rainy_days": 7.8}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 8, 18.50, 46.00, 6.5, '{"avg_precipitation_mm": 46.0, "rainy_days": 6.5}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 9, 14.40, 44.00, 6.2, '{"avg_precipitation_mm": 44.0, "rainy_days": 6.2}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 10, 9.20, 51.00, 7.1, '{"avg_precipitation_mm": 51.0, "rainy_days": 7.1}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 11, 4.10, 61.00, 8.4, '{"avg_precipitation_mm": 61.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'bansko'), 12, -0.70, 58.00, 8.8, '{"avg_precipitation_mm": 58.0, "rainy_days": 8.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '25a3917b-58ec-592c-b009-8039b0d57a3c'::uuid,
    'poiana-brasov',
    'Poiana Brașov',
    'Romania',
    'mountain_ski',
    45.5955,
    25.5535,
    'Europe/Bucharest',
    'Carpathian ski resort nestled under Postavaru Massif, close to medieval Brasov.',
    array['landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'poiana-brasov'),
    0.4800,
    0.8600,
    0.7800,
    0.7200,
    0.6200,
    0.4800,
    0.0000,
    0.7600,
    '{"culture": 0.48, "nature": 0.86, "adventure": 0.78, "relaxation": 0.72, "gastronomy": 0.62, "nightlife": 0.48, "beach": 0.0, "winter_sports": 0.76}'::jsonb,
    131.00,
    48.00,
    95.00,
    175.00,
    30.00,
    6.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 131.0, "accommodation_economy_eur": 48.0, "accommodation_standard_eur": 95.0, "accommodation_premium_eur": 175.0, "daily_food_eur": 30.0, "daily_local_transport_eur": 6.0, "crowding_index": 0.58}'::jsonb,
    0.5800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'poiana-brasov'), 1, -4.20, 44.00, 8.6, '{"avg_precipitation_mm": 44.0, "rainy_days": 8.6}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 2, -2.60, 41.00, 7.9, '{"avg_precipitation_mm": 41.0, "rainy_days": 7.9}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 3, 1.40, 49.00, 8.8, '{"avg_precipitation_mm": 49.0, "rainy_days": 8.8}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 4, 6.80, 68.00, 9.8, '{"avg_precipitation_mm": 68.0, "rainy_days": 9.8}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 5, 11.90, 96.00, 12.1, '{"avg_precipitation_mm": 96.0, "rainy_days": 12.1}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 6, 15.20, 112.00, 12.4, '{"avg_precipitation_mm": 112.0, "rainy_days": 12.4}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 7, 17.10, 104.00, 11.2, '{"avg_precipitation_mm": 104.0, "rainy_days": 11.2}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 8, 16.90, 86.00, 9.6, '{"avg_precipitation_mm": 86.0, "rainy_days": 9.6}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 9, 12.60, 66.00, 8.1, '{"avg_precipitation_mm": 66.0, "rainy_days": 8.1}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 10, 7.40, 54.00, 7.6, '{"avg_precipitation_mm": 54.0, "rainy_days": 7.6}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 11, 2.10, 48.00, 8.2, '{"avg_precipitation_mm": 48.0, "rainy_days": 8.2}'::jsonb),
    ((select id from public.destinations where slug = 'poiana-brasov'), 12, -2.40, 46.00, 8.8, '{"avg_precipitation_mm": 46.0, "rainy_days": 8.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '52838735-8b04-53bf-9d4c-6c7a6aac166c'::uuid,
    'interlaken',
    'Interlaken',
    'Switzerland',
    'nature_adventure',
    46.6863,
    7.8632,
    'Europe/Zurich',
    'Emerald lakes, Jungfrau mountain railways, paragliding valleys, and panoramic alpine trails.',
    array['landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'interlaken'),
    0.3600,
    0.9800,
    0.9400,
    0.7600,
    0.5800,
    0.3400,
    0.0000,
    0.7600,
    '{"culture": 0.36, "nature": 0.98, "adventure": 0.94, "relaxation": 0.76, "gastronomy": 0.58, "nightlife": 0.34, "beach": 0.0, "winter_sports": 0.76}'::jsonb,
    287.00,
    115.00,
    205.00,
    395.00,
    64.00,
    18.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 287.0, "accommodation_economy_eur": 115.0, "accommodation_standard_eur": 205.0, "accommodation_premium_eur": 395.0, "daily_food_eur": 64.0, "daily_local_transport_eur": 18.0, "crowding_index": 0.72}'::jsonb,
    0.7200
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'interlaken'), 1, -0.40, 74.00, 10.2, '{"avg_precipitation_mm": 74.0, "rainy_days": 10.2}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 2, 0.80, 68.00, 9.4, '{"avg_precipitation_mm": 68.0, "rainy_days": 9.4}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 3, 4.60, 78.00, 10.6, '{"avg_precipitation_mm": 78.0, "rainy_days": 10.6}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 4, 8.40, 88.00, 11.2, '{"avg_precipitation_mm": 88.0, "rainy_days": 11.2}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 5, 12.80, 118.00, 12.8, '{"avg_precipitation_mm": 118.0, "rainy_days": 12.8}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 6, 16.20, 134.00, 13.1, '{"avg_precipitation_mm": 134.0, "rainy_days": 13.1}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 7, 18.20, 138.00, 12.4, '{"avg_precipitation_mm": 138.0, "rainy_days": 12.4}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 8, 17.60, 136.00, 12.2, '{"avg_precipitation_mm": 136.0, "rainy_days": 12.2}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 9, 13.80, 104.00, 10.4, '{"avg_precipitation_mm": 104.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 10, 9.20, 88.00, 10.1, '{"avg_precipitation_mm": 88.0, "rainy_days": 10.1}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 11, 4.00, 86.00, 10.6, '{"avg_precipitation_mm": 86.0, "rainy_days": 10.6}'::jsonb),
    ((select id from public.destinations where slug = 'interlaken'), 12, 0.50, 82.00, 10.8, '{"avg_precipitation_mm": 82.0, "rainy_days": 10.8}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    '69f441ba-bd7d-5955-83f0-5f68ace30ac4'::uuid,
    'bled',
    'Bled',
    'Slovenia',
    'nature_adventure',
    46.3683,
    14.1146,
    'Europe/Ljubljana',
    'Glacial alpine lake with an island church, clifftop castle, and Julian Alps gorge walks.',
    array['landmark', 'park', 'restaurant', 'cafe', 'nature', 'adventure']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'bled'),
    0.5200,
    0.9600,
    0.7800,
    0.8600,
    0.6000,
    0.2800,
    0.0500,
    0.3600,
    '{"culture": 0.52, "nature": 0.96, "adventure": 0.78, "relaxation": 0.86, "gastronomy": 0.6, "nightlife": 0.28, "beach": 0.05, "winter_sports": 0.36}'::jsonb,
    149.00,
    58.00,
    108.00,
    210.00,
    34.00,
    7.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 149.0, "accommodation_economy_eur": 58.0, "accommodation_standard_eur": 108.0, "accommodation_premium_eur": 210.0, "daily_food_eur": 34.0, "daily_local_transport_eur": 7.0, "crowding_index": 0.68}'::jsonb,
    0.6800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'bled'), 1, -0.80, 72.00, 8.4, '{"avg_precipitation_mm": 72.0, "rainy_days": 8.4}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 2, 0.90, 69.00, 7.9, '{"avg_precipitation_mm": 69.0, "rainy_days": 7.9}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 3, 5.10, 86.00, 9.1, '{"avg_precipitation_mm": 86.0, "rainy_days": 9.1}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 4, 9.60, 102.00, 10.2, '{"avg_precipitation_mm": 102.0, "rainy_days": 10.2}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 5, 14.40, 118.00, 11.4, '{"avg_precipitation_mm": 118.0, "rainy_days": 11.4}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 6, 18.00, 134.00, 11.8, '{"avg_precipitation_mm": 134.0, "rainy_days": 11.8}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 7, 19.90, 128.00, 10.8, '{"avg_precipitation_mm": 128.0, "rainy_days": 10.8}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 8, 19.30, 132.00, 10.6, '{"avg_precipitation_mm": 132.0, "rainy_days": 10.6}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 9, 15.00, 142.00, 10.4, '{"avg_precipitation_mm": 142.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 10, 9.90, 138.00, 10.8, '{"avg_precipitation_mm": 138.0, "rainy_days": 10.8}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 11, 4.50, 126.00, 10.9, '{"avg_precipitation_mm": 126.0, "rainy_days": 10.9}'::jsonb),
    ((select id from public.destinations where slug = 'bled'), 12, 0.30, 94.00, 9.6, '{"avg_precipitation_mm": 94.0, "rainy_days": 9.6}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

insert into public.destinations (
    id, slug, city, country, primary_category, latitude, longitude,
    timezone, description, supported_categories, active
) values (
    'bd778d4f-3c4c-59c1-8f24-5c36d9c43d8a'::uuid,
    'tromso',
    'Tromsø',
    'Norway',
    'nature_adventure',
    69.6492,
    18.9553,
    'Europe/Oslo',
    'Arctic fjord capital known for northern lights, midnight sun hikes, and polar heritage.',
    array['museum', 'landmark', 'restaurant', 'cafe', 'nature', 'adventure']::text[],
    true
)
on conflict (slug) do update set
    city = excluded.city,
    country = excluded.country,
    primary_category = excluded.primary_category,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    timezone = excluded.timezone,
    description = excluded.description,
    supported_categories = excluded.supported_categories;

insert into public.destination_features (
    destination_id,
    culture_score, nature_score, adventure_score, relaxation_score,
    gastronomy_score, nightlife_score, beach_score, winter_sports_score,
    interest_category_scores,
    indicative_daily_cost_eur, accommodation_economy_eur,
    accommodation_standard_eur, accommodation_premium_eur,
    daily_food_eur, daily_local_transport_eur,
    affordability_indicators, crowding_index
) values (
    (select id from public.destinations where slug = 'tromso'),
    0.4800,
    0.9600,
    0.8600,
    0.6600,
    0.5600,
    0.4600,
    0.0000,
    0.6200,
    '{"culture": 0.48, "nature": 0.96, "adventure": 0.86, "relaxation": 0.66, "gastronomy": 0.56, "nightlife": 0.46, "beach": 0.0, "winter_sports": 0.62}'::jsonb,
    239.00,
    92.00,
    170.00,
    295.00,
    58.00,
    11.00,
    '{"currency": "EUR", "indicative_daily_cost_eur": 239.0, "accommodation_economy_eur": 92.0, "accommodation_standard_eur": 170.0, "accommodation_premium_eur": 295.0, "daily_food_eur": 58.0, "daily_local_transport_eur": 11.0, "crowding_index": 0.48}'::jsonb,
    0.4800
)
on conflict (destination_id) do update set
    culture_score = excluded.culture_score,
    nature_score = excluded.nature_score,
    adventure_score = excluded.adventure_score,
    relaxation_score = excluded.relaxation_score,
    gastronomy_score = excluded.gastronomy_score,
    nightlife_score = excluded.nightlife_score,
    beach_score = excluded.beach_score,
    winter_sports_score = excluded.winter_sports_score,
    interest_category_scores = excluded.interest_category_scores,
    indicative_daily_cost_eur = excluded.indicative_daily_cost_eur,
    accommodation_economy_eur = excluded.accommodation_economy_eur,
    accommodation_standard_eur = excluded.accommodation_standard_eur,
    accommodation_premium_eur = excluded.accommodation_premium_eur,
    daily_food_eur = excluded.daily_food_eur,
    daily_local_transport_eur = excluded.daily_local_transport_eur,
    affordability_indicators = excluded.affordability_indicators,
    crowding_index = excluded.crowding_index;

insert into public.destination_monthly_climate (
    destination_id, month, avg_temp_c, avg_precipitation_mm,
    rainy_days, precipitation_indicators
) values
    ((select id from public.destinations where slug = 'tromso'), 1, -4.10, 98.00, 14.2, '{"avg_precipitation_mm": 98.0, "rainy_days": 14.2}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 2, -4.20, 86.00, 12.8, '{"avg_precipitation_mm": 86.0, "rainy_days": 12.8}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 3, -2.50, 76.00, 12.4, '{"avg_precipitation_mm": 76.0, "rainy_days": 12.4}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 4, 0.80, 64.00, 11.2, '{"avg_precipitation_mm": 64.0, "rainy_days": 11.2}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 5, 5.10, 52.00, 10.4, '{"avg_precipitation_mm": 52.0, "rainy_days": 10.4}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 6, 9.40, 58.00, 10.8, '{"avg_precipitation_mm": 58.0, "rainy_days": 10.8}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 7, 12.10, 72.00, 11.6, '{"avg_precipitation_mm": 72.0, "rainy_days": 11.6}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 8, 11.20, 82.00, 12.4, '{"avg_precipitation_mm": 82.0, "rainy_days": 12.4}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 9, 7.20, 104.00, 13.8, '{"avg_precipitation_mm": 104.0, "rainy_days": 13.8}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 10, 2.80, 124.00, 15.2, '{"avg_precipitation_mm": 124.0, "rainy_days": 15.2}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 11, -0.80, 102.00, 13.9, '{"avg_precipitation_mm": 102.0, "rainy_days": 13.9}'::jsonb),
    ((select id from public.destinations where slug = 'tromso'), 12, -2.90, 108.00, 14.6, '{"avg_precipitation_mm": 108.0, "rainy_days": 14.6}'::jsonb)
on conflict (destination_id, month) do update set
    avg_temp_c = excluded.avg_temp_c,
    avg_precipitation_mm = excluded.avg_precipitation_mm,
    rainy_days = excluded.rainy_days,
    precipitation_indicators = excluded.precipitation_indicators;

do $$
begin
    if to_regclass('public.points_of_interest') is not null then
        update public.points_of_interest as poi
        set destination_id = dest.id
        from public.destinations as dest
        where poi.destination_slug = dest.slug
          and poi.destination_id is distinct from dest.id;
    end if;

    if to_regclass('public.destination_poi_coverage') is not null then
        update public.destination_poi_coverage as cov
        set destination_id = dest.id
        from public.destinations as dest
        where cov.destination_slug = dest.slug
          and cov.destination_id is distinct from dest.id;
    end if;
end;
$$;
