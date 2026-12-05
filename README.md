# NewsLens BD — Cloudflare Backend

Cloudflare-native backend for the NewsLens BD Android news app.

## Architecture

```text
GitHub -> Cloudflare Workers Builds -> Python Worker + FastAPI
                                      |-> D1 (articles)
                                      |-> Cron Trigger (refresh every 15 min)
                                      |-> Workers AI (optional summaries)

Android APK -> https://newslens-bd-api.<subdomain>.workers.dev/api/events
```

## What changed from the laptop/FastAPI version

- No Uvicorn server is required in production.
- SQLite was replaced by Cloudflare D1.
- External page fetching uses the Cloudflare Workers runtime.
- A Cron Trigger refreshes news every 15 minutes, so Android users only read prepared results.
- Workers AI is optional. The default is a local extractive multi-source summary.
- The public API remains compatible with the Android client: `/api/events` and `/api/sources`.

## 1. Create the GitHub repository

Create a new repository, for example `newslens-bd-api`, and upload/push this folder as the repository root.

## 2. Create the D1 database

Install Node.js if needed, then from this repository run:

```bash
npm install
npx wrangler login
npx wrangler d1 create newslens-bd-db
```

Cloudflare prints a `database_id`. Open `wrangler.jsonc` and replace:

```text
REPLACE_WITH_YOUR_D1_DATABASE_ID
```

with that real ID.

Commit and push the change.

## 3. Apply the D1 migration

```bash
npx wrangler d1 migrations apply newslens-bd-db --remote
```

This creates the `articles` and `refresh_runs` tables.

## 4. Add a refresh secret

Generate a long random token and store it as a Worker secret:

```bash
npx wrangler secret put REFRESH_TOKEN
```

The Cron Trigger does not need this token. It only protects manual `POST /api/refresh` requests.

## 5. Connect GitHub to Cloudflare

Cloudflare Dashboard -> **Workers & Pages** -> **Create application** -> **GitHub** -> choose your repository.

Use these build settings:

```text
Production branch: main
Root directory: /
Build command: pip install uv
Deploy command: uv run pywrangler deploy
```

The Worker name in Cloudflare must match the Wrangler name:

```text
newslens-bd-api
```

After deployment Cloudflare gives you a URL similar to:

```text
https://newslens-bd-api.YOUR-SUBDOMAIN.workers.dev
```

## 6. Test the API

Open:

```text
https://YOUR-WORKER/api/health
https://YOUR-WORKER/api/sources
https://YOUR-WORKER/api/events
```

Initially `/api/events` may be empty. Either wait for the Cron Trigger or manually refresh:

```bash
curl -X POST "https://YOUR-WORKER/api/refresh" \
  -H "x-refresh-token: YOUR_REFRESH_TOKEN"
```

Then open `/api/events` again.

## 7. Point the Android app at Cloudflare

In the Android project's `app/build.gradle.kts`, change `API_BASE_URL` to your Worker URL:

```kotlin
buildConfigField(
    "String",
    "API_BASE_URL",
    "\"https://newslens-bd-api.YOUR-SUBDOMAIN.workers.dev\""
)
```

Because this is HTTPS, set this in `AndroidManifest.xml` for production:

```xml
android:usesCleartextTraffic="false"
```

Rebuild and reinstall the APK. Your laptop no longer needs to run FastAPI.

## Optional: enable Workers AI summaries

`wrangler.jsonc` already includes an AI binding. The default is:

```json
"USE_AI_SUMMARIES": "false"
```

After the core pipeline works, change it to:

```json
"USE_AI_SUMMARIES": "true"
```

The code will attempt a Workers AI summary and fall back to extractive summarization if inference fails.

## Source/crawling notes

This starter checks `robots.txt` before fetching article pages and does not contain paywall, login, CAPTCHA, or access-control bypass logic. Before production, review each publisher's terms and licensing conditions and add source-specific parsers where necessary.

The current title clustering is intentionally lightweight. Bengali-English reports about the same event may not cluster together reliably yet; production should add multilingual embeddings or entity/time/location-based event matching.

## Useful endpoints

- `GET /` — service information
- `GET /api/health` — D1 health, article count, published AI story count, and configured source count
- `GET /api/edition?limit=30` — curated **Bangla AI Newsroom** edition (National & Global stories synthesized by the AI Journalist and verified by the AI Editor; supports `scope=all|national|global`, `category=...`, `q=...`)
- `GET /api/edition/{story_id}` — full AI-published Bangla news story with key points, editor verification notes, and original source citations
- `POST /api/newsroom/run` — trigger a manual AI Newsroom curation cycle (Triage -> AI Journalist -> AI Editor; protected by `x-refresh-token` when `REFRESH_TOKEN` is set)
- `GET /api/newsroom/logs` — recent AI Editor publication/hold decisions and importance scores
- `GET /api/sources` — configured news publishers (60 verified defaults: 55 Bangladeshi + 5 Global feeds seeded into D1 `sources`)
- `POST /api/sources` — add a new newspaper dynamically (auto-discovers RSS/Atom feed if `feed_url` is omitted; protected by `x-refresh-token` when `REFRESH_TOKEN` is set)
- `PATCH /api/sources/{source_id}` — enable/disable or edit an existing source
- `DELETE /api/sources/{source_id}` — remove a source
- `GET /api/events?limit=30` — raw clustered multi-source feed
- `POST /api/refresh` — manual refresh (supports optional `?source_id=<id>` and `?run_newsroom=true`; rotates across `MAX_SOURCES_PER_RUN` sources to stay within Cloudflare Free-tier subrequest limits)

## Local development

Cloudflare's current Python Worker package workflow uses Pywrangler:

```bash
pip install uv
uv run pywrangler dev --test-scheduled
```

Apply migrations locally first if you want D1 data in local development:

```bash
npm install
npx wrangler d1 migrations apply newslens-bd-db --local
```

## Android client (`android/`)

This repository includes a Kotlin / Jetpack Compose Material 3 Android app in `android/` (`v0.4.0`) featuring a Bangla AI Newsroom front page (`সংবাদ`), raw multi-source feed (`সব সূত্র`), 60-publisher directory with dynamic Add Source (`পত্রিকা`), and AI Newsroom desk/logs (`নিউজরুম`).

### Download APK

- **Latest GitHub Release (direct `.apk` download):** [Download NewsLens BD APK](https://github.com/shmbd/newslens/releases)
- **GitHub Actions CI builds:** [Build Backend & Android APK workflow](https://github.com/shmbd/newslens/actions/workflows/build-apk.yml)

After installing the APK on Android:
- The APK is preconfigured to `https://newslens-bd-api.myworknib.workers.dev` (customizable in the **নিউজরুম** tab without rebuilding).
- Default `API_BASE_URL` is configured in `android/app/build.gradle.kts` (and `android:usesCleartextTraffic="false"` is set in `android/app/src/main/AndroidManifest.xml`).

### Build locally

```bash
cd android
./gradlew testDebugUnitTest assembleDebug assembleRelease
```

The debug APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`.


