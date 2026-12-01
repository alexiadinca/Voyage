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

## Conventions
- Never edit an already-pushed migration file; create a new migration instead.
- Enable Row Level Security (`alter table ... enable row level security;`) on every table in `public` that stores user data.
- Reuse `public.set_updated_at()` in `BEFORE UPDATE` triggers for tables with an `updated_at` column.
