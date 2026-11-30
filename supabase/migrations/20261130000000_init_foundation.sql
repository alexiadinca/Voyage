-- Baseline foundation migration for Voyage (VOY-42).
-- Sets up extensions and shared trigger helpers reused by feature migrations.

create extension if not exists pgcrypto with schema extensions;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = timezone('utc', now());
    return new;
end;
$$;

comment on function public.set_updated_at() is
    'Shared BEFORE UPDATE trigger helper that maintains UTC updated_at timestamps.';
