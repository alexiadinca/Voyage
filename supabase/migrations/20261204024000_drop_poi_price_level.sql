-- Drop unused price_level column from public.points_of_interest (VOY-140).
-- Live Google Maps scrapes across multiple countries returned <0.3% price_range coverage,
-- so price tier filtering and storage are removed rather than keeping a permanently null column.

alter table public.points_of_interest
  drop column if exists price_level;
