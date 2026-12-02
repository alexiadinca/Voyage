-- Audit log for manual destination feature review and score corrections (VOY-134).
-- RLS is enabled with no client policies; only the backend service reads and writes it.

create table public.destination_feature_changes (
    id              uuid           primary key default extensions.gen_random_uuid(),
    destination_id  uuid           not null references public.destinations (id) on delete cascade,
    field           text           not null check (
        field in (
            'culture_score',
            'nature_score',
            'adventure_score',
            'relaxation_score',
            'gastronomy_score',
            'nightlife_score',
            'beach_score',
            'winter_sports_score',
            'crowding_index',
            'accommodation_economy_eur',
            'accommodation_standard_eur',
            'accommodation_premium_eur',
            'daily_food_eur',
            'daily_local_transport_eur'
        )
    ),
    old_value       numeric(10, 4) not null,
    new_value       numeric(10, 4) not null,
    changed_by      uuid           references auth.users (id) on delete set null,
    changed_at      timestamptz    not null default timezone('utc', now())
);

comment on table public.destination_feature_changes is
    'Audit log of manual adjustments to destination scores, crowding, and EUR cost inputs.';

create index destination_feature_changes_changed_at_idx
    on public.destination_feature_changes (changed_at desc);

create index destination_feature_changes_destination_idx
    on public.destination_feature_changes (destination_id, changed_at desc);

alter table public.destination_feature_changes enable row level security;
