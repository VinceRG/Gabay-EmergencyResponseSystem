# Heroku deployment

The app is configured for Heroku's Python runtime and Heroku Postgres. Do not treat
this demo as an operational emergency-response service until availability, data
protection, and incident workflows have been independently reviewed.

## Before deploying

1. Revoke and replace the mail and WeatherAPI credentials that were previously
   committed in the source. Removing them from the current files does not remove
   copies from Git history.
2. The MySQL databases used by the old app are not included in this repository.
   Export and back up any data you need, map it to the PostgreSQL tables in
   `migrations/001_initial_schema.sql`, and verify the imported records before
   switching users over. `migrate.py` creates the schema; it does not transfer
   MySQL data.
   A new database is otherwise empty: load verified barangay, incident, and
   facility records before relying on the dashboards. Fire incident entry
   depends on rows in `barangays`; this repository does not include a verified
   barangay seed list.
3. Generate a strong Flask secret locally:

   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

4. Generate the administrator password hash without putting the password in shell
   history:

   ```powershell
   python -c "from getpass import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass()))"
   ```

Public visitors can browse without creating an account. Administrator access is
available only through `/admin-gateway`; configure a dedicated `ADMIN_EMAIL` and
`ADMIN_PASSWORD_HASH`. The visitor counter starts at 54 on a fresh database and
increments once per browser session after its first public page view.

## Neon Postgres

The Flask app runs on a Python host; Neon provides its PostgreSQL database.
`neon init` and `neon deploy` link the project and pull its variables into the
git-ignored `.env.local`. The app uses `DATABASE_URL` for pooled web requests;
`migrate.py` prefers `DATABASE_URL_UNPOOLED` for schema migrations and falls
back to `DATABASE_URL` when only one URL is configured.

Run `python migrate.py` after connecting the Neon project to create the schema.
The migration does not import the old MySQL data or seed verified incident,
barangay, or facility records.

## Render deployment

The root `render.yaml` configures a free Python web service in Singapore that
deploys from the `main` branch of this GitHub repository. Connect the repository
to Render as a Blueprint. Render generates `SECRET_KEY`; enter `DATABASE_URL`
(pooled), `DATABASE_URL_UNPOOLED` (direct), `ADMIN_EMAIL`, and
`ADMIN_PASSWORD_HASH` in the Render setup flow or service environment settings.
Do not commit these values. `WEATHER_API_KEY` is optional.

The start command runs the idempotent schema migration before starting Gunicorn.
Render's Free web service sleeps after inactivity and can take about a minute to
wake. The Neon database remains separate and can still be empty until verified
source records are imported.

## Heroku setup

1. Create a Heroku app and provision Heroku Postgres. Heroku supplies the
   `DATABASE_URL` config var when the database is attached.
2. Set these Config Vars in **Settings → Config Vars**:
   - `SECRET_KEY`: the generated random value.
   - `ADMIN_EMAIL`: a dedicated administrator email.
   - `ADMIN_PASSWORD_HASH`: the generated Werkzeug hash.
   - `WEATHER_API_KEY`: a newly issued provider key; without it, weather is
     unavailable but the rest of the app can run.
3. Connect the GitHub repository in the Heroku **Deploy** tab and deploy the
   intended branch. The Procfile runs the idempotent schema migration as the
   release process and starts Gunicorn for web traffic.
4. Review the build and release logs. Test public pages, the unlinked
   `/admin-gateway`, admin-only writes, maps, fire/typhoon data, and weather
   using synthetic data before sharing the URL.

`requirements.txt`, `.python-version`, and `Procfile` describe the runtime.
`.env.example` is for local development; never commit a populated `.env` file.
