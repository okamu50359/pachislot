# Free-First Deployment

This project can run without a daily PC by combining GitHub Actions and Supabase Storage.

## Recommended Shape

- Keep the repository public if you want the lowest-cost GitHub Actions path.
- Publish the Android payload JSON to a public Supabase Storage bucket.
- Persist runtime CSV history as a ZIP bundle in Supabase Storage because GitHub runners start empty on every run.
- Run the heavy evaluation jobs weekly instead of daily.

## Required Secrets

Add these repository secrets in GitHub:

- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_STORAGE_BUCKET`

Optional:

- `SUPABASE_STATE_BUCKET`

If `SUPABASE_STATE_BUCKET` is omitted, the workflows reuse `SUPABASE_STORAGE_BUCKET` for the runtime ZIP.

## Bucket Layout

The workflows expect these object paths:

- `payload/pachislot_payload.json`
- `state/runtime_state.zip`

Simple setup:

- Create one public bucket and use it for both paths.

Safer setup:

- Keep `payload/` in a public bucket.
- Put `state/runtime_state.zip` in a second private bucket and set `SUPABASE_STATE_BUCKET`.

## First-Time Bootstrap

GitHub Actions does not keep `data/runtime/batch_seats` and `data/runtime/batch_events` between runs, so the first deployment should upload your current local history once.

Create the ZIP locally:

```bash
python -m pachislot_predictor bundle-runtime-state --output output/runtime_state.zip
```

Upload it once:

```bash
python -m pachislot_predictor upload-supabase --file output/runtime_state.zip --object-path state/runtime_state.zip --content-type application/zip --cache-control no-store
```

If you skip this bootstrap, the first scheduled run will only know the last few synced days, so prediction quality will start low.

## Daily Workflow

Workflow file:

- `.github/workflows/free-daily-refresh.yml`

What it does:

1. Downloads `state/runtime_state.zip` from Supabase if it already exists.
2. Restores seat/event CSV history locally.
3. Syncs the latest trailing date window for every store.
4. Exports `output/pachislot_payload.json`.
5. Re-bundles runtime state and uploads it back to Supabase.
6. Uploads the fresh public payload JSON.

Default schedule:

- Every day at `08:35 JST`

Manual run:

- Use the workflow dispatch button in GitHub Actions.

## Weekly Evaluation Workflow

Workflow file:

- `.github/workflows/free-weekly-evaluation.yml`

What it does:

1. Restores the latest runtime CSV state.
2. Runs `compare-profiles-all` on the last 90 days.
3. Runs `walk-forward-all` on the last 90 days.
4. Uploads the JSON reports as GitHub Actions artifacts.

Default schedule:

- Every Sunday at `11:15 JST`

## App Refresh URL

After the daily workflow succeeds, the public payload URL is:

```text
https://<project-ref>.supabase.co/storage/v1/object/public/<public-bucket>/payload/pachislot_payload.json
```

Set that URL in the Android app's refresh-source dialog.

## Useful Commands

Refresh the payload locally:

```bash
python -m pachislot_predictor refresh-app-payload --as-of-date 2026-04-26 --output output/pachislot_payload.json --summary-json output/daily_refresh_summary.json
```

Download the current runtime ZIP from Supabase:

```bash
python -m pachislot_predictor download-supabase --file output/runtime_state.zip --object-path state/runtime_state.zip --if-missing skip
```

Restore it:

```bash
python -m pachislot_predictor restore-runtime-state --input output/runtime_state.zip
```
