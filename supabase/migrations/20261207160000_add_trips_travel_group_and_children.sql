-- Who travels on a trip: the group type and how many of the travelers are children.
-- Both are optional for existing trips: travel_group stays null and children_count is 0.

alter table public.trips
    add column travel_group text
        check (travel_group is null or travel_group in ('solo', 'couple', 'family', 'friends')),
    add column children_count integer not null default 0
        check (children_count >= 0);

-- At least one traveler is an adult.
alter table public.trips
    add constraint trips_children_less_than_travelers_check
        check (children_count < traveler_count);

comment on column public.trips.travel_group is
    'Who travels together: solo, couple, family or friends. Null for trips created before it was asked.';
comment on column public.trips.children_count is
    'How many of traveler_count are children.';
