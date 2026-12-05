# Voyage – Deployment

**Status:** Live since December 3, 2026 (VOY-43)
**Maintainer of the hosting accounts:** Adrian Chiriac

This page describes where Voyage runs, how each part is configured and how to release a change. It lists variable names only. Values live in the hosting dashboards and in each developer's local env files, never in this repository.

## What runs where

| Part | Host | Address | Updates |
|---|---|---|---|
| Frontend (Next.js) | Vercel, project `voyage` | https://voyage-three-roan.vercel.app | By command, see [Releasing a change](#releasing-a-change) |
| Backend (FastAPI) | Render, free web service in Frankfurt | https://voyage-mp1m.onrender.com | Set to deploy after CI passes on `main`, not yet confirmed |
| Database and auth | Supabase, the shared project in `eu-west-1` | Supabase dashboard | Migrations applied by hand |
| Keep-alive | cron-job.org | Calls the backend health check every 10 minutes | Runs on its own |

The live app and every developer's local backend use the same Supabase project. A seed script, an import or a migration run from a laptop changes what live users see.

## Backend on Render

### Service settings

| Setting | Value |
|---|---|
| Source | `alexiadinca/Voyage`, branch `main` |
| Language | Python 3 |
| Region | Frankfurt, the closest Render region to the database. It cannot be changed after the service is created. |
| Root directory | Empty. `requirements.txt` is at the repository root. |
| Build command | `pip install -r requirements.txt` |
| Start command | `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/v1/health` |
| Pre-deploy command | Empty. Migrations are not run by Render. |
| Auto-deploy | After CI checks pass |

### Environment variables

Required:

| Variable | What it holds |
|---|---|
| `PYTHON_VERSION` | `3.12.8`. Render needs a full version number. CI also runs on 3.12. |
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | The Supabase connection string for the session pooler: the host contains `pooler.supabase.com` and the port is 5432. Supabase's direct database host is IPv6-only and may not be reachable from Render. |
| `SUPABASE_URL` | The Supabase project address. Access tokens are verified against it. |
| `SUPABASE_JWT_SECRET` | The project's JWT secret, used for tokens signed with the shared secret. |
| `CORS_ORIGINS` | A JSON list with the frontend address, written exactly as `["https://voyage-three-roan.vercel.app"]`, with no slash at the end. |
| `APP_URL` | The frontend address, used for links in emails. |

Optional:

| Variable | Effect when missing |
|---|---|
| `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME` | The welcome email is not sent. Confirmation and password reset emails are sent by Supabase and are not affected. |
| `ADMIN_EMAILS` | Nobody is promoted to admin on sign-in. Existing admins keep their rights, because the admin flag is stored in the database. It is only needed to create the first admin in an empty database. |
| `TRIP_MAX_DURATION_DAYS` | The default of 7 is used. |

Not needed yet: `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_ANON_KEY`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPEN_METEO_BASE_URL`, `OVERPASS_API_URL`, `WEATHER_RAIN_THRESHOLD` and `MODEL_ARTIFACT_PATH`. No backend code reads them at the moment. Add each one when the feature that uses it is merged. The service-role key bypasses all database access rules, so it should stay out until something requires it.

## Frontend on Vercel

The Vercel project is not connected to GitHub, because the repository belongs to another account. It is deployed from a developer machine with the Vercel CLI.

### Environment variables

All five are set for the Production environment as plain config values. Everything prefixed `NEXT_PUBLIC_` is built into the site and sent to the browser, so none of them is a secret, and changing one requires a new deployment.

| Variable | What it holds |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `https://voyage-mp1m.onrender.com/api/v1` |
| `NEXT_PUBLIC_SUPABASE_URL` | The Supabase project address |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | The Supabase public key |
| `NEXT_PUBLIC_MAP_TILE_URL` | `https://tile.openstreetmap.org/{z}/{x}/{y}.png` |
| `NEXT_PUBLIC_MAP_ATTRIBUTION` | The OpenStreetMap credit shown on the map |

The two map variables can be left out. The code then uses the same tile address and a credit that links to OpenStreetMap's copyright page.

### First-time setup on a new machine

Run these in the `frontend` folder, signed in to the Vercel account that owns the project:

```bash
npx vercel login
npx vercel link --yes --project voyage
```

`link` adds a `VERCEL_OIDC_TOKEN` line to `frontend/.env.local` and may create `frontend/.gitignore`. Delete that new ignore file: the root `.gitignore` already covers `.env.local` and `.vercel`.

### Addresses

Share only `https://voyage-three-roan.vercel.app`. Each deployment also gets its own address, which Vercel keeps behind its own login.

## Supabase settings

Under Authentication, URL Configuration:

| Setting | Value |
|---|---|
| Site URL | `https://voyage-three-roan.vercel.app` |
| Redirect URLs | `https://voyage-three-roan.vercel.app/auth/callback`, plus a localhost entry such as `http://localhost:3000/**` |

The localhost entry must stay. Without it, confirmation emails sent during local development link to the live site.

Migrations are applied with the Supabase CLI as described in [supabase/README.md](../../supabase/README.md). Render does not run them.

## Keep-alive

Render's free plan puts the service to sleep after 15 minutes without a request, and the next visitor then waits up to a minute. A job on cron-job.org calls `https://voyage-mp1m.onrender.com/api/v1/health` every 10 minutes to prevent that. It uses `/health` and not `/health/db`, so the pings do not open database connections.

If users report a slow first load, check that job's history for failed runs.

## Releasing a change

After a pull request is merged into `main`:

1. If it contains a new migration, apply the migration first. Backend code that expects a missing table or column fails on every request that touches it.
2. Backend: check on Render that a deployment started. If it did not, open the service and choose Manual Deploy, Deploy latest commit.
3. Frontend: pull `main`, then run this in the `frontend` folder:

```bash
npx vercel --prod --yes
```

4. Check the result as described below.

When a merge changes both sides, release them together. Otherwise the site and the backend are out of step until the second one is deployed.

## Checking a deployment

| Check | Expected result |
|---|---|
| `https://voyage-mp1m.onrender.com/api/v1/health` | `{"status":"ok"}` |
| `https://voyage-mp1m.onrender.com/api/v1/health/db` | `"database":"connected"` |
| `https://voyage-mp1m.onrender.com/api/v1/destinations` | 35 destinations |
| `https://voyage-three-roan.vercel.app/destinations` | The map loads with 35 pins |
| Sign in on the live site and open the dashboard | No error message, and the profile loads |

## Automatic deploys: open question

Vercel and Render can only follow a GitHub repository when their GitHub app is installed on the account that owns it. This repository belongs to `alexiadinca`, and the hosting accounts belong to a collaborator.

- Vercel: connecting the project to the repository failed for that reason. Until it is connected, the frontend is released by command.
- Render: the service is set to deploy after CI passes, but this has not been observed yet. If a merge to `main` does not start a deployment within a few minutes, Render is reading the repository as a public one and has no way to be notified.

Either gap closes when the repository owner installs the app once and grants it access to this repository only: `github.com/apps/vercel` for Vercel, and the Render GitHub app for Render. Nothing in the repository changes. After the Vercel app is installed, the project also needs its Root Directory set to `frontend`, because a Git build starts from the repository root.

## If an address changes

A new frontend address has to be entered in three places:

1. Render: `CORS_ORIGINS` and `APP_URL`
2. Supabase: the Site URL and the redirect list
3. This page

A new backend address has to be entered in three places:

1. Vercel: `NEXT_PUBLIC_API_BASE_URL`, followed by a new deployment
2. cron-job.org: the keep-alive job
3. This page

## Troubleshooting

| Problem | Likely cause |
|---|---|
| Pages load, but sign-in and all data calls fail | `CORS_ORIGINS` on Render does not match the frontend address exactly. Check the brackets, the quotes and the missing trailing slash. |
| The email confirmation link opens `localhost` or the wrong site | The address is missing from the Supabase redirect list, or the Site URL is wrong. |
| The first request after a quiet period takes about a minute | The backend was asleep. Check the keep-alive job. |
| The Render build fails while installing packages | `PYTHON_VERSION` is missing or below 3.12. |
| A frontend change is merged but not visible | The frontend was not redeployed. Run the release command. |
| An endpoint returns a server error right after a merge | A migration in that merge was not applied to the database. |
