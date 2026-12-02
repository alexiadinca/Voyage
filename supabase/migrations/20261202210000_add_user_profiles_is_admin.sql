-- Admin role flag on user profiles (VOY-133).
-- Clients already have no update policy on public.user_profiles (dropped in 20261201180000),
-- so only privileged server connections can set or clear is_admin.

alter table public.user_profiles
    add column if not exists is_admin boolean not null default false;

comment on column public.user_profiles.is_admin is
    'Whether this user has access to the Voyage admin panel. Managed server-side only.';
