-- Add one-time welcome email tracking column to public.user_profiles (FR-03).
-- Stores the UTC timestamp when the verification welcome email was dispatched so
-- repeated verification callbacks or retries do not send duplicate emails.

alter table public.user_profiles
    add column if not exists welcome_email_sent_at timestamptz;

comment on column public.user_profiles.welcome_email_sent_at is
    'UTC timestamp when the one-time welcome email was sent after email verification.';
