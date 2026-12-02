import logging
import os
from datetime import date
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect
import psycopg2
import requests
from psycopg2.extras import RealDictCursor
from werkzeug.security import check_password_hash
from werkzeug.local import LocalProxy
from chatbot import GabayDisasterChatbot

load_dotenv()
load_dotenv(".env.local")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)
VALID_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY must be configured before starting the application.")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("DYNO"))
    or os.environ.get("APP_ENV") == "production",
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

csrf = CSRFProtect(app)

def get_db_connection():
    connection = g.get("database_connection")
    if connection is None or connection.closed:
        database_url = os.environ.get("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL must be configured before database access.")
        if database_url.startswith("postgres://"):
            database_url = "postgresql://" + database_url[len("postgres://"):]
        options = {"connect_timeout": 10, "cursor_factory": RealDictCursor}
        if os.environ.get("DYNO") and "sslmode=" not in database_url:
            options["sslmode"] = "require"
        connection = psycopg2.connect(database_url, **options)
        g.database_connection = connection
    return connection


@app.teardown_appcontext
def close_db_connection(error=None):
    connection = g.pop("database_connection", None)
    if connection is not None and not connection.closed:
        if error is not None:
            connection.rollback()
        connection.close()


db = LocalProxy(get_db_connection)


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Admin sign-in required."}), 401
            return redirect(url_for("admin_gateway"))
        return view(*args, **kwargs)

    return wrapped


def get_visitor_count():
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        if not session.get("visitor_counted"):
            cursor.execute(
                """
                UPDATE visitor_stats
                SET visitor_count = visitor_count + 1
                WHERE id = 1
                RETURNING visitor_count
                """
            )
            result = cursor.fetchone()
            if result is None:
                raise RuntimeError("Visitor counter has not been initialized by the database migration.")
            connection.commit()
            session["visitor_counted"] = True
        else:
            cursor.execute("SELECT visitor_count FROM visitor_stats WHERE id = 1")
            result = cursor.fetchone()
            if result is None:
                raise RuntimeError("Visitor counter has not been initialized by the database migration.")
        return result["visitor_count"]
    finally:
        cursor.close()


PUBLIC_PAGE_ENDPOINTS = {
    "index",
    "landing",
    "frontpage",
    "chatbot_ui",
    "dashboard",
    "fire_incidents",
    "typhoon_incidents",
    "emeloc",
}


@app.before_request
def track_public_visitor():
    if request.method == "GET" and request.endpoint in PUBLIC_PAGE_ENDPOINTS:
        g.visitor_count = get_visitor_count()


@app.context_processor
def inject_visitor_count():
    return {"visitor_count": g.get("visitor_count")}


@app.route("/", methods=["GET"])
def index():
    return render_template("landingpage.html")

@app.route('/landing')
def landing():
    return render_template("landingpage.html")

@app.route("/frontpage", methods=["GET"])
def frontpage():
    return redirect(url_for("dashboard"))

@app.route("/admin-gateway", methods=["GET", "POST"])
def admin_gateway():
    error = None
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        admin_password_hash = os.environ.get("ADMIN_PASSWORD_HASH", "")
        try:
            valid_password = bool(
                admin_email
                and email == admin_email
                and admin_password_hash
                and check_password_hash(admin_password_hash, password)
            )
        except (ValueError, TypeError):
            logger.error("ADMIN_PASSWORD_HASH is not a valid Werkzeug password hash")
            valid_password = False
        if valid_password:
            visitor_counted = session.get("visitor_counted")
            session.clear()
            if visitor_counted:
                session["visitor_counted"] = True
            session["is_admin"] = True
            return redirect(url_for("admin"))
        error = "Invalid email or password."
        return render_template("admin_gateway.html", error=error), 401
    return render_template("admin_gateway.html", error=error)


@app.route("/logout", methods=["GET"])
def logout():
    visitor_counted = session.get("visitor_counted")
    session.clear()
    if visitor_counted:
        session["visitor_counted"] = True
    return redirect(url_for("landing"))

# Add a new route for admin page
@app.route("/admin")
@admin_required
def admin():
    selected_year = request.args.get('year', '')
    selected_month = request.args.get('month', '')
    selected_barangay = request.args.get('barangay', '')
    
    # Connect to database
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if risk assessment data exists
    cursor.execute("SELECT COUNT(*) as count FROM fire_risk_assessment")
    risk_count = cursor.fetchone()['count']
    
    if risk_count == 0:
        # If no risk data, populate it
        cursor.close()
        conn.close()
        print("No risk data found - populating now")
        populate_all_barangays_risk()
        
        # Reconnect for the rest of the function
        conn = get_db_connection()
        cursor = conn.cursor()

    # Check if risk assessment data exists, populate if not
    cursor.execute("SELECT COUNT(*) as count FROM fire_risk_assessment")
    risk_count = cursor.fetchone()['count']  # Use dictionary key
    if risk_count == 0:
        # Close the current connection before populating
        cursor.close()
        conn.close()
        
        # No risk data found, populate it
        populate_all_barangays_risk()
        
        # Reconnect after population
        conn = get_db_connection()
        cursor = conn.cursor()
    
    # Build query with filters
    query = """
        SELECT f.id, f.year, f.month, f.barangay_id, f.incidents, b.area as barangay_name
        FROM fire_incidents f
        JOIN barangays b ON f.barangay_id = b.barangay_id
        WHERE 1=1
    """
    params = []
    
    if selected_year:
        query += " AND f.year = %s"
        params.append(selected_year)
    
    if selected_month:
        query += " AND f.month = %s"
        params.append(selected_month)
    
    if selected_barangay:
        query += " AND f.barangay_id = %s"
        params.append(selected_barangay)
    
    query += " ORDER BY f.year DESC, array_position(ARRAY['December', 'November', 'October', 'September', 'August', 'July', 'June', 'May', 'April', 'March', 'February', 'January']::text[], f.month)"
    
    # Execute query
    cursor.execute(query, params)
    fire_data = cursor.fetchall()
    
    # Get years for dropdown
    cursor.execute("SELECT DISTINCT year FROM fire_incidents ORDER BY year DESC")
    year_options = cursor.fetchall()
    
    # Get barangays for dropdown
    cursor.execute("SELECT barangay_id, area FROM barangays ORDER BY area")
    barangays = cursor.fetchall()
    
    # Get risk assessment data - MODIFIED QUERY
    cursor.execute("""
        SELECT r.barangay_id, b.area, r.total_incidents AS "totalIncidents",
               r.risk_score AS "avgScore", r.risk_level
        FROM fire_risk_assessment r
        JOIN barangays b ON r.barangay_id = b.barangay_id
        ORDER BY r.risk_score DESC
    """)
    risk_scores = cursor.fetchall()
    
    print(f"Found {len(risk_scores)} risk assessment records to display")
    
    # Close connection
    cursor.close()
    conn.close()
    
    return render_template('fire_incidents.html', 
                          fire_data=fire_data, 
                          year_options=year_options,
                          barangays=barangays,
                          risk_scores=risk_scores,
                          selected_year=selected_year,
                          selected_month=selected_month,
                          selected_barangay=selected_barangay,
                          active_module='fire')

@app.route("/chatbot", methods=["GET"])
def chatbot_ui():
    return render_template("chatbot.html")

@app.route('/dashboard', methods=["GET"])
def dashboard():
    return render_template('dashboard.html')

@app.route("/chat", methods=["POST"])   
def chat():
    data = request.get_json(silent=True) or {}
    user_message = (data.get("message") or "").strip()
    if not user_message:
        return jsonify({"response": "Please provide a message."}), 400
    if len(user_message) > 2000:
        return jsonify({"response": "Please keep messages under 2,000 characters."}), 413
    response = GabayDisasterChatbot().get_answer(user_message)
    if response == "exit":
        return jsonify({"response": "Goodbye!"})
    return jsonify({"response": response})

# Routes for different emergency location types
@app.route('/api/police_stations', methods=['GET'])
def get_police_stations():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM police_stations")
    stations = cursor.fetchall()
    cursor.close()
    connection.close()
    return jsonify(stations)

@app.route('/api/fire_stations', methods=['GET'])
def get_fire_stations():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM fire_stations")
    stations = cursor.fetchall()
    cursor.close()
    connection.close()
    return jsonify(stations)

@app.route('/api/evacuation_centers', methods=['GET'])
def get_evacuation_centers():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM evacuation_centers")
    centers = cursor.fetchall()
    cursor.close()
    connection.close()
    return jsonify(centers)

@app.route('/api/hospitals', methods=['GET'])
def get_hospitals():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM hospitals")
    hospitals = cursor.fetchall()
    cursor.close()
    connection.close()
    return jsonify(hospitals)

def validate_location_payload(data, require_all=False):
    if not isinstance(data, dict):
        return None

    allowed_fields = ("name", "address", "contact", "latitude", "longitude")
    if any(key not in allowed_fields and key != "id" for key in data):
        return None

    cleaned = {}
    for key in ("name", "address", "contact"):
        if key in data:
            value = data[key]
            if value is None and key == "contact":
                cleaned[key] = None
                continue
            if not isinstance(value, str):
                return None
            value = value.strip()
            if key != "contact" and not value:
                return None
            cleaned[key] = value

    for key, lower, upper in (
        ("latitude", 14.54, 14.62),
        ("longitude", 121.05, 121.11),
    ):
        if key in data:
            try:
                value = float(data[key])
            except (TypeError, ValueError):
                return None
            if not lower <= value <= upper:
                return None
            cleaned[key] = value

    if require_all and not {"name", "address", "latitude", "longitude"}.issubset(cleaned):
        return None
    if not cleaned:
        return None
    return cleaned


# Routes for updating records
@app.route('/api/<table>/<int:id>', methods=['PUT'])
@admin_required
def update_record(table, id):
    # Validate table name to prevent SQL injection
    valid_tables = ['police_stations', 'fire_stations', 'evacuation_centers', 'hospitals']
    if table not in valid_tables:
        return jsonify({"error": "Invalid table name"}), 400
    
    data = validate_location_payload(request.get_json(silent=True))
    if not data:
        return jsonify({"error": "Provide valid editable fields and Pasig coordinates."}), 400
    connection = get_db_connection()
    cursor = connection.cursor()
    
    # Build SET part of the query dynamically
    set_parts = []
    params = []
    for key, value in data.items():
        set_parts.append(f"{key} = %s")
        params.append(value)
    
    # Add id to params list
    params.append(id)
    
    # Create and execute the update query
    query = f"UPDATE {table} SET {', '.join(set_parts)} WHERE id = %s"
    cursor.execute(query, params)
    if cursor.rowcount == 0:
        cursor.close()
        return jsonify({"error": "Record not found."}), 404
    
    connection.commit()
    cursor.close()
    connection.close()
    
    return jsonify({"message": f"Record in {table} updated successfully"})

# Routes for deleting records
@app.route('/api/<table>/<int:id>', methods=['DELETE'])
@admin_required
def delete_record(table, id):
    # Validate table name to prevent SQL injection
    valid_tables = ['police_stations', 'fire_stations', 'evacuation_centers', 'hospitals']
    if table not in valid_tables:
        return jsonify({"error": "Invalid table name"}), 400
    
    connection = get_db_connection()
    cursor = connection.cursor()
    
    query = f"DELETE FROM {table} WHERE id = %s"
    cursor.execute(query, (id,))
    
    connection.commit()
    cursor.close()
    connection.close()
    
    return jsonify({"message": f"Record in {table} deleted successfully"})

# Route to add a new record
@app.route('/api/<table>', methods=['POST'])
@admin_required
def add_record(table):
    # Validate table name to prevent SQL injection
    valid_tables = ['police_stations', 'fire_stations', 'evacuation_centers', 'hospitals']
    if table not in valid_tables:
        return jsonify({"error": "Invalid table name"}), 400
    
    data = validate_location_payload(request.get_json(silent=True), require_all=True)
    if not data:
        return jsonify({"error": "Name, address, and Pasig coordinates are required."}), 400
    connection = get_db_connection()
    cursor = connection.cursor()
    
    # Create columns and placeholders for query
    columns = []
    placeholders = []
    values = []
    
    for key, value in data.items():
        columns.append(key)
        placeholders.append('%s')
        values.append(value)
    
    query = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(placeholders)})"
    query += " RETURNING id"
    cursor.execute(query, values)
    
    connection.commit()
    record_id = cursor.fetchone()["id"]
    cursor.close()
    connection.close()
    
    return jsonify({"message": f"Record added to {table} successfully", "id": record_id}), 201

def update_fire_risk_assessment():
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT COALESCE(MAX(year), EXTRACT(YEAR FROM CURRENT_DATE)::integer) AS current_year FROM fire_incidents")
        current_year = cursor.fetchone()["current_year"]
        cursor.execute(
            """
            WITH barangay_totals AS (
                SELECT b.barangay_id, COALESCE(SUM(f.incidents), 0)::integer AS total_incidents
                FROM barangays b
                LEFT JOIN fire_incidents f
                    ON f.barangay_id = b.barangay_id AND f.year = %s
                GROUP BY b.barangay_id
            ), maximum AS (
                SELECT COALESCE(MAX(total_incidents), 0) AS highest_incidents
                FROM barangay_totals
            ), scored AS (
                SELECT t.barangay_id, t.total_incidents,
                       CASE WHEN m.highest_incidents = 0 THEN 0
                            ELSE (t.total_incidents::numeric / m.highest_incidents) * 10
                       END AS risk_score
                FROM barangay_totals t CROSS JOIN maximum m
            )
            INSERT INTO fire_risk_assessment
                (barangay_id, year, total_incidents, risk_score, risk_level)
            SELECT barangay_id, %s, total_incidents, risk_score,
                   CASE WHEN risk_score >= 7.5 THEN 'high'
                        WHEN risk_score >= 4 THEN 'medium'
                        ELSE 'low'
                   END
            FROM scored
            ON CONFLICT (barangay_id, year) DO UPDATE SET
                total_incidents = EXCLUDED.total_incidents,
                risk_score = EXCLUDED.risk_score,
                risk_level = EXCLUDED.risk_level
            """,
            (current_year, current_year),
        )
        connection.commit()
        return True
    except psycopg2.Error:
        connection.rollback()
        logger.exception("Unable to update fire risk assessments")
        return False
    finally:
        cursor.close()


def populate_all_barangays_risk():
    return update_fire_risk_assessment()

# API endpoint to get fire incident data
@app.route('/api/fire_data')
def fire_data():
    # Use a fresh connection for better reliability
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get all years
    cursor.execute("SELECT DISTINCT year FROM fire_incidents ORDER BY year")
    years = [year['year'] for year in cursor.fetchall()]
    
    # Fire data per year and month
    fire_data = {}
    for year in years:
        # Get monthly data for this year
        cursor.execute("""
            SELECT month, SUM(incidents) as incidents
            FROM fire_incidents
            WHERE year = %s
            GROUP BY month
            ORDER BY array_position(ARRAY['January', 'February', 'March', 'April', 'May', 'June',
                                          'July', 'August', 'September', 'October', 'November', 'December']::text[], month)
        """, (year,))
        
        monthly_data = []
        for item in cursor.fetchall():
            monthly_data.append({
                'month': item['month'],
                'incidents': item['incidents']
            })
        
        fire_data[year] = monthly_data
    
    # IMPORTANT: Use the fire_risk_assessment table for risk data
    # This is the same approach used in the admin interface
    cursor.execute("""
        SELECT r.barangay_id, b.area, r.total_incidents AS "totalIncidents",
               r.risk_score AS "avgScore", r.risk_level AS "riskLevel"
        FROM fire_risk_assessment r
        JOIN barangays b ON r.barangay_id = b.barangay_id
        ORDER BY r.risk_score DESC
    """)
    
    fire_prone_areas = []
    for item in cursor.fetchall():
        fire_prone_areas.append({
            'area': item['area'],
            'totalIncidents': item['totalIncidents'],
            'avgScore': float(item['avgScore']),  # Convert Decimal to float
            'riskLevel': item['riskLevel']
        })
    
    # Close connection
    cursor.close()
    conn.close()
    
    return jsonify({
        'years': years,
        'fire_data': fire_data,
        'fire_prone_areas': fire_prone_areas
    })

# API endpoint to get typhoon data
@app.route('/api/typhoon_data')
def typhoon_data():
    cursor = db.cursor()
    
    # Get all years
    cursor.execute("SELECT DISTINCT year FROM typhoon_incidents ORDER BY year")
    years = [year['year'] for year in cursor.fetchall()]
    
    # Typhoon data per year
    typhoon_data = {}
    for year in years:
        cursor.execute("""
            SELECT month, cyclone_frequency
            FROM typhoon_incidents
            WHERE year = %s
            ORDER BY array_position(ARRAY['January', 'February', 'March', 'April', 'May', 'June',
                                          'July', 'August', 'September', 'October', 'November', 'December']::text[], month)
        """, (year,))
        
        monthly_data = []
        for item in cursor.fetchall():
            monthly_data.append({
                'month': item['month'],
                'cyclone_frequency': item['cyclone_frequency']
            })
        
        typhoon_data[year] = monthly_data
    
    cursor.close()
    
    return jsonify({
        'years': years,
        'typhoon_data': typhoon_data
    })


@app.route("/api/weather")
def weather():
    api_key = os.environ.get("WEATHER_API_KEY")
    if not api_key:
        return jsonify({"error": "Weather service is not configured."}), 503
    try:
        response = requests.get(
            "https://api.weatherapi.com/v1/forecast.json",
            params={
                "key": api_key,
                "q": "Pasig,Philippines",
                "days": 1,
                "aqi": "no",
                "alerts": "yes",
            },
            timeout=8,
        )
        response.raise_for_status()
        data = response.json()
        return jsonify({
            "location": data.get("location", {}),
            "current": data.get("current", {}),
            "forecast": data.get("forecast", {}),
            "alerts": data.get("alerts", {}),
        })
    except (requests.RequestException, ValueError):
        logger.exception("Weather provider request failed")
        return jsonify({"error": "Weather service is temporarily unavailable."}), 502
@app.route('/emeloc')
def emeloc():
    return render_template("emeloc.html")

@app.route('/fire')
def fire_incidents():
    # Get filter parameters
    selected_year = request.args.get('year', '')
    selected_month = request.args.get('month', '')
    selected_barangay = request.args.get('barangay', '')
    
    # Connect to database
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if risk assessment data exists
    cursor.execute("SELECT COUNT(*) as count FROM fire_risk_assessment")
    risk_count = cursor.fetchone()['count']
    
    if risk_count == 0 and session.get("is_admin"):
        # If no risk data, populate it
        cursor.close()
        conn.close()
        print("No risk data found - populating now")
        populate_all_barangays_risk()
        
        # Reconnect for the rest of the function
        conn = get_db_connection()
        cursor = conn.cursor()

    # Check if risk assessment data exists, populate if not
    cursor.execute("SELECT COUNT(*) as count FROM fire_risk_assessment")
    risk_count = cursor.fetchone()['count']  # Use dictionary key
    if risk_count == 0 and session.get("is_admin"):
        # Close the current connection before populating
        cursor.close()
        conn.close()
        
        # No risk data found, populate it
        populate_all_barangays_risk()
        
        # Reconnect after population
        conn = get_db_connection()
        cursor = conn.cursor()
    
    # Build query with filters
    query = """
        SELECT f.id, f.year, f.month, f.barangay_id, f.incidents, b.area as barangay_name
        FROM fire_incidents f
        JOIN barangays b ON f.barangay_id = b.barangay_id
        WHERE 1=1
    """
    params = []
    
    if selected_year:
        query += " AND f.year = %s"
        params.append(selected_year)
    
    if selected_month:
        query += " AND f.month = %s"
        params.append(selected_month)
    
    if selected_barangay:
        query += " AND f.barangay_id = %s"
        params.append(selected_barangay)
    
    query += " ORDER BY f.year DESC, array_position(ARRAY['December', 'November', 'October', 'September', 'August', 'July', 'June', 'May', 'April', 'March', 'February', 'January']::text[], f.month)"
    
    # Execute query
    cursor.execute(query, params)
    fire_data = cursor.fetchall()
    
    # Get years for dropdown
    cursor.execute("SELECT DISTINCT year FROM fire_incidents ORDER BY year DESC")
    year_options = cursor.fetchall()
    
    # Get barangays for dropdown
    cursor.execute("SELECT barangay_id, area FROM barangays ORDER BY area")
    barangays = cursor.fetchall()
    
    # Get risk assessment data - MODIFIED QUERY
    cursor.execute("""
        SELECT r.barangay_id, b.area, r.total_incidents AS "totalIncidents",
               r.risk_score AS "avgScore", r.risk_level
        FROM fire_risk_assessment r
        JOIN barangays b ON r.barangay_id = b.barangay_id
        ORDER BY r.risk_score DESC
    """)
    risk_scores = cursor.fetchall()
    
    print(f"Found {len(risk_scores)} risk assessment records to display")
    
    # Close connection
    cursor.close()
    conn.close()
    
    return render_template('fire_incidents.html', 
                          fire_data=fire_data, 
                          year_options=year_options,
                          barangays=barangays,
                          risk_scores=risk_scores,
                          selected_year=selected_year,
                          selected_month=selected_month,
                          selected_barangay=selected_barangay,
                          active_module='fire')

@app.route('/fire/add', methods=['POST'])
@admin_required
def add_fire_incident():
    try:
        year = int(request.form.get("year", ""))
        month = request.form.get("month", "")
        barangay_id = int(request.form.get("barangay_id", ""))
        incidents = int(request.form.get("incidents", ""))
    except ValueError:
        return "Invalid incident values.", 400
    if month not in VALID_MONTHS or not 1900 <= year <= 2200 or incidents < 0:
        return "Invalid incident values.", 400

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO fire_incidents (year, month, barangay_id, incidents)
            VALUES (%s, %s, %s, %s)
            """,
            (year, month, barangay_id, incidents),
        )
        connection.commit()
    except psycopg2.Error:
        connection.rollback()
        logger.exception("Unable to add fire incident")
        return "Unable to save the incident.", 500
    finally:
        cursor.close()
    if not update_fire_risk_assessment():
        return "Incident saved, but risk data could not be refreshed.", 500
    return redirect(url_for("fire_incidents"))

@app.route('/fire/update', methods=['POST'])
@admin_required
def fire_update():
    cursor = db.cursor()
    try:
        incident_id = int(request.form.get("id", ""))
        year = int(request.form.get("year", ""))
        month = request.form.get("month", "")
        barangay_id = int(request.form.get("barangay_id", ""))
        incidents = int(request.form.get("incidents", ""))
    except ValueError:
        cursor.close()
        return "Invalid incident values.", 400
    if month not in VALID_MONTHS or not 1900 <= year <= 2200 or incidents < 0:
        cursor.close()
        return "Invalid incident values.", 400
    try:
        cursor.execute(
            """
            UPDATE fire_incidents
            SET year = %s, month = %s, barangay_id = %s, incidents = %s
            WHERE id = %s
            """,
            (year, month, barangay_id, incidents, incident_id),
        )
        db.commit()
    except psycopg2.Error:
        db.rollback()
        logger.exception("Unable to update fire incident")
        return "Unable to update the incident.", 500
    finally:
        cursor.close()
    if not update_fire_risk_assessment():
        return "Incident updated, but risk data could not be refreshed.", 500
    return redirect(url_for("fire_incidents"))

@app.route('/fire/delete/<int:id>', methods=['POST'])
@admin_required
def fire_delete(id):
    cursor = db.cursor()
    
    cursor.execute("DELETE FROM fire_incidents WHERE id=%s", (id,))
    db.commit()
    
    cursor.close()
    
    # Update risk assessment after deleting data
    update_fire_risk_assessment()
    
    return redirect(url_for('fire_incidents'))

@app.route('/typhoon')
def typhoon_incidents():
    cursor = db.cursor()
    
    # Get filter parameters
    year_filter = request.args.get('year', '')
    month_filter = request.args.get('month', '')
    
    # Build the query with filters
    query = """
        SELECT id, year, month, cyclone_frequency
        FROM typhoon_incidents
        WHERE 1=1
    """
    params = []
    
    if year_filter:
        query += " AND year = %s"
        params.append(year_filter)
    
    if month_filter:
        query += " AND month = %s"
        params.append(month_filter)
    
    query += " ORDER BY year DESC, array_position(ARRAY['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']::text[], month)"
    
    cursor.execute(query, params)
    typhoon_data = cursor.fetchall()
    
    # Get years for filters
    cursor.execute("SELECT DISTINCT year FROM typhoon_incidents ORDER BY year DESC")
    year_options = cursor.fetchall()
    
    if not year_options:
        year_options = [{"year": date.today().year}]
    
    cursor.close()
    
    # Convert year_filter to string for template comparison
    selected_year = str(year_filter) if year_filter else ''
    selected_month = month_filter if month_filter else ''
    
    return render_template('typhoon_incidents.html', 
                          typhoon_data=typhoon_data, 
                          year_options=year_options,
                          selected_year=selected_year,
                          selected_month=selected_month,
                          active_module='typhoon' )

@app.route('/typhoon/add', methods=['POST'])
@admin_required
def typhoon_add():
    cursor = db.cursor()
    try:
        year = int(request.form.get("year", ""))
        month = request.form.get("month", "")
        cyclone_frequency = int(request.form.get("cyclone_frequency", ""))
    except ValueError:
        cursor.close()
        return "Invalid typhoon values.", 400
    if month not in VALID_MONTHS or not 1900 <= year <= 2200 or cyclone_frequency < 0:
        cursor.close()
        return "Invalid typhoon values.", 400
    try:
        cursor.execute(
            """
            INSERT INTO typhoon_incidents (year, month, cyclone_frequency)
            VALUES (%s, %s, %s)
            ON CONFLICT (year, month) DO UPDATE
            SET cyclone_frequency = EXCLUDED.cyclone_frequency
            """,
            (year, month, cyclone_frequency),
        )
        db.commit()
    except psycopg2.Error:
        db.rollback()
        logger.exception("Unable to save typhoon incident")
        return "Unable to save the incident.", 500
    finally:
        cursor.close()
    return redirect(url_for('typhoon_incidents'))

@app.route('/typhoon/update', methods=['POST'])
@admin_required
def typhoon_update():
    cursor = db.cursor()
    
    incident_id = request.form['id']
    year = request.form['year']
    month = request.form['month']
    cyclone_frequency = request.form['cyclone_frequency']
    
    query = """
        UPDATE typhoon_incidents 
        SET year=%s, month=%s, cyclone_frequency=%s 
        WHERE id=%s
    """
    cursor.execute(query, (year, month, cyclone_frequency, incident_id))
    db.commit()
    
    cursor.close()
    return redirect(url_for('typhoon_incidents'))

@app.route('/typhoon/delete/<int:id>', methods=['POST'])
@admin_required
def typhoon_delete(id):
    cursor = db.cursor()
    
    cursor.execute("DELETE FROM typhoon_incidents WHERE id=%s", (id,))
    db.commit()
    
    cursor.close()
    return redirect(url_for('typhoon_incidents'))


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )