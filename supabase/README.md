# Supabase Database Migrations

Versioned SQL migrations for Voyage live in `supabase/migrations/` and follow the Supabase CLI timestamp naming convention (`YYYYMMDDHHMMSS_<description>.sql`).

## Common Commands (from project root)

```bash
# Link your local workspace to the shared Supabase project (once per machine)
npx supabase link --project-ref <project-ref>

# Create a new empty versioned migration
npx supabase migration new <short_description>

# Preview pending migrations against the linked remote database
npx supabase db push --remote --dry-run

# Apply pending migrations to the linked remote database
npx supabase db push --remote

# List local vs. remote migration history
npx supabase migration list
```

## Auth emails (Brevo SMTP)

Supabase Auth sends the confirmation and password reset emails through Brevo's SMTP relay. No application code is involved.

| Environment | Where the SMTP settings and templates live |
|---|---|
| Hosted project | Supabase dashboard, under Authentication |
| Local stack | `config.toml`, with credentials from `backend/.env` |

For the local stack, set `BREVO_SMTP_USER`, `BREVO_SMTP_KEY` and `BREVO_SENDER_EMAIL` in `backend/.env` (see `backend/.env.example`). With `.venv` activated, start the stack from the project root so the CLI receives them:

```bash
dotenv -f backend/.env run -- npx supabase start
```

If a local email arrives with Supabase's default wording, Auth started before it could load the templates. Restart it with `docker restart supabase_auth_voyage`.

The stack also starts without these variables, but sign-up then fails with "Error sending confirmation email". To work without a Brevo account, set `enabled = false` under `[auth.email.smtp]` without committing the change. Emails are then caught by the local mail viewer at http://127.0.0.1:54324.

The templates are in `templates/`. After editing one, restart the local stack and paste the new HTML into the dashboard, which does not read these files. Do not run `npx supabase config push`: `config.toml` holds localhost settings.

The reset password link is built as `<redirectTo>?token_hash=...&type=recovery`, so the app must pass `<origin>/auth/callback`, without a query string, as `redirectTo`.

## Welcome email

Supabase has no welcome email, so the backend sends it through the Brevo API. After sign-in the frontend calls `POST /api/v1/auth/welcome`. The backend sends the email only if the address is verified and `user_profiles.welcome_sent_at` is empty.

It needs, in `backend/.env`: `DATABASE_URL`, `SUPABASE_URL`, `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` and `APP_URL`. Apply the migrations before using it.

If Brevo rejects the email or cannot be reached, `welcome_sent_at` is cleared and a later visit tries again. If Brevo's answer is unknown (timeout or server error), it stays set, so that nobody receives the email twice.

## Conventions
- Never edit an already-pushed migration file; create a new migration instead.
- Enable Row Level Security (`alter table ... enable row level security;`) on every table in `public` that stores user data.
- Reuse `public.set_updated_at()` in `BEFORE UPDATE` triggers for tables with an `updated_at` column.
