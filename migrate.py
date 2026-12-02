import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv


def main():
    load_dotenv()
    load_dotenv(".env.local")
    database_url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL_UNPOOLED or DATABASE_URL must be configured before running migrations."
        )
    if database_url.startswith("postgres://"):
        database_url = "postgresql://" + database_url[len("postgres://"):]

    options = {"connect_timeout": 10}
    if os.environ.get("DYNO") and "sslmode=" not in database_url:
        options["sslmode"] = "require"

    schema = Path(__file__).parent / "migrations" / "001_initial_schema.sql"
    required_columns = {
        "users": {"id", "first_name", "last_name", "email", "address", "phone", "password_hash"},
        "barangays": {"barangay_id", "area"},
        "fire_incidents": {"id", "year", "month", "barangay_id", "incidents"},
        "fire_risk_assessment": {"barangay_id", "year", "total_incidents", "risk_score", "risk_level"},
        "typhoon_incidents": {"id", "year", "month", "cyclone_frequency"},
        "police_stations": {"id", "name", "address", "contact", "latitude", "longitude"},
        "fire_stations": {"id", "name", "address", "contact", "latitude", "longitude"},
        "evacuation_centers": {"id", "name", "address", "contact", "latitude", "longitude"},
        "hospitals": {"id", "name", "address", "contact", "latitude", "longitude"},
        "visitor_stats": {"id", "visitor_count"},
    }
    with psycopg2.connect(database_url, **options) as connection:
        with connection.cursor() as cursor:
            cursor.execute(schema.read_text(encoding="utf-8"))
            cursor.execute(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = current_schema()
                """
            )
            actual_columns = {}
            for table_name, column_name in cursor.fetchall():
                actual_columns.setdefault(table_name, set()).add(column_name)

            incompatible = {
                table: sorted(columns - actual_columns.get(table, set()))
                for table, columns in required_columns.items()
                if columns - actual_columns.get(table, set())
            }
            if incompatible:
                details = "; ".join(
                    f"{table}: {', '.join(columns)}"
                    for table, columns in incompatible.items()
                )
                raise RuntimeError(
                    f"Database schema is missing required columns ({details}). "
                    "Back up and migrate existing data before deploying."
                )


if __name__ == "__main__":
    main()
