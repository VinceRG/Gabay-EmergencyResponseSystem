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

## Heroku setup

1. Create a Heroku app and provision Heroku Postgres. Heroku supplies the
   `DATABASE_URL` config var when the database is attached.
2. Set these Config Vars in **Settings → Config Vars**:
   - `SECRET_KEY`: the generated random value.
   - `ADMIN_EMAIL`: a dedicated administrator email.
   - `ADMIN_PASSWORD_HASH`: the generated Werkzeug hash.
   - `MAIL_USERNAME` and `MAIL_PASSWORD`: a new mail account/app password; needed
     for password-reset email.
   - `WEATHER_API_KEY`: a newly issued provider key; without it, weather is
     unavailable but the rest of the app can run.
3. Connect the GitHub repository in the Heroku **Deploy** tab and deploy the
   intended branch. The Procfile runs the idempotent schema migration as the
   release process and starts Gunicorn for web traffic.
4. Review the build and release logs. Test account creation, sign-in, password
   reset, admin-only pages and writes, maps, fire/typhoon data, and weather using
   synthetic data before sharing the URL.

`requirements.txt`, `.python-version`, and `Procfile` describe the runtime.
`.env.example` is for local development; never commit a populated `.env` file.
