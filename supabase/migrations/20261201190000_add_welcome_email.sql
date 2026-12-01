-- Welcome email (VOY-32): the backend sends it once, after the traveler verifies their email.
-- welcome_sent_at is set when the backend reserves the send, so repeated requests send nothing.

alter table public.user_profiles
    add column welcome_sent_at timestamptz;

comment on column public.user_profiles.welcome_sent_at is
    'When the welcome email was sent. Null until then. Only the server may change it.';

-- Travelers who verified their email before this feature existed are not emailed.
update public.user_profiles as profile
set welcome_sent_at = now()
from auth.users as account
where account.id = profile.user_id
  and account.email_confirmed_at is not null;

-- Row Level Security limits which rows a traveler can update, not which columns.
-- Without this, a traveler could clear welcome_sent_at and trigger the email again.
create function public.protect_welcome_sent_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if current_user in ('anon', 'authenticated')
        and new.welcome_sent_at is distinct from old.welcome_sent_at then
        raise exception 'welcome_sent_at can only be changed by the server'
            using errcode = 'insufficient_privilege';
    end if;
    return new;
end;
$$;

create trigger user_profiles_protect_welcome_sent_at
    before update on public.user_profiles
    for each row execute function public.protect_welcome_sent_at();
