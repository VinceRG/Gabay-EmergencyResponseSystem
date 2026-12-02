import hmac
import logging
import os
import secrets
import time
from datetime import date
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for, flash
from flask_wtf.csrf import CSRFProtect
import psycopg2
import requests
from psycopg2.extras import RealDictCursor
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.local import LocalProxy
from flask_mail import Mail, Message
from chatbot import GabayDisasterChatbot

load_dotenv()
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

app.config["MAIL_SERVER"] = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.environ.get("MAIL_PORT", "587"))
app.config["MAIL_USE_TLS"] = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
app.config["MAIL_USERNAME"] = os.environ.get("MAIL_USERNAME", "")
app.config["MAIL_PASSWORD"] = os.environ.get("MAIL_PASSWORD", "")
app.config["MAIL_DEFAULT_SENDER"] = app.config["MAIL_USERNAME"] or None
mail = Mail(app)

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
            return redirect(url_for("frontpage"))
        return view(*args, **kwargs)

    return wrapped


def user_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_email") or session.get("is_admin"):
            return jsonify({"success": False, "message": "Sign-in required."}), 401
        return view(*args, **kwargs)

    return wrapped


# (Landing page)
@app.route("/", methods=["GET"])
def index():
    return render_template("landingpage.html")

@app.route('/landing')
def landing():
    return render_template('landingpage.html')

#(login/signup page)
@app.route("/frontpage", methods=["GET"])
def frontpage():
    return render_template("frontpage.html")

# Route to handle user sign-up
@app.route("/signup", methods=["POST"])
def signup():
    data = request.form
    first_name = (data.get("firstName") or "").strip()
    last_name = (data.get("lastName") or "").strip()
    email = (data.get("email") or "").strip().lower()
    address = (data.get("address") or "").strip()
    phone = (data.get("number") or "").strip()
    password = data.get("pw") or ""

    if not all((first_name, last_name, email, address, phone, password)):
        return jsonify({"success": False, "message": "All fields are required."}), 400
    if email == os.environ.get("ADMIN_EMAIL", "").strip().lower():
        return jsonify({"success": False, "message": "This email address is reserved."}), 409
    if password != (data.get("cpw") or ""):
        return jsonify({"success": False, "message": "Passwords do not match."}), 400
    if len(password) < 8:
        return jsonify({"success": False, "message": "Password must be at least 8 characters."}), 400

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO users (first_name, last_name, email, address, phone, password_hash)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            RETURNING id
            """,
            (
                first_name,
                last_name,
                email,
                address,
                phone,
                generate_password_hash(password),
            ),
        )
        if not cursor.fetchone():
            return jsonify({"success": False, "message": "User already exists."}), 409
        connection.commit()
        return jsonify({"success": True, "message": "Account created successfully!"}), 201
    except psycopg2.Error:
        connection.rollback()
        logger.exception("Unable to create user account")
        return jsonify({"success": False, "message": "Unable to create account right now."}), 500
    finally:
        cursor.close()

# Route to handle user sign-in
@app.route("/signin", methods=["POST"])
def signin():
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required."}), 400

    admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    admin_password_hash = os.environ.get("ADMIN_PASSWORD_HASH", "")
    if admin_email and email == admin_email:
        try:
            if admin_password_hash and check_password_hash(admin_password_hash, password):
                session.clear()
                session["is_admin"] = True
                session["user_email"] = email
                return jsonify({"success": True, "message": "Admin sign-in successful!", "is_admin": True})
        except (ValueError, TypeError):
            logger.error("ADMIN_PASSWORD_HASH is not a valid Werkzeug password hash")
        return jsonify({"success": False, "message": "Invalid email or password."}), 401

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT first_name, last_name, address, password_hash FROM users WHERE email = %s",
            (email,),
        )
        user = cursor.fetchone()
        try:
            valid_password = bool(user and check_password_hash(user["password_hash"], password))
        except (ValueError, TypeError):
            logger.error("Stored password hash for %s is invalid", email)
            valid_password = False
        if not valid_password:
            return jsonify({"success": False, "message": "Invalid email or password."}), 401

        session.clear()
        session["user_email"] = email
        session["user_name"] = f"{user['first_name']} {user['last_name']}"
        session["user_address"] = user["address"]
        return jsonify({"success": True, "message": "Sign-in successful!"})
    except psycopg2.Error:
        logger.exception("Unable to sign in")
        return jsonify({"success": False, "message": "Unable to sign in right now."}), 500
    finally:
        cursor.close()


@app.route("/logout", methods=["GET"])
def logout():
    session.clear()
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
    user_name = session.get("user_name", "Guest")
    user_address = session.get("user_address", "Not specified")
    return render_template("chatbot.html", user_name=user_name, user_address=user_address)

@app.route('/dashboard', methods=["GET"])
def dashboard():
    user_name = session.get('user_name', 'Guest')
    user_address = session.get('user_address', 'Not specified')
    return render_template('dashboard.html', user_name=user_name, user_address=user_address)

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

@app.route("/update_address", methods=["POST"])
@user_required
def update_address():
    data = request.get_json(silent=True) or {}
    new_address = (data.get("address") or "").strip()
    if not new_address:
        return jsonify({"success": False, "message": "Address is required."}), 400
    if "pasig" not in new_address.lower():
        return jsonify({"success": False, "message": "Address must be within Pasig City."}), 400

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "UPDATE users SET address = %s WHERE email = %s",
            (new_address, session["user_email"]),
        )
        connection.commit()
        if cursor.rowcount:
            session["user_address"] = new_address
            return jsonify({"success": True, "message": "Address updated successfully!"})
        return jsonify({"success": False, "message": "User not found."}), 404
    except psycopg2.Error:
        connection.rollback()
        logger.exception("Unable to update user address")
        return jsonify({"success": False, "message": "Unable to update address right now."}), 500
    finally:
        cursor.close()

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        if 'send_verification' in request.form:
            email = (request.form.get("email") or "").strip().lower()
            if not app.config["MAIL_USERNAME"] or not app.config["MAIL_PASSWORD"]:
                flash("Password reset email is not configured. Contact the administrator.", "danger")
                return render_template("forgot_password.html")

            connection = get_db_connection()
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
                user_exists = cursor.fetchone() is not None
            finally:
                cursor.close()

            if user_exists:
                code = f"{secrets.randbelow(900000) + 100000}"
                digest = hmac.new(
                    app.config["SECRET_KEY"].encode(),
                    f"{email}:{code}".encode(),
                    "sha256",
                ).hexdigest()
                session["password_reset"] = {
                    "email": email,
                    "digest": digest,
                    "expires_at": time.time() + 900,
                    "attempts": 0,
                    "verified": False,
                }
                try:
                    mail.send(
                        Message(
                            "Verification Code",
                            recipients=[email],
                            body=f"Your password reset code is {code}. It expires in 15 minutes.",
                        )
                    )
                except Exception:
                    logger.exception("Unable to send password reset email")
                    session.pop("password_reset", None)
                    flash("Unable to send a verification email right now.", "danger")
                    return render_template("forgot_password.html")

            flash("If that email is registered, a verification code has been sent.", "success")
            return render_template("forgot_password.html", stage="verify", email=email, code_status="pending")

        elif 'verify_code' in request.form:
            email = (request.form.get("email") or "").strip().lower()
            code = request.form.get("verification_code") or ""
            reset = session.get("password_reset")
            if (
                not reset
                or reset["email"] != email
                or reset["expires_at"] < time.time()
                or reset["attempts"] >= 5
            ):
                session.pop("password_reset", None)
                flash("The verification code expired or is invalid. Request a new one.", "danger")
                return render_template("forgot_password.html")

            digest = hmac.new(
                app.config["SECRET_KEY"].encode(),
                f"{email}:{code}".encode(),
                "sha256",
            ).hexdigest()
            if not hmac.compare_digest(digest, reset["digest"]):
                reset["attempts"] += 1
                session["password_reset"] = reset
                flash("Invalid verification code.", "danger")
                return render_template("forgot_password.html", stage="verify", email=email, code_status="invalid")

            reset["verified"] = True
            session["password_reset"] = reset
            flash("Verification successful!", "success")
            return render_template("forgot_password.html", stage="update_password", email=email, code_status="valid")

        elif 'update_password' in request.form:
            password = request.form.get("new_password") or ""
            email = (request.form.get("email") or "").strip().lower()
            reset = session.get("password_reset")
            if (
                not reset
                or not reset["verified"]
                or reset["email"] != email
                or reset["expires_at"] < time.time()
            ):
                session.pop("password_reset", None)
                flash("Please verify a current code before changing your password.", "danger")
                return render_template("forgot_password.html")
            if len(password) < 8:
                flash("Password must be at least 8 characters.", "danger")
                return render_template("forgot_password.html", stage="update_password", email=email, code_status="valid")

            connection = get_db_connection()
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "UPDATE users SET password_hash = %s WHERE email = %s",
                    (generate_password_hash(password), email),
                )
                connection.commit()
                session.pop("password_reset", None)
                flash("Password successfully updated!", "success")
            except psycopg2.Error:
                connection.rollback()
                logger.exception("Unable to update account password")
                flash("Unable to update password right now.", "danger")
            finally:
                cursor.close()
            return render_template("forgot_password.html")

    return render_template('forgot_password.html')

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
@admin_required
def emeloc():
    
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM police_stations")
    police_stations = cursor.fetchall()
    cursor.close()
    connection.close()
    return render_template('emeloc.html',police_stations=police_stations)

@app.route('/fire')
@admin_required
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
@admin_required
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