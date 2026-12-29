from decimal import Decimal, InvalidOperation
from flask import Flask, render_template, request, redirect, url_for, session, flash

from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, timedelta
from uuid import uuid4

from config import Config
from database.db import get_db_connection, initialize_database

app = Flask(__name__)
app.config.from_object(Config)


# =====================================================
# CHECK REGISTERED USERS
# =====================================================

def get_total_users():
    connection = get_db_connection()

    if not connection:
        return None

    cursor = connection.cursor()

    try:
        cursor.execute("SELECT COUNT(*) FROM users")
        return cursor.fetchone()[0]

    finally:
        cursor.close()
        connection.close()


# =====================================================
# AUTHENTICATION PROTECTION
# =====================================================

def login_required():
    if not session.get("user_id"):
        flash("Please sign in to access the system.", "warning")
        return redirect(url_for("index"))

    return None


# =====================================================
# MAIN SYSTEM ENTRY AND AUTHENTICATION
# =====================================================

@app.route("/", methods=["GET", "POST"])
def index():

    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    total_users = get_total_users()

    if total_users is None:
        return "Unable to connect to the database.", 500

    if total_users == 0:

        if request.method == "POST":

            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if not full_name or not email:
                flash("Please complete all required fields.", "danger")

            elif len(password) < 10:
                flash("Password must contain at least 10 characters.", "danger")

            elif password != confirm_password:
                flash("Passwords do not match.", "danger")

            else:
                connection = get_db_connection()

                if not connection:
                    flash("Database connection unavailable.", "danger")
                    return render_template("setup_admin.html")

                cursor = connection.cursor()

                try:
                    cursor.execute("""
                        SELECT id FROM roles
                        WHERE role_name = 'System Administrator'
                    """)

                    role = cursor.fetchone()

                    if not role:
                        flash("Administrator role was not found.", "danger")

                    else:
                        password_hash = generate_password_hash(password)

                        cursor.execute("""
                            INSERT INTO users
                            (full_name, email, password_hash, role_id)
                            VALUES (%s, %s, %s, %s)
                        """, (
                            full_name,
                            email,
                            password_hash,
                            role[0]
                        ))

                        connection.commit()

                        flash(
                            "Administrator account created successfully. Please sign in.",
                            "success"
                        )

                        return redirect(url_for("index"))

                except Exception as e:
                    connection.rollback()
                    print("Administrator registration error:", e)
                    flash("Unable to create administrator account.", "danger")

                finally:
                    cursor.close()
                    connection.close()

        return render_template("setup_admin.html")

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db_connection()

        if not connection:
            flash("Database connection unavailable.", "danger")
            return render_template("login.html")

        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT users.*, roles.role_name
                FROM users
                LEFT JOIN roles ON users.role_id = roles.id
                WHERE users.email = %s
            """, (email,))

            user = cursor.fetchone()

            if user and user["is_active"] and check_password_hash(
                user["password_hash"], password
            ):

                session.clear()
                session.permanent = True

                session["user_id"] = user["id"]
                session["user_name"] = user["full_name"]
                session["user_role"] = user["role_id"]
                session["user_role_name"] = user["role_name"] or "System User"

                cursor.execute("""
                    UPDATE users
                    SET last_login = NOW()
                    WHERE id = %s
                """, (user["id"],))

                connection.commit()

                return redirect(url_for("dashboard"))

            flash("Invalid email or password.", "danger")

        finally:
            cursor.close()
            connection.close()

    return render_template("login.html")


# =====================================================
# MAIN LOGISTICS DASHBOARD
# =====================================================

@app.route("/dashboard")
def dashboard():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        flash("Unable to connect to the database.", "danger")

        return render_template(
            "dashboard.html",
            total_vehicles=0,
            active_trips=0,
            total_shipments=0,
            total_drivers=0
        )

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM vehicles
        """)

        total_vehicles = cursor.fetchone()["total"]

        # Trips module has not yet been developed.
        active_trips = 0

        # Shipments module has not yet been developed.
        total_shipments = 0

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM drivers
        """)

        total_drivers = cursor.fetchone()["total"]

        return render_template(
            "dashboard.html",
            total_vehicles=total_vehicles,
            active_trips=active_trips,
            total_shipments=total_shipments,
            total_drivers=total_drivers
        )

    except Exception as e:

        print("Dashboard statistics error:", e)

        flash("Unable to retrieve dashboard statistics.", "danger")

        return render_template(
            "dashboard.html",
            total_vehicles=0,
            active_trips=0,
            total_shipments=0,
            total_drivers=0
        )

    finally:
        cursor.close()
        connection.close()


# =====================================================
# FLEET & VEHICLES - VEHICLE REGISTER
# =====================================================

@app.route("/vehicles")
def vehicles():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM vehicles
            ORDER BY created_at DESC
        """)

        vehicle_records = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_vehicles,

                COALESCE(SUM(
                    CASE WHEN operational_status = 'Available'
                    THEN 1 ELSE 0 END
                ), 0) AS available_vehicles,

                COALESCE(SUM(
                    CASE WHEN operational_status = 'On Trip'
                    THEN 1 ELSE 0 END
                ), 0) AS on_trip_vehicles,

                COALESCE(SUM(
                    CASE WHEN operational_status = 'Under Maintenance'
                    THEN 1 ELSE 0 END
                ), 0) AS maintenance_vehicles

            FROM vehicles
        """)

        statistics = cursor.fetchone()

        return render_template(
            "vehicles.html",
            vehicles=vehicle_records,
            total_vehicles=statistics["total_vehicles"],
            available_vehicles=statistics["available_vehicles"],
            on_trip_vehicles=statistics["on_trip_vehicles"],
            maintenance_vehicles=statistics["maintenance_vehicles"]
        )

    except Exception as e:
        print("Fleet retrieval error:", e)
        return "Unable to load fleet information.", 500

    finally:
        cursor.close()
        connection.close()


# =====================================================
# FLEET & VEHICLES - FORM DATA VALIDATION
# =====================================================

def get_vehicle_form_data():

    registration_number = request.form.get(
        "registration_number", ""
    ).strip().upper()

    make = request.form.get("make", "").strip()
    model = request.form.get("model", "").strip()
    vehicle_type = request.form.get("vehicle_type", "").strip()

    manufacturing_year = request.form.get(
        "manufacturing_year", ""
    ).strip() or None

    capacity_kg = request.form.get(
        "capacity_kg", "0"
    ).strip() or "0"

    fuel_type = request.form.get("fuel_type", "").strip()

    current_mileage = request.form.get(
        "current_mileage", "0"
    ).strip() or "0"

    operational_status = request.form.get(
        "operational_status", "Available"
    ).strip()

    insurance_expiry = request.form.get(
        "insurance_expiry", ""
    ).strip() or None

    inspection_expiry = request.form.get(
        "inspection_expiry", ""
    ).strip() or None

    notes = request.form.get("notes", "").strip() or None

    if not all([
        registration_number,
        make,
        model,
        vehicle_type,
        fuel_type
    ]):
        return None, "Please complete all required vehicle fields."

    if len(registration_number) > 30:
        return None, "Registration number must not exceed 30 characters."

    if len(make) > 100 or len(model) > 100 or len(vehicle_type) > 100:
        return None, "Make, model and vehicle type must not exceed 100 characters."

    if len(fuel_type) > 50:
        return None, "Fuel type must not exceed 50 characters."

    allowed_types = [
        "Truck", "Lorry", "Pickup", "Van",
        "Trailer", "Bus", "Motorcycle", "Other"
    ]

    allowed_fuel_types = [
        "Diesel", "Petrol", "Electric", "Hybrid", "Other"
    ]

    allowed_statuses = [
        "Available", "On Trip", "Under Maintenance", "Inactive"
    ]

    if vehicle_type not in allowed_types:
        return None, "Please select a valid vehicle type."

    if fuel_type not in allowed_fuel_types:
        return None, "Please select a valid fuel type."

    if operational_status not in allowed_statuses:
        return None, "Please select a valid operational status."

    try:

        manufacturing_year = (
            int(manufacturing_year)
            if manufacturing_year else None
        )

        if manufacturing_year is not None:
            if not 1901 <= manufacturing_year <= 2100:
                return None, "Please enter a valid manufacturing year."

        capacity_kg = float(capacity_kg)
        current_mileage = float(current_mileage)

        if capacity_kg < 0 or current_mileage < 0:
            return None, "Capacity and mileage cannot be negative."

        if insurance_expiry:
            insurance_expiry = date.fromisoformat(insurance_expiry)

        if inspection_expiry:
            inspection_expiry = date.fromisoformat(inspection_expiry)

    except (ValueError, TypeError):
        return None, "Please enter valid year, capacity, mileage and expiry dates."

    return (
        registration_number,
        make,
        model,
        vehicle_type,
        manufacturing_year,
        capacity_kg,
        fuel_type,
        current_mileage,
        operational_status,
        insurance_expiry,
        inspection_expiry,
        notes
    ), None


# =====================================================
# FLEET & VEHICLES - REGISTER NEW VEHICLE
# =====================================================

@app.route("/vehicles/new", methods=["GET", "POST"])
def add_vehicle():

    protection = login_required()

    if protection:
        return protection

    if request.method == "POST":

        vehicle_data, error = get_vehicle_form_data()

        if error:
            flash(error, "danger")

            return render_template(
                "vehicle_form.html",
                vehicle=None,
                form_title="Register New Vehicle"
            )

        connection = get_db_connection()

        if not connection:
            flash("Database connection unavailable.", "danger")
            return redirect(url_for("add_vehicle"))

        cursor = connection.cursor()

        try:

            cursor.execute("""
                SELECT id
                FROM vehicles
                WHERE UPPER(registration_number) = UPPER(%s)
            """, (vehicle_data[0],))

            if cursor.fetchone():

                flash(
                    "A vehicle with this registration number is already registered.",
                    "danger"
                )

                return render_template(
                    "vehicle_form.html",
                    vehicle=None,
                    form_title="Register New Vehicle"
                )

            cursor.execute("""
                INSERT INTO vehicles (
                    registration_number,
                    make,
                    model,
                    vehicle_type,
                    manufacturing_year,
                    capacity_kg,
                    fuel_type,
                    current_mileage,
                    operational_status,
                    insurance_expiry,
                    inspection_expiry,
                    notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, vehicle_data)

            connection.commit()

            flash(
                f"Vehicle {vehicle_data[0]} registered successfully.",
                "success"
            )

            return redirect(url_for("vehicles"))

        except Exception as e:

            connection.rollback()
            print("Vehicle registration error:", e)

            flash(
                "Unable to register vehicle. Please check the details and try again.",
                "danger"
            )

        finally:
            cursor.close()
            connection.close()

    return render_template(
        "vehicle_form.html",
        vehicle=None,
        form_title="Register New Vehicle"
    )

# =====================================================
# FLEET & VEHICLES - VIEW VEHICLE PROFILE
# =====================================================

@app.route("/vehicles/<int:vehicle_id>")
def vehicle_profile(vehicle_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM vehicles
            WHERE id = %s
        """, (vehicle_id,))

        vehicle = cursor.fetchone()

        if not vehicle:
            flash("Vehicle record was not found.", "warning")
            return redirect(url_for("vehicles"))

        from datetime import date

        return render_template(
            "vehicle_profile.html",
            vehicle=vehicle,
            today=date.today()
        )

    except Exception as e:

        print("Vehicle profile retrieval error:", e)
        return "Unable to load vehicle profile.", 500

    finally:
        cursor.close()
        connection.close()

# =====================================================
# FLEET & VEHICLES - EDIT VEHICLE
# =====================================================

@app.route("/vehicles/<int:vehicle_id>/edit", methods=["GET", "POST"])
def vehicle_edit(vehicle_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM vehicles
            WHERE id = %s
        """, (vehicle_id,))

        vehicle = cursor.fetchone()

        if not vehicle:
            flash("Vehicle record was not found.", "warning")
            return redirect(url_for("vehicles"))

        if request.method == "POST":

            vehicle_data, error = get_vehicle_form_data()

            if error:

                flash(error, "danger")

                return render_template(
                    "vehicle_form.html",
                    vehicle=vehicle,
                    form_title="Edit Vehicle"
                )

            update_cursor = connection.cursor()

            try:

                # Prevent duplicate registration numbers.
                update_cursor.execute("""
                    SELECT id
                    FROM vehicles
                    WHERE UPPER(registration_number) = UPPER(%s)
                    AND id != %s
                """, (vehicle_data[0], vehicle_id))

                if update_cursor.fetchone():

                    flash(
                        "Another vehicle already uses this registration number.",
                        "danger"
                    )

                    return render_template(
                        "vehicle_form.html",
                        vehicle=vehicle,
                        form_title="Edit Vehicle"
                    )

                update_cursor.execute("""
                    UPDATE vehicles
                    SET
                        registration_number = %s,
                        make = %s,
                        model = %s,
                        vehicle_type = %s,
                        manufacturing_year = %s,
                        capacity_kg = %s,
                        fuel_type = %s,
                        current_mileage = %s,
                        operational_status = %s,
                        insurance_expiry = %s,
                        inspection_expiry = %s,
                        notes = %s
                    WHERE id = %s
                """, vehicle_data + (vehicle_id,))

                connection.commit()

                flash(
                    "Vehicle information updated successfully.",
                    "success"
                )

                return redirect(
                    url_for("vehicle_profile", vehicle_id=vehicle_id)
                )

            except Exception as e:

                connection.rollback()
                print("Vehicle update error:", e)

                flash(
                    "Unable to update vehicle information.",
                    "danger"
                )

                return redirect(
                    url_for("vehicle_edit", vehicle_id=vehicle_id)
                )

            finally:
                update_cursor.close()

        return render_template(
            "vehicle_form.html",
            vehicle=vehicle,
            form_title="Edit Vehicle"
        )

    except Exception as e:

        print("Vehicle editing error:", e)
        return "Unable to load vehicle information.", 500

    finally:
        cursor.close()
        connection.close()


# =====================================================
# FLEET & VEHICLES - DELETE VEHICLE
# =====================================================

@app.route("/vehicles/<int:vehicle_id>/delete", methods=["POST"])
def vehicle_delete(vehicle_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        flash("Database connection unavailable.", "danger")
        return redirect(url_for("vehicles"))

    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT registration_number
            FROM vehicles
            WHERE id = %s
        """, (vehicle_id,))

        vehicle = cursor.fetchone()

        if not vehicle:

            flash("Vehicle record was not found.", "warning")

        else:

            cursor.execute("""
                DELETE FROM vehicles
                WHERE id = %s
            """, (vehicle_id,))

            connection.commit()

            flash(
                f"Vehicle {vehicle[0]} deleted successfully.",
                "success"
            )

    except Exception as e:

        connection.rollback()
        print("Vehicle deletion error:", e)

        flash(
            "Unable to delete this vehicle. It may be linked to other records.",
            "danger"
        )

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("vehicles"))


# =====================================================
# DRIVERS - FORM DATA VALIDATION
# =====================================================

def get_driver_form_data():

    full_name = request.form.get("full_name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip().lower() or None
    national_id = request.form.get("national_id", "").strip() or None
    address = request.form.get("address", "").strip() or None

    license_number = request.form.get("license_number", "").strip()
    license_class = request.form.get("license_class", "").strip()
    license_expiry = request.form.get("license_expiry", "").strip()

    hire_date = request.form.get("hire_date", "").strip() or None

    employment_status = request.form.get(
        "employment_status", "Active"
    ).strip()

    availability_status = request.form.get(
        "availability_status", "Available"
    ).strip()

    emergency_contact_name = request.form.get(
        "emergency_contact_name", ""
    ).strip() or None

    emergency_contact_phone = request.form.get(
        "emergency_contact_phone", ""
    ).strip() or None

    notes = request.form.get("notes", "").strip() or None

    required_fields = [
        full_name,
        phone,
        license_number,
        license_class,
        license_expiry
    ]

    if not all(required_fields):
        return None, "Please complete all required driver and licence fields."

    if len(full_name) > 150:
        return None, "Driver name is too long."

    if len(phone) > 30:
        return None, "Phone number is too long."

    if email and ("@" not in email or len(email) > 150):
        return None, "Please provide a valid email address."

    if employment_status not in ["Active", "Inactive", "Suspended"]:
        return None, "Invalid employment status."

    if availability_status not in [
        "Available", "Assigned", "On Leave", "Unavailable"
    ]:
        return None, "Invalid availability status."

    try:

        license_expiry = date.fromisoformat(license_expiry)

        if hire_date:
            hire_date = date.fromisoformat(hire_date)

    except ValueError:
        return None, "Please provide valid dates."

    driver_data = (
        full_name,
        phone,
        email,
        national_id,
        address,
        license_number,
        license_class,
        license_expiry,
        hire_date,
        employment_status,
        availability_status,
        emergency_contact_name,
        emergency_contact_phone,
        notes
    )

    return driver_data, None


# =====================================================
# DRIVERS - DRIVER CODE GENERATION
# =====================================================

def generate_driver_code():
    return f"DRV-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"


# =====================================================
# DRIVERS - DRIVER REGISTER
# =====================================================

@app.route("/drivers")
def drivers():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status", "").strip()

    try:

        query = """
            SELECT *
            FROM drivers
            WHERE 1=1
        """

        parameters = []

        if search:

            query += """
                AND (
                    full_name LIKE %s
                    OR driver_code LIKE %s
                    OR phone LIKE %s
                    OR license_number LIKE %s
                )
            """

            search_value = f"%{search}%"

            parameters.extend([
                search_value,
                search_value,
                search_value,
                search_value
            ])

        if status_filter in ["Active", "Inactive", "Suspended"]:
            query += " AND employment_status = %s"
            parameters.append(status_filter)

        query += " ORDER BY created_at DESC"

        cursor.execute(query, tuple(parameters))
        driver_records = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_drivers,

                COALESCE(SUM(
                    CASE WHEN employment_status = 'Active'
                    THEN 1 ELSE 0 END
                ), 0) AS active_drivers,

                COALESCE(SUM(
                    CASE WHEN availability_status = 'Available'
                    AND employment_status = 'Active'
                    THEN 1 ELSE 0 END
                ), 0) AS available_drivers,

                COALESCE(SUM(
                    CASE WHEN license_expiry < CURDATE()
                    AND employment_status = 'Active'
                    THEN 1 ELSE 0 END
                ), 0) AS expired_licenses,

                COALESCE(SUM(
                    CASE WHEN license_expiry BETWEEN CURDATE()
                    AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)
                    AND employment_status = 'Active'
                    THEN 1 ELSE 0 END
                ), 0) AS expiring_licenses

            FROM drivers
        """)

        statistics = cursor.fetchone()

        today = date.today()
        warning_date = today + timedelta(days=30)

        return render_template(
            "drivers.html",
            drivers=driver_records,
            statistics=statistics,
            search=search,
            status_filter=status_filter,
            today=today,
            warning_date=warning_date
        )

    except Exception as e:

        print("Drivers retrieval error:", e)
        return "Unable to load driver information.", 500

    finally:
        cursor.close()
        connection.close()


# =====================================================
# DRIVERS - REGISTER NEW DRIVER
# =====================================================

@app.route("/drivers/new", methods=["GET", "POST"])
def driver_new():

    protection = login_required()

    if protection:
        return protection

    if request.method == "POST":

        driver_data, error = get_driver_form_data()

        if error:

            flash(error, "danger")

            return render_template(
                "driver_form.html",
                driver=None,
                form_title="Register New Driver"
            )

        connection = get_db_connection()

        if not connection:
            flash("Database connection unavailable.", "danger")
            return redirect(url_for("driver_new"))

        cursor = connection.cursor()

        try:

            driver_code = generate_driver_code()

            cursor.execute("""
                INSERT INTO drivers (
                    driver_code,
                    full_name,
                    phone,
                    email,
                    national_id,
                    address,
                    license_number,
                    license_class,
                    license_expiry,
                    hire_date,
                    employment_status,
                    availability_status,
                    emergency_contact_name,
                    emergency_contact_phone,
                    notes
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s
                )
            """, (driver_code,) + driver_data)

            driver_id = cursor.lastrowid

            connection.commit()

            flash(
                f"Driver {driver_data[0]} registered successfully.",
                "success"
            )

            return redirect(
                url_for("driver_profile", driver_id=driver_id)
            )

        except Exception as e:

            connection.rollback()
            print("Driver registration error:", e)

            flash(
                "Unable to register driver. Check whether the email, ID or licence number already exists.",
                "danger"
            )

        finally:
            cursor.close()
            connection.close()

    return render_template(
        "driver_form.html",
        driver=None,
        form_title="Register New Driver"
    )


# =====================================================
# DRIVERS - VIEW DRIVER PROFILE
# =====================================================

@app.route("/drivers/<int:driver_id>")
def driver_profile(driver_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM drivers
            WHERE id = %s
        """, (driver_id,))

        driver = cursor.fetchone()

        if not driver:
            flash("Driver record was not found.", "warning")
            return redirect(url_for("drivers"))

        today = date.today()
        warning_date = today + timedelta(days=30)

        return render_template(
            "driver_profile.html",
            driver=driver,
            today=today,
            warning_date=warning_date
        )

    except Exception as e:

        print("Driver profile retrieval error:", e)
        return "Unable to load driver profile.", 500

    finally:
        cursor.close()
        connection.close()


# =====================================================
# DRIVERS - EDIT DRIVER
# =====================================================

@app.route("/drivers/<int:driver_id>/edit", methods=["GET", "POST"])
def driver_edit(driver_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM drivers
            WHERE id = %s
        """, (driver_id,))

        driver = cursor.fetchone()

        if not driver:
            flash("Driver record was not found.", "warning")
            return redirect(url_for("drivers"))

        if request.method == "POST":

            driver_data, error = get_driver_form_data()

            if error:

                flash(error, "danger")

                return render_template(
                    "driver_form.html",
                    driver=driver,
                    form_title="Edit Driver"
                )

            update_cursor = connection.cursor()

            try:

                update_cursor.execute("""
                    UPDATE drivers
                    SET
                        full_name = %s,
                        phone = %s,
                        email = %s,
                        national_id = %s,
                        address = %s,
                        license_number = %s,
                        license_class = %s,
                        license_expiry = %s,
                        hire_date = %s,
                        employment_status = %s,
                        availability_status = %s,
                        emergency_contact_name = %s,
                        emergency_contact_phone = %s,
                        notes = %s
                    WHERE id = %s
                """, driver_data + (driver_id,))

                connection.commit()

                flash(
                    "Driver information updated successfully.",
                    "success"
                )

                return redirect(
                    url_for("driver_profile", driver_id=driver_id)
                )

            except Exception as e:

                connection.rollback()
                print("Driver update error:", e)

                flash(
                    "Unable to update driver. Check whether the email, ID or licence number already exists.",
                    "danger"
                )

                return redirect(
                    url_for("driver_edit", driver_id=driver_id)
                )

            finally:
                update_cursor.close()

        return render_template(
            "driver_form.html",
            driver=driver,
            form_title="Edit Driver"
        )

    except Exception as e:

        print("Driver editing error:", e)
        return "Unable to load driver information.", 500

    finally:
        cursor.close()
        connection.close()


# =====================================================
# DRIVERS - ARCHIVE DRIVER
# =====================================================

@app.route("/drivers/<int:driver_id>/archive", methods=["POST"])
def driver_archive(driver_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        flash("Database connection unavailable.", "danger")
        return redirect(url_for("drivers"))

    cursor = connection.cursor()

    try:

        cursor.execute("""
            UPDATE drivers
            SET
                employment_status = 'Inactive',
                availability_status = 'Unavailable'
            WHERE id = %s
        """, (driver_id,))

        if cursor.rowcount == 0:

            flash("Driver record was not found.", "warning")

        else:

            connection.commit()

            flash(
                "Driver has been archived successfully.",
                "success"
            )

    except Exception as e:

        connection.rollback()
        print("Driver archive error:", e)

        flash("Unable to archive driver.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("drivers"))


# =====================================================
# DRIVERS - DELETE DRIVER
# =====================================================

@app.route("/drivers/<int:driver_id>/delete", methods=["POST"])
def driver_delete(driver_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        flash("Database connection unavailable.", "danger")
        return redirect(url_for("drivers"))

    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT full_name, driver_code
            FROM drivers
            WHERE id = %s
        """, (driver_id,))

        driver = cursor.fetchone()

        if not driver:

            flash("Driver record was not found.", "warning")

        else:

            cursor.execute("""
                DELETE FROM drivers
                WHERE id = %s
            """, (driver_id,))

            connection.commit()

            flash(
                f"Driver {driver[0]} ({driver[1]}) deleted successfully.",
                "success"
            )

    except Exception as e:

        connection.rollback()
        print("Driver deletion error:", e)

        flash(
            "Unable to delete this driver. The record may be linked to other operational records.",
            "danger"
        )

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("drivers"))


# =====================================================
# SHARED MODULE PAGE
# =====================================================

def render_module_page(title, description, icon):

    protection = login_required()

    if protection:
        return protection

    return render_template(
        "module_placeholder.html",
        module_title=title,
        module_description=description,
        module_icon=icon
    )


# =====================================================
# TRIPS MANAGEMENT
# =====================================================

@app.route("/trips")
def trips():

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                t.*,
                v.registration_number,
                v.make,
                v.model,
                d.full_name AS driver_name,
                d.driver_code
            FROM trips t
            LEFT JOIN vehicles v ON t.vehicle_id = v.id
            LEFT JOIN drivers d ON t.driver_id = d.id
            ORDER BY t.created_at DESC
        """)

        trip_records = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_trips,
                COALESCE(SUM(CASE
                    WHEN trip_status = 'Planned' THEN 1
                    ELSE 0
                END), 0) AS planned_trips,
                COALESCE(SUM(CASE
                    WHEN trip_status = 'In Progress' THEN 1
                    ELSE 0
                END), 0) AS active_trips,
                COALESCE(SUM(CASE
                    WHEN trip_status = 'Completed' THEN 1
                    ELSE 0
                END), 0) AS completed_trips
            FROM trips
        """)

        statistics = cursor.fetchone()

        return render_template(
            "trips.html",
            trips=trip_records,
            statistics=statistics
        )

    except Exception as e:
        print("Trips retrieval error:", e)
        return "Unable to load trip information.", 500

    finally:
        cursor.close()
        connection.close()
# =====================================================
# REGISTER NEW TRIP
# =====================================================

@app.route("/trips/register", methods=["GET", "POST"])
def trip_register():

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        if request.method == "POST":

            origin = request.form.get("origin", "").strip()
            destination = request.form.get("destination", "").strip()
            departure_date = request.form.get("departure_date")
            expected_return_date = request.form.get("expected_return_date") or None
            vehicle_id = request.form.get("vehicle_id") or None
            driver_id = request.form.get("driver_id") or None
            distance_km = request.form.get("distance_km") or 0
            purpose = request.form.get("purpose", "").strip()
            notes = request.form.get("notes", "").strip()

            if not origin or not destination or not departure_date:
                flash("Please complete all required trip details.", "danger")

            elif origin.lower() == destination.lower():
                flash("Origin and destination cannot be the same.", "danger")

            else:

                cursor.execute("SELECT UUID() AS trip_uuid")
                trip_uuid = cursor.fetchone()["trip_uuid"]

                trip_number = f"TRP-{trip_uuid[:8].upper()}"

                cursor.execute("""
                    INSERT INTO trips (
                        trip_number,
                        origin,
                        destination,
                        departure_date,
                        expected_return_date,
                        vehicle_id,
                        driver_id,
                        distance_km,
                        purpose,
                        trip_status,
                        notes
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    trip_number,
                    origin,
                    destination,
                    departure_date,
                    expected_return_date,
                    vehicle_id,
                    driver_id,
                    distance_km,
                    purpose,
                    "Planned",
                    notes
                ))

                connection.commit()

                flash(
                    f"Trip {trip_number} registered successfully.",
                    "success"
                )

                return redirect(url_for("trips"))

        cursor.execute("""
            SELECT id, registration_number, make, model
            FROM vehicles
            WHERE operational_status = 'Available'
            ORDER BY registration_number
        """)

        vehicles = cursor.fetchall()

        cursor.execute("""
            SELECT id, full_name, driver_code, availability_status
            FROM drivers
            WHERE employment_status = 'Active'
            ORDER BY full_name
        """)

        drivers = cursor.fetchall()

        return render_template(
            "trip_form.html",
            vehicles=vehicles,
            drivers=drivers
        )

    except Exception as e:
        connection.rollback()
        print("Trip registration error:", e)
        flash("Unable to register the trip. Please check the details.", "danger")

        return redirect(url_for("trip_register"))

    finally:
        cursor.close()
        connection.close()

# =====================================================
# TRIP PROFILE
# =====================================================

@app.route("/trips/<int:trip_id>")
def trip_profile(trip_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                t.*,
                v.registration_number,
                v.make,
                v.model,
                v.vehicle_type,
                d.full_name AS driver_name,
                d.driver_code,
                d.phone AS driver_phone,
                d.license_number
            FROM trips t
            LEFT JOIN vehicles v ON t.vehicle_id = v.id
            LEFT JOIN drivers d ON t.driver_id = d.id
            WHERE t.id = %s
        """, (trip_id,))

        trip = cursor.fetchone()

        if not trip:
            flash("Trip record not found.", "danger")
            return redirect(url_for("trips"))

        return render_template("trip_profile.html", trip=trip)

    except Exception as e:
        print("Trip profile error:", e)
        return "Unable to load trip profile.", 500

    finally:
        cursor.close()
        connection.close()

        
# =====================================================
# EDIT TRIP
# =====================================================

@app.route("/trips/<int:trip_id>/edit", methods=["GET", "POST"])
def trip_edit(trip_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT * FROM trips WHERE id = %s",
            (trip_id,)
        )
        trip = cursor.fetchone()

        if not trip:
            flash("Trip record not found.", "danger")
            return redirect(url_for("trips"))

        if request.method == "POST":

            origin = request.form.get("origin", "").strip()
            destination = request.form.get("destination", "").strip()
            departure_date = request.form.get("departure_date")
            expected_return_date = request.form.get("expected_return_date") or None
            vehicle_id = request.form.get("vehicle_id") or None
            driver_id = request.form.get("driver_id") or None
            distance_km = request.form.get("distance_km") or 0
            purpose = request.form.get("purpose", "").strip()
            notes = request.form.get("notes", "").strip()

            if not origin or not destination or not departure_date:
                flash("Please complete all required trip details.", "danger")

            elif origin.lower() == destination.lower():
                flash("Origin and destination cannot be the same.", "danger")

            else:
                cursor.execute("""
                    UPDATE trips
                    SET
                        origin = %s,
                        destination = %s,
                        departure_date = %s,
                        expected_return_date = %s,
                        vehicle_id = %s,
                        driver_id = %s,
                        distance_km = %s,
                        purpose = %s,
                        notes = %s
                    WHERE id = %s
                """, (
                    origin,
                    destination,
                    departure_date,
                    expected_return_date,
                    vehicle_id,
                    driver_id,
                    distance_km,
                    purpose,
                    notes,
                    trip_id
                ))

                connection.commit()

                flash(
                    f"Trip {trip['trip_number']} updated successfully.",
                    "success"
                )

                return redirect(
                    url_for("trip_profile", trip_id=trip_id)
                )

        cursor.execute("""
            SELECT id, registration_number, make, model
            FROM vehicles
            WHERE operational_status = 'Available'
               OR id = %s
            ORDER BY registration_number
        """, (trip.get("vehicle_id") or 0,))

        vehicles = cursor.fetchall()

        cursor.execute("""
            SELECT id, full_name, driver_code
            FROM drivers
            WHERE employment_status = 'Active'
               OR id = %s
            ORDER BY full_name
        """, (trip.get("driver_id") or 0,))

        drivers = cursor.fetchall()

        return render_template(
            "trip_edit.html",
            trip=trip,
            vehicles=vehicles,
            drivers=drivers
        )

    except Exception as e:
        connection.rollback()
        print("Trip update error:", e)
        flash("Unable to update the trip.", "danger")
        return redirect(url_for("trips"))

    finally:
        cursor.close()
        connection.close()


# =====================================================
# DELETE TRIP
# =====================================================

@app.route("/trips/<int:trip_id>/delete", methods=["POST"])
def trip_delete(trip_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT trip_number FROM trips WHERE id = %s",
            (trip_id,)
        )

        trip = cursor.fetchone()

        if not trip:
            flash("Trip record not found.", "danger")
            return redirect(url_for("trips"))

        cursor.execute(
            "DELETE FROM trips WHERE id = %s",
            (trip_id,)
        )

        connection.commit()

        flash(
            f"Trip {trip['trip_number']} deleted successfully.",
            "success"
        )

        return redirect(url_for("trips"))

    except Exception as e:
        connection.rollback()
        print("Trip deletion error:", e)
        flash("Unable to delete the trip.", "danger")
        return redirect(url_for("trips"))

    finally:
        cursor.close()
        connection.close()

# =====================================================
# SHIPMENTS AND DELIVERIES
# =====================================================

def generate_shipment_number():
    return f"SHP-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"


@app.route("/shipments")
def shipments():

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                s.*,
                t.trip_number,
                t.trip_status
            FROM shipments s
            LEFT JOIN trips t ON s.trip_id = t.id
            ORDER BY s.created_at DESC
        """)

        shipment_records = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_shipments,

                COALESCE(SUM(
                    CASE WHEN shipment_status = 'Pending'
                    THEN 1 ELSE 0 END
                ), 0) AS pending_shipments,

                COALESCE(SUM(
                    CASE WHEN shipment_status = 'In Transit'
                    THEN 1 ELSE 0 END
                ), 0) AS in_transit_shipments,

                COALESCE(SUM(
                    CASE WHEN shipment_status = 'Delivered'
                    THEN 1 ELSE 0 END
                ), 0) AS delivered_shipments

            FROM shipments
        """)

        statistics = cursor.fetchone()

        return render_template(
            "shipments.html",
            shipments=shipment_records,
            statistics=statistics
        )

    except Exception as e:

        print("Shipment retrieval error:", e)
        return "Unable to load shipment records.", 500

    finally:
        cursor.close()
        connection.close()

# =====================================================
# SHIPMENTS AND DELIVERIES
# =====================================================

def generate_shipment_number():
    return f"SHP-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"


def record_shipment_history(
    cursor,
    shipment_id,
    previous_status,
    new_status,
    location=None,
    event_notes=None
):
    cursor.execute("""
        INSERT INTO shipment_delivery_history (
            shipment_id,
            previous_status,
            new_status,
            location,
            event_notes,
            recorded_by
        )
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (
        shipment_id,
        previous_status,
        new_status,
        location,
        event_notes,
        session.get("user_id")
    ))



# =====================================================
# REGISTER NEW SHIPMENT
# =====================================================

@app.route("/shipments/new", methods=["GET", "POST"])
def shipment_new():

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        if request.method == "POST":

            customer_name = request.form.get("customer_name", "").strip()
            customer_phone = request.form.get("customer_phone", "").strip()
            customer_email = request.form.get("customer_email", "").strip()

            pickup_location = request.form.get("pickup_location", "").strip()
            delivery_address = request.form.get("delivery_address", "").strip()

            cargo_description = request.form.get("cargo_description", "").strip()

            quantity = request.form.get("quantity", "1").strip()
            quantity_unit = request.form.get("quantity_unit", "Units").strip()
            weight_kg = request.form.get("weight_kg", "0").strip()

            shipment_date_input = request.form.get("shipment_date", "").strip()
            expected_delivery_input = request.form.get(
                "expected_delivery_date", ""
            ).strip()

            notes = request.form.get("notes", "").strip()

            if not all([
                customer_name,
                pickup_location,
                delivery_address,
                cargo_description,
                shipment_date_input
            ]):
                flash("Please complete all required shipment fields.", "danger")

            else:
                try:
                    quantity = float(quantity)
                    weight_kg = float(weight_kg)

                    shipment_date = date.fromisoformat(shipment_date_input)

                    expected_delivery_date = (
                        date.fromisoformat(expected_delivery_input)
                        if expected_delivery_input else None
                    )

                    if quantity <= 0 or weight_kg < 0:
                        raise ValueError("Invalid quantity or weight.")

                    if (
                        expected_delivery_date
                        and expected_delivery_date < shipment_date
                    ):
                        raise ValueError(
                            "Expected delivery date cannot be before shipment date."
                        )

                    shipment_number = generate_shipment_number()

                    cursor.execute("""
                        INSERT INTO shipments (
                            shipment_number,
                            customer_name,
                            customer_phone,
                            customer_email,
                            pickup_location,
                            delivery_address,
                            cargo_description,
                            quantity,
                            quantity_unit,
                            weight_kg,
                            shipment_date,
                            expected_delivery_date,
                            shipment_status,
                            notes
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s, %s
                        )
                    """, (
                        shipment_number,
                        customer_name,
                        customer_phone or None,
                        customer_email or None,
                        pickup_location,
                        delivery_address,
                        cargo_description,
                        quantity,
                        quantity_unit or "Units",
                        weight_kg,
                        shipment_date,
                        expected_delivery_date,
                        "Pending",
                        notes or None
                    ))

                    shipment_id = cursor.lastrowid

                    record_shipment_history(
                        cursor,
                        shipment_id,
                        None,
                        "Pending",
                        pickup_location,
                        "Shipment registered."
                    )

                    connection.commit()

                    flash(
                        f"Shipment {shipment_number} registered successfully.",
                        "success"
                    )

                    return redirect(url_for("shipments"))

                except ValueError as e:
                    connection.rollback()
                    flash(str(e), "danger")

        return render_template(
            "shipment_form.html",
            shipment=None,
            form_title="Register New Shipment"
        )

    except Exception as e:
        connection.rollback()
        print("Shipment registration error:", e)
        flash("Unable to register shipment.", "danger")
        return redirect(url_for("shipments"))

    finally:
        cursor.close()
        connection.close()

# =====================================================
# EDIT SHIPMENT
# =====================================================

@app.route("/shipments/<int:shipment_id>/edit", methods=["GET", "POST"])
def shipment_edit(shipment_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM shipments
            WHERE id = %s
        """, (shipment_id,))

        shipment = cursor.fetchone()

        if not shipment:
            flash("Shipment not found.", "danger")
            return redirect(url_for("shipments"))

        if request.method == "POST":

            customer_name = request.form.get("customer_name", "").strip()
            customer_phone = request.form.get("customer_phone", "").strip()
            customer_email = request.form.get("customer_email", "").strip()
            pickup_location = request.form.get("pickup_location", "").strip()
            delivery_address = request.form.get("delivery_address", "").strip()
            cargo_description = request.form.get("cargo_description", "").strip()
            quantity_unit = request.form.get("quantity_unit", "Units").strip()
            notes = request.form.get("notes", "").strip()

            try:
                quantity = float(request.form.get("quantity", "1"))
                weight_kg = float(request.form.get("weight_kg", "0"))

                shipment_date = date.fromisoformat(
                    request.form.get("shipment_date", "").strip()
                )

                expected_delivery_input = request.form.get(
                    "expected_delivery_date", ""
                ).strip()

                expected_delivery_date = (
                    date.fromisoformat(expected_delivery_input)
                    if expected_delivery_input else None
                )

                if not all([
                    customer_name,
                    pickup_location,
                    delivery_address,
                    cargo_description
                ]):
                    raise ValueError("Please complete all required fields.")

                if quantity <= 0 or weight_kg < 0:
                    raise ValueError("Quantity must be above zero and weight cannot be negative.")

                if expected_delivery_date and expected_delivery_date < shipment_date:
                    raise ValueError("Expected delivery date cannot be before shipment date.")

                cursor.execute("""
                    UPDATE shipments
                    SET
                        customer_name = %s,
                        customer_phone = %s,
                        customer_email = %s,
                        pickup_location = %s,
                        delivery_address = %s,
                        cargo_description = %s,
                        quantity = %s,
                        quantity_unit = %s,
                        weight_kg = %s,
                        shipment_date = %s,
                        expected_delivery_date = %s,
                        notes = %s
                    WHERE id = %s
                """, (
                    customer_name,
                    customer_phone or None,
                    customer_email or None,
                    pickup_location,
                    delivery_address,
                    cargo_description,
                    quantity,
                    quantity_unit or "Units",
                    weight_kg,
                    shipment_date,
                    expected_delivery_date,
                    notes or None,
                    shipment_id
                ))

                connection.commit()

                flash(
                    f"Shipment {shipment['shipment_number']} updated successfully.",
                    "success"
                )

                return redirect(
                    url_for("shipment_profile", shipment_id=shipment_id)
                )

            except ValueError as e:
                connection.rollback()
                flash(str(e), "danger")

                # Keep the user's submitted values in the form.
                shipment.update({
                    "customer_name": customer_name,
                    "customer_phone": customer_phone,
                    "customer_email": customer_email,
                    "pickup_location": pickup_location,
                    "delivery_address": delivery_address,
                    "cargo_description": cargo_description,
                    "quantity": request.form.get("quantity", "1"),
                    "quantity_unit": quantity_unit,
                    "weight_kg": request.form.get("weight_kg", "0"),
                    "shipment_date": request.form.get("shipment_date", ""),
                    "expected_delivery_date": expected_delivery_input,
                    "notes": notes
                })

        return render_template(
            "shipment_form.html",
            shipment=shipment,
            form_title="Edit Shipment"
        )
    except Exception as e:
        import traceback
        print("SHIPMENT EDIT ERROR:")
        traceback.print_exc()
        flash("Unable to update shipment.", "danger")
        return redirect(url_for("shipments"))

    finally:
        cursor.close()
        connection.close()


# =====================================================
# DELETE SHIPMENT
# =====================================================

@app.route("/shipments/<int:shipment_id>/delete", methods=["POST"])
def shipment_delete(shipment_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT id, shipment_number, shipment_status
            FROM shipments
            WHERE id = %s
            FOR UPDATE
        """, (shipment_id,))

        shipment = cursor.fetchone()

        if not shipment:
            flash("Shipment not found.", "danger")
            return redirect(url_for("shipments"))

        if shipment["shipment_status"] == "Delivered":
            flash(
                "Delivered shipments cannot be deleted. "
                "Their delivery records must be preserved.",
                "warning"
            )
            return redirect(url_for("shipments"))

        # Remove associated delivery history first.
        cursor.execute("""
            DELETE FROM shipment_delivery_history
            WHERE shipment_id = %s
        """, (shipment_id,))

        # Delete the shipment.
        cursor.execute("""
            DELETE FROM shipments
            WHERE id = %s
        """, (shipment_id,))

        connection.commit()

        flash(
            f"Shipment {shipment['shipment_number']} deleted successfully.",
            "success"
        )

    except Exception as e:
        connection.rollback()
        print("Shipment deletion error:", e)
        flash(
            "Unable to delete shipment. It may be linked to other records.",
            "danger"
        )

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("shipments"))

# =====================================================
# SHIPMENT PROFILE
# =====================================================

@app.route("/shipments/<int:shipment_id>")
def shipment_profile(shipment_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                s.*,
                t.trip_number,
                t.origin,
                t.destination,
                t.trip_status
            FROM shipments s
            LEFT JOIN trips t ON s.trip_id = t.id
            WHERE s.id = %s
        """, (shipment_id,))

        shipment = cursor.fetchone()

        if not shipment:
            flash("Shipment not found.", "danger")
            return redirect(url_for("shipments"))

        cursor.execute("""
            SELECT
                h.*,
                u.full_name AS recorded_by_name
            FROM shipment_delivery_history h
            LEFT JOIN users u ON h.recorded_by = u.id
            WHERE h.shipment_id = %s
            ORDER BY h.event_date DESC, h.id DESC
        """, (shipment_id,))

        history = cursor.fetchall()

        cursor.execute("""
            SELECT id, trip_number, origin, destination, trip_status
            FROM trips
            WHERE trip_status IN ('Planned', 'In Progress')
            ORDER BY departure_date DESC
        """)

        available_trips = cursor.fetchall()

        return render_template(
            "shipment_profile.html",
            shipment=shipment,
            history=history,
            available_trips=available_trips
        )
    except Exception as e:
        import traceback
        print("\n========== SHIPMENT PROFILE ERROR ==========")
        traceback.print_exc()
        print("============================================\n")
        return "Unable to open shipment profile. Check the Flask terminal.", 500

    finally:
        cursor.close()
        connection.close()


# =====================================================
# ASSIGN SHIPMENT TO TRIP
# =====================================================

@app.route(
    "/shipments/<int:shipment_id>/assign-trip",
    methods=["POST"]
)
def assign_shipment_trip(shipment_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        trip_id = request.form.get("trip_id", "").strip()

        if not trip_id:
            flash("Please select a trip.", "danger")
            return redirect(url_for("shipment_profile", shipment_id=shipment_id))

        cursor.execute("""
            SELECT *
            FROM shipments
            WHERE id = %s
            FOR UPDATE
        """, (shipment_id,))

        shipment = cursor.fetchone()

        if not shipment:
            flash("Shipment not found.", "danger")
            return redirect(url_for("shipments"))

        if shipment["shipment_status"] in ("Delivered", "Cancelled"):
            flash("This shipment cannot be assigned to a trip.", "danger")
            return redirect(url_for("shipment_profile", shipment_id=shipment_id))

        cursor.execute("""
            SELECT id, trip_status
            FROM trips
            WHERE id = %s
        """, (trip_id,))

        trip = cursor.fetchone()

        if not trip or trip["trip_status"] not in ("Planned", "In Progress"):
            flash("The selected trip is unavailable.", "danger")
            return redirect(url_for("shipment_profile", shipment_id=shipment_id))

        previous_status = shipment["shipment_status"]

        cursor.execute("""
            UPDATE shipments
            SET trip_id = %s,
                shipment_status = 'Assigned'
            WHERE id = %s
        """, (trip_id, shipment_id))

        record_shipment_history(
            cursor,
            shipment_id,
            previous_status,
            "Assigned",
            shipment["pickup_location"],
            "Shipment assigned to a trip."
        )

        connection.commit()

        flash("Shipment successfully assigned to the trip.", "success")

    except Exception as e:
        connection.rollback()
        print("Shipment assignment error:", e)
        flash("Unable to assign shipment.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("shipment_profile", shipment_id=shipment_id))


# =====================================================
# UPDATE SHIPMENT STATUS
# =====================================================

@app.route(
    "/shipments/<int:shipment_id>/status",
    methods=["POST"]
)
def update_shipment_status(shipment_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        new_status = request.form.get("shipment_status", "").strip()
        location = request.form.get("location", "").strip()
        event_notes = request.form.get("event_notes", "").strip()

        allowed_statuses = [
            "Pending",
            "Assigned",
            "In Transit",
            "Failed",
            "Cancelled"
        ]

        if new_status not in allowed_statuses:
            flash("Invalid shipment status.", "danger")
            return redirect(url_for("shipment_profile", shipment_id=shipment_id))

        cursor.execute("""
            SELECT shipment_status
            FROM shipments
            WHERE id = %s
            FOR UPDATE
        """, (shipment_id,))

        shipment = cursor.fetchone()

        if not shipment:
            flash("Shipment not found.", "danger")
            return redirect(url_for("shipments"))

        previous_status = shipment["shipment_status"]

        cursor.execute("""
            UPDATE shipments
            SET shipment_status = %s
            WHERE id = %s
        """, (new_status, shipment_id))

        record_shipment_history(
            cursor,
            shipment_id,
            previous_status,
            new_status,
            location or None,
            event_notes or "Shipment status updated."
        )

        connection.commit()

        flash("Shipment status updated successfully.", "success")

    except Exception as e:
        connection.rollback()
        print("Shipment status update error:", e)
        flash("Unable to update shipment status.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("shipment_profile", shipment_id=shipment_id))


# =====================================================
# CONFIRM SHIPMENT DELIVERY
# =====================================================

@app.route(
    "/shipments/<int:shipment_id>/deliver",
    methods=["POST"]
)
def confirm_shipment_delivery(shipment_id):

    protection = login_required()
    if protection:
        return protection

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        received_by = request.form.get("received_by", "").strip()
        receiver_contact = request.form.get("receiver_contact", "").strip()
        delivery_notes = request.form.get("delivery_notes", "").strip()
        proof_path = request.form.get(
            "proof_of_delivery_path", ""
        ).strip()

        if not received_by:
            flash("Please enter the name of the person receiving the shipment.", "danger")
            return redirect(url_for("shipment_profile", shipment_id=shipment_id))

        cursor.execute("""
            SELECT shipment_status
            FROM shipments
            WHERE id = %s
            FOR UPDATE
        """, (shipment_id,))

        shipment = cursor.fetchone()

        if not shipment:
            flash("Shipment not found.", "danger")
            return redirect(url_for("shipments"))

        if shipment["shipment_status"] in ("Delivered", "Cancelled"):
            flash("This shipment cannot be marked as delivered.", "danger")
            return redirect(url_for("shipment_profile", shipment_id=shipment_id))

        previous_status = shipment["shipment_status"]

        cursor.execute("""
            UPDATE shipments
            SET shipment_status = 'Delivered',
                delivered_at = NOW(),
                received_by = %s,
                receiver_contact = %s,
                delivery_notes = %s,
                proof_of_delivery_path = %s
            WHERE id = %s
        """, (
            received_by,
            receiver_contact or None,
            delivery_notes or None,
            proof_path or None,
            shipment_id
        ))

        record_shipment_history(
            cursor,
            shipment_id,
            previous_status,
            "Delivered",
            None,
            delivery_notes or f"Shipment received by {received_by}."
        )

        connection.commit()

        flash("Delivery confirmed successfully.", "success")

    except Exception as e:
        connection.rollback()
        print("Delivery confirmation error:", e)
        flash("Unable to confirm delivery.", "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("shipment_profile", shipment_id=shipment_id))

# =====================================================
# FUEL MANAGEMENT - VALIDATION
# =====================================================

def get_fuel_form_data():

    vehicle_id = request.form.get("vehicle_id", "").strip()
    driver_id = request.form.get("driver_id", "").strip() or None

    fuel_station = request.form.get(
        "fuel_station", ""
    ).strip()

    fuel_type = request.form.get(
        "fuel_type", ""
    ).strip()

    litres = request.form.get("litres", "").strip()

    cost_per_litre = request.form.get(
        "cost_per_litre", ""
    ).strip()

    odometer_reading = request.form.get(
        "odometer_reading", ""
    ).strip()

    fuel_date_input = request.form.get(
        "fuel_date", ""
    ).strip()

    notes = request.form.get("notes", "").strip() or None

    if not all([
        vehicle_id,
        fuel_station,
        fuel_type,
        litres,
        cost_per_litre,
        odometer_reading,
        fuel_date_input
    ]):
        return None, "Please complete all required fuel record fields."

    if len(fuel_station) > 150:
        return None, "Fuel station name is too long."

    allowed_fuel_types = [
        "Diesel",
        "Petrol",
        "Electric",
        "Hybrid",
        "Other"
    ]

    if fuel_type not in allowed_fuel_types:
        return None, "Please select a valid fuel type."

    try:

        vehicle_id = int(vehicle_id)

        if driver_id:
            driver_id = int(driver_id)

        litres = float(litres)
        cost_per_litre = float(cost_per_litre)
        odometer_reading = float(odometer_reading)

        fuel_date = date.fromisoformat(fuel_date_input)

        if litres <= 0:
            return None, "Litres purchased must be greater than zero."

        if cost_per_litre <= 0:
            return None, "Cost per litre must be greater than zero."

        if odometer_reading < 0:
            return None, "Odometer reading cannot be negative."

        if fuel_date > date.today():
            return None, "Fuel purchase date cannot be in the future."

        total_cost = round(litres * cost_per_litre, 2)

    except (ValueError, TypeError):
        return None, "Please enter valid fuel purchase information."

    return {
        "vehicle_id": vehicle_id,
        "driver_id": driver_id,
        "fuel_station": fuel_station,
        "fuel_type": fuel_type,
        "litres": litres,
        "cost_per_litre": cost_per_litre,
        "total_cost": total_cost,
        "odometer_reading": odometer_reading,
        "fuel_date": fuel_date,
        "notes": notes
    }, None


# =====================================================
# FUEL MANAGEMENT - LOAD FORM DATA
# =====================================================

def get_fuel_form_options(cursor):

    cursor.execute("""
        SELECT
            id,
            registration_number,
            make,
            model,
            fuel_type
        FROM vehicles
        ORDER BY registration_number
    """)

    vehicles = cursor.fetchall()

    cursor.execute("""
        SELECT
            id,
            full_name,
            driver_code
        FROM drivers
        WHERE employment_status = 'Active'
        ORDER BY full_name
    """)

    drivers = cursor.fetchall()

    return vehicles, drivers

# =====================================================
# FUEL MANAGEMENT - FUEL DASHBOARD
# =====================================================

@app.route("/fuel")
def fuel():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    search = request.args.get("search", "").strip()

    try:

        # FUEL STATISTICS

        cursor.execute("""
            SELECT
                COUNT(*) AS total_records,

                COALESCE(SUM(litres), 0) AS total_litres,

                COALESCE(SUM(total_cost), 0) AS total_expenditure,

                COALESCE(SUM(
                    CASE
                        WHEN MONTH(fuel_date) = MONTH(CURDATE())
                        AND YEAR(fuel_date) = YEAR(CURDATE())
                        THEN total_cost
                        ELSE 0
                    END
                ), 0) AS monthly_expenditure

            FROM fuel_records
        """)

        statistics = cursor.fetchone()

        # FUEL TRANSACTION RECORDS

        query = """
            SELECT
                f.*,

                v.registration_number,
                v.make,
                v.model,

                d.full_name AS driver_name,
                d.driver_code

            FROM fuel_records f

            LEFT JOIN vehicles v
                ON f.vehicle_id = v.id

            LEFT JOIN drivers d
                ON f.driver_id = d.id

            WHERE 1=1
        """

        parameters = []

        if search:

            query += """
                AND (
                    v.registration_number LIKE %s
                    OR d.full_name LIKE %s
                    OR f.fuel_station LIKE %s
                    OR f.fuel_type LIKE %s
                )
            """

            search_value = f"%{search}%"

            parameters.extend([
                search_value,
                search_value,
                search_value,
                search_value
            ])

        query += """
            ORDER BY f.fuel_date DESC, f.id DESC
        """

        cursor.execute(query, tuple(parameters))

        fuel_records = cursor.fetchall()

        # DISPLAY FUEL DASHBOARD
        return render_template(
            "fuel.html",
            fuel_records=fuel_records,
            total_records=statistics["total_records"],
            total_litres=statistics["total_litres"],
            total_expenditure=statistics["total_expenditure"],
            monthly_expenditure=statistics["monthly_expenditure"],
            search=search
        )

    except Exception as e:

        print("Fuel dashboard error:", e)

        return "Unable to load fuel management information.", 500

    finally:

        cursor.close()
        connection.close()
# =====================================================
# FUEL MANAGEMENT - REGISTER FUEL PURCHASE
# =====================================================

@app.route("/fuel/new", methods=["GET", "POST"])
def fuel_new():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        if request.method == "POST":

            fuel_data, error = get_fuel_form_data()

            if error:

                flash(error, "danger")

            else:

                cursor.execute("""
                    SELECT id
                    FROM vehicles
                    WHERE id = %s
                """, (fuel_data["vehicle_id"],))

                vehicle = cursor.fetchone()

                if not vehicle:

                    flash("Selected vehicle was not found.", "danger")

                else:

                    if fuel_data["driver_id"]:

                        cursor.execute("""
                            SELECT id
                            FROM drivers
                            WHERE id = %s
                            AND employment_status = 'Active'
                        """, (fuel_data["driver_id"],))

                        driver = cursor.fetchone()

                        if not driver:

                            flash("Selected driver is unavailable.", "danger")

                            vehicles, drivers = get_fuel_form_options(cursor)

                            return render_template(
                                "fuel_form.html",
                                vehicles=vehicles,
                                drivers=drivers,
                                fuel_record=None,
                                form_title="Record Fuel Purchase"
                            )

                    cursor.execute("""
                        INSERT INTO fuel_records (
                            vehicle_id,
                            driver_id,
                            fuel_station,
                            fuel_type,
                            litres,
                            cost_per_litre,
                            total_cost,
                            odometer_reading,
                            fuel_date,
                            notes
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s
                        )
                    """, (
                        fuel_data["vehicle_id"],
                        fuel_data["driver_id"],
                        fuel_data["fuel_station"],
                        fuel_data["fuel_type"],
                        fuel_data["litres"],
                        fuel_data["cost_per_litre"],
                        fuel_data["total_cost"],
                        fuel_data["odometer_reading"],
                        fuel_data["fuel_date"],
                        fuel_data["notes"]
                    ))

                    fuel_id = cursor.lastrowid

                    connection.commit()

                    flash(
                        "Fuel purchase recorded successfully.",
                        "success"
                    )

                    return redirect(
                        url_for("fuel_profile", fuel_id=fuel_id)
                    )

        vehicles, drivers = get_fuel_form_options(cursor)

        return render_template(
            "fuel_form.html",
            vehicles=vehicles,
            drivers=drivers,
            fuel_record=None,
            form_title="Record Fuel Purchase"
        )

    except Exception as e:

        connection.rollback()

        print("Fuel registration error:", e)

        flash("Unable to record fuel purchase.", "danger")

        return redirect(url_for("fuel"))

    finally:

        cursor.close()
        connection.close()


# =====================================================
# FUEL MANAGEMENT - VIEW FUEL RECORD
# =====================================================

@app.route("/fuel/<int:fuel_id>")
def fuel_profile(fuel_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                f.*,

                v.registration_number,
                v.make,
                v.model,
                v.vehicle_type,

                d.full_name AS driver_name,
                d.driver_code,
                d.phone AS driver_phone

            FROM fuel_records f

            LEFT JOIN vehicles v
                ON f.vehicle_id = v.id

            LEFT JOIN drivers d
                ON f.driver_id = d.id

            WHERE f.id = %s
        """, (fuel_id,))

        fuel_record = cursor.fetchone()

        if not fuel_record:

            flash("Fuel record was not found.", "warning")

            return redirect(url_for("fuel"))

        return render_template(
            "fuel_profile.html",
            fuel_record=fuel_record
        )

    except Exception as e:

        print("Fuel profile error:", e)

        return "Unable to load fuel record.", 500

    finally:

        cursor.close()
        connection.close()


# =====================================================
# FUEL MANAGEMENT - EDIT FUEL RECORD
# =====================================================

@app.route("/fuel/<int:fuel_id>/edit", methods=["GET", "POST"])
def fuel_edit(fuel_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM fuel_records
            WHERE id = %s
        """, (fuel_id,))

        fuel_record = cursor.fetchone()

        if not fuel_record:

            flash("Fuel record was not found.", "warning")

            return redirect(url_for("fuel"))

        if request.method == "POST":

            fuel_data, error = get_fuel_form_data()

            if error:

                flash(error, "danger")

            else:

                cursor.execute("""
                    SELECT id
                    FROM vehicles
                    WHERE id = %s
                """, (fuel_data["vehicle_id"],))

                if not cursor.fetchone():

                    flash("Selected vehicle was not found.", "danger")

                else:

                    if fuel_data["driver_id"]:

                        cursor.execute("""
                            SELECT id
                            FROM drivers
                            WHERE id = %s
                            AND employment_status = 'Active'
                        """, (fuel_data["driver_id"],))

                        if not cursor.fetchone():

                            flash("Selected driver is unavailable.", "danger")

                            vehicles, drivers = get_fuel_form_options(cursor)

                            return render_template(
                                "fuel_form.html",
                                vehicles=vehicles,
                                drivers=drivers,
                                fuel_record=fuel_record,
                                form_title="Edit Fuel Record"
                            )

                    cursor.execute("""
                        UPDATE fuel_records
                        SET
                            vehicle_id = %s,
                            driver_id = %s,
                            fuel_station = %s,
                            fuel_type = %s,
                            litres = %s,
                            cost_per_litre = %s,
                            total_cost = %s,
                            odometer_reading = %s,
                            fuel_date = %s,
                            notes = %s

                        WHERE id = %s
                    """, (
                        fuel_data["vehicle_id"],
                        fuel_data["driver_id"],
                        fuel_data["fuel_station"],
                        fuel_data["fuel_type"],
                        fuel_data["litres"],
                        fuel_data["cost_per_litre"],
                        fuel_data["total_cost"],
                        fuel_data["odometer_reading"],
                        fuel_data["fuel_date"],
                        fuel_data["notes"],
                        fuel_id
                    ))

                    connection.commit()

                    flash(
                        "Fuel record updated successfully.",
                        "success"
                    )

                    return redirect(
                        url_for("fuel_profile", fuel_id=fuel_id)
                    )

        vehicles, drivers = get_fuel_form_options(cursor)

        return render_template(
            "fuel_form.html",
            vehicles=vehicles,
            drivers=drivers,
            fuel_record=fuel_record,
            form_title="Edit Fuel Record"
        )

    except Exception as e:

        connection.rollback()

        print("Fuel editing error:", e)

        flash("Unable to update fuel record.", "danger")

        return redirect(url_for("fuel"))

    finally:

        cursor.close()
        connection.close()


# =====================================================
# FUEL MANAGEMENT - DELETE FUEL RECORD
# =====================================================

@app.route("/fuel/<int:fuel_id>/delete", methods=["POST"])
def fuel_delete(fuel_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:

        flash("Database connection unavailable.", "danger")

        return redirect(url_for("fuel"))

    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT id
            FROM fuel_records
            WHERE id = %s
        """, (fuel_id,))

        fuel_record = cursor.fetchone()

        if not fuel_record:

            flash("Fuel record was not found.", "warning")

        else:

            cursor.execute("""
                DELETE FROM fuel_records
                WHERE id = %s
            """, (fuel_id,))

            connection.commit()

            flash(
                "Fuel record deleted successfully.",
                "success"
            )

    except Exception as e:

        connection.rollback()

        print("Fuel deletion error:", e)

        flash("Unable to delete fuel record.", "danger")

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for("fuel"))
# =====================================================
# MAINTENANCE MANAGEMENT - VALIDATION
# =====================================================

def get_maintenance_form_data():

    vehicle_id = request.form.get("vehicle_id", "").strip()

    maintenance_type = request.form.get(
        "maintenance_type", ""
    ).strip()

    description = request.form.get(
        "description", ""
    ).strip()

    service_provider = request.form.get(
        "service_provider", ""
    ).strip() or None

    maintenance_date_input = request.form.get(
        "maintenance_date", ""
    ).strip()

    next_service_date_input = request.form.get(
        "next_service_date", ""
    ).strip()

    odometer_reading = request.form.get(
        "odometer_reading", ""
    ).strip()

    parts_cost = request.form.get(
        "parts_cost", "0"
    ).strip()

    labour_cost = request.form.get(
        "labour_cost", "0"
    ).strip()

    maintenance_status = request.form.get(
        "maintenance_status", ""
    ).strip()

    notes = request.form.get(
        "notes", ""
    ).strip() or None

    if not all([
        vehicle_id,
        maintenance_type,
        description,
        maintenance_date_input,
        odometer_reading,
        maintenance_status
    ]):
        return None, "Please complete all required maintenance fields."

    allowed_types = [
        "General Service",
        "Engine Repair",
        "Tyre Replacement",
        "Brake System",
        "Electrical Repair",
        "Inspection",
        "Body Repair",
        "Other"
    ]

    allowed_statuses = [
        "Scheduled",
        "In Progress",
        "Completed",
        "Cancelled"
    ]

    if maintenance_type not in allowed_types:
        return None, "Please select a valid maintenance type."

    if maintenance_status not in allowed_statuses:
        return None, "Please select a valid maintenance status."

    if service_provider and len(service_provider) > 150:
        return None, "Service provider name is too long."

    try:

        vehicle_id = int(vehicle_id)

        odometer_reading = float(odometer_reading)

        parts_cost = float(parts_cost or 0)

        labour_cost = float(labour_cost or 0)

        maintenance_date = date.fromisoformat(
            maintenance_date_input
        )

        next_service_date = (
            date.fromisoformat(next_service_date_input)
            if next_service_date_input else None
        )

        if odometer_reading < 0:
            return None, "Odometer reading cannot be negative."

        if parts_cost < 0 or labour_cost < 0:
            return None, "Maintenance costs cannot be negative."

        if (
            next_service_date
            and next_service_date < maintenance_date
        ):
            return None, "Next service date cannot be before the maintenance date."

        total_cost = round(parts_cost + labour_cost, 2)

    except (ValueError, TypeError):
        return None, "Please enter valid maintenance information."

    return {
        "vehicle_id": vehicle_id,
        "maintenance_type": maintenance_type,
        "description": description,
        "service_provider": service_provider,
        "maintenance_date": maintenance_date,
        "next_service_date": next_service_date,
        "odometer_reading": odometer_reading,
        "parts_cost": parts_cost,
        "labour_cost": labour_cost,
        "total_cost": total_cost,
        "maintenance_status": maintenance_status,
        "notes": notes
    }, None


# =====================================================
# MAINTENANCE MANAGEMENT - LOAD FORM OPTIONS
# =====================================================

def get_maintenance_form_options(cursor):

    cursor.execute("""
        SELECT
            id,
            registration_number,
            make,
            model,
            current_mileage
        FROM vehicles
        ORDER BY registration_number
    """)

    vehicles = cursor.fetchall()

    return vehicles


# =====================================================
# MAINTENANCE MANAGEMENT - DASHBOARD
# =====================================================

@app.route("/maintenance")
def maintenance():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    search = request.args.get("search", "").strip()

    status_filter = request.args.get("status", "").strip()

    try:

        # MAINTENANCE STATISTICS

        cursor.execute("""
            SELECT

                COUNT(*) AS total_records,

                COALESCE(SUM(total_cost), 0)
                    AS total_expenditure,

                COALESCE(SUM(
                    CASE
                        WHEN maintenance_status = 'Scheduled'
                        THEN 1 ELSE 0
                    END
                ), 0) AS scheduled_records,

                COALESCE(SUM(
                    CASE
                        WHEN maintenance_status = 'In Progress'
                        THEN 1 ELSE 0
                    END
                ), 0) AS in_progress_records,

                COALESCE(SUM(
                    CASE
                        WHEN maintenance_status = 'Completed'
                        THEN 1 ELSE 0
                    END
                ), 0) AS completed_records

            FROM maintenance_records
        """)

        statistics = cursor.fetchone()

        # MAINTENANCE RECORDS

        query = """
            SELECT

                m.*,

                v.registration_number,
                v.make,
                v.model,
                v.vehicle_type

            FROM maintenance_records m

            LEFT JOIN vehicles v
                ON m.vehicle_id = v.id

            WHERE 1=1
        """

        parameters = []

        if search:

            query += """
                AND (
                    v.registration_number LIKE %s
                    OR v.make LIKE %s
                    OR v.model LIKE %s
                    OR m.maintenance_type LIKE %s
                    OR m.service_provider LIKE %s
                    OR m.description LIKE %s
                )
            """

            search_value = f"%{search}%"

            parameters.extend([
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value
            ])

        if status_filter in [
            "Scheduled",
            "In Progress",
            "Completed",
            "Cancelled"
        ]:

            query += """
                AND m.maintenance_status = %s
            """

            parameters.append(status_filter)

        query += """
            ORDER BY m.maintenance_date DESC, m.id DESC
        """

        cursor.execute(query, tuple(parameters))

        maintenance_records = cursor.fetchall()

        return render_template(
            "maintenance.html",
            maintenance_records=maintenance_records,
            total_records=statistics["total_records"],
            total_expenditure=statistics["total_expenditure"],
            scheduled_records=statistics["scheduled_records"],
            in_progress_records=statistics["in_progress_records"],
            completed_records=statistics["completed_records"],
            search=search,
            status_filter=status_filter
        )

    except Exception as e:

        print("Maintenance dashboard error:", e)

        return "Unable to load maintenance information.", 500

    finally:

        cursor.close()
        connection.close()


# =====================================================
# MAINTENANCE MANAGEMENT - REGISTER MAINTENANCE
# =====================================================

@app.route("/maintenance/new", methods=["GET", "POST"])
def maintenance_new():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        if request.method == "POST":

            maintenance_data, error = get_maintenance_form_data()

            if error:
                flash(error, "danger")

            else:

                cursor.execute("""
                    SELECT id
                    FROM vehicles
                    WHERE id = %s
                """, (maintenance_data["vehicle_id"],))

                vehicle = cursor.fetchone()

                if not vehicle:

                    flash("Selected vehicle was not found.", "danger")

                else:

                    cursor.execute("""
                        INSERT INTO maintenance_records (
                            vehicle_id,
                            maintenance_type,
                            description,
                            service_provider,
                            maintenance_date,
                            next_service_date,
                            odometer_reading,
                            parts_cost,
                            labour_cost,
                            total_cost,
                            maintenance_status,
                            notes
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s
                        )
                    """, (
                        maintenance_data["vehicle_id"],
                        maintenance_data["maintenance_type"],
                        maintenance_data["description"],
                        maintenance_data["service_provider"],
                        maintenance_data["maintenance_date"],
                        maintenance_data["next_service_date"],
                        maintenance_data["odometer_reading"],
                        maintenance_data["parts_cost"],
                        maintenance_data["labour_cost"],
                        maintenance_data["total_cost"],
                        maintenance_data["maintenance_status"],
                        maintenance_data["notes"]
                    ))

                    maintenance_id = cursor.lastrowid

                    connection.commit()

                    flash(
                        "Maintenance record registered successfully.",
                        "success"
                    )

                    return redirect(
                        url_for(
                            "maintenance_profile",
                            maintenance_id=maintenance_id
                        )
                    )

        vehicles = get_maintenance_form_options(cursor)

        return render_template(
            "maintenance_form.html",
            vehicles=vehicles,
            maintenance_record=None,
            form_title="Register Maintenance",
            today=date.today()
        )

    except Exception as e:

        connection.rollback()

        print("Maintenance registration error:", e)

        flash(
            "Unable to register maintenance record.",
            "danger"
        )

        return redirect(url_for("maintenance"))

    finally:

        cursor.close()
        connection.close()

# =====================================================
# MAINTENANCE MANAGEMENT - VIEW MAINTENANCE RECORD
# =====================================================

@app.route("/maintenance/<int:maintenance_id>")
def maintenance_profile(maintenance_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                m.*,
                v.registration_number,
                v.make,
                v.model,
                v.vehicle_type,
                v.current_mileage,
                v.fuel_type

            FROM maintenance_records AS m

            LEFT JOIN vehicles AS v
                ON m.vehicle_id = v.id

            WHERE m.id = %s
        """, (maintenance_id,))

        maintenance_record = cursor.fetchone()

        if not maintenance_record:

            flash(
                "Maintenance record was not found.",
                "warning"
            )

            return redirect(url_for("maintenance"))

        return render_template(
            "maintenance_profile.html",
            maintenance_record=maintenance_record
        )

    except Exception as e:

        print("Maintenance profile error:", e)

        return "Unable to load maintenance record.", 500

    finally:

        cursor.close()
        connection.close()
# =====================================================
# MAINTENANCE MANAGEMENT - EDIT MAINTENANCE RECORD
# =====================================================

@app.route(
    "/maintenance/<int:maintenance_id>/edit",
    methods=["GET", "POST"]
)
def maintenance_edit(maintenance_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM maintenance_records
            WHERE id = %s
        """, (maintenance_id,))

        maintenance_record = cursor.fetchone()

        if not maintenance_record:

            flash(
                "Maintenance record was not found.",
                "warning"
            )

            return redirect(url_for("maintenance"))

        if request.method == "POST":

            maintenance_data, error = get_maintenance_form_data()

            if error:

                flash(error, "danger")

            else:

                cursor.execute("""
                    SELECT id
                    FROM vehicles
                    WHERE id = %s
                """, (maintenance_data["vehicle_id"],))

                vehicle = cursor.fetchone()

                if not vehicle:

                    flash(
                        "Selected vehicle was not found.",
                        "danger"
                    )

                else:

                    cursor.execute("""
                        UPDATE maintenance_records
                        SET
                            vehicle_id = %s,
                            maintenance_type = %s,
                            description = %s,
                            service_provider = %s,
                            maintenance_date = %s,
                            next_service_date = %s,
                            odometer_reading = %s,
                            parts_cost = %s,
                            labour_cost = %s,
                            total_cost = %s,
                            maintenance_status = %s,
                            notes = %s
                        WHERE id = %s
                    """, (
                        maintenance_data["vehicle_id"],
                        maintenance_data["maintenance_type"],
                        maintenance_data["description"],
                        maintenance_data["service_provider"],
                        maintenance_data["maintenance_date"],
                        maintenance_data["next_service_date"],
                        maintenance_data["odometer_reading"],
                        maintenance_data["parts_cost"],
                        maintenance_data["labour_cost"],
                        maintenance_data["total_cost"],
                        maintenance_data["maintenance_status"],
                        maintenance_data["notes"],
                        maintenance_id
                    ))

                    connection.commit()

                    flash(
                        "Maintenance record updated successfully.",
                        "success"
                    )

                    return redirect(
                        url_for(
                            "maintenance_profile",
                            maintenance_id=maintenance_id
                        )
                    )

        vehicles = get_maintenance_form_options(cursor)

        return render_template(
            "maintenance_form.html",
            vehicles=vehicles,
            maintenance_record=maintenance_record,
            form_title="Edit Maintenance Record",
            today=date.today()
        )

    except Exception as e:

        connection.rollback()

        print("Maintenance editing error:", e)

        flash(
            "Unable to update maintenance record.",
            "danger"
        )

        return redirect(url_for("maintenance"))

    finally:

        cursor.close()
        connection.close()


# =====================================================
# MAINTENANCE MANAGEMENT - DELETE MAINTENANCE RECORD
# =====================================================

@app.route(
    "/maintenance/<int:maintenance_id>/delete",
    methods=["POST"]
)
def maintenance_delete(maintenance_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:

        flash(
            "Database connection unavailable.",
            "danger"
        )

        return redirect(url_for("maintenance"))

    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT id
            FROM maintenance_records
            WHERE id = %s
        """, (maintenance_id,))

        maintenance_record = cursor.fetchone()

        if not maintenance_record:

            flash(
                "Maintenance record was not found.",
                "warning"
            )

        else:

            cursor.execute("""
                DELETE FROM maintenance_records
                WHERE id = %s
            """, (maintenance_id,))

            connection.commit()

            flash(
                "Maintenance record deleted successfully.",
                "success"
            )

    except Exception as e:

        connection.rollback()

        print("Maintenance deletion error:", e)

        flash(
            "Unable to delete maintenance record.",
            "danger"
        )

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for("maintenance"))

# =====================================================
# CUSTOMER MANAGEMENT - FORM DATA
# =====================================================

def get_customer_form_data():

    customer_type = request.form.get(
        "customer_type", "Individual"
    ).strip()

    customer_name = request.form.get(
        "customer_name", ""
    ).strip()

    company_name = request.form.get(
        "company_name", ""
    ).strip()

    contact_person = request.form.get(
        "contact_person", ""
    ).strip()

    phone = request.form.get(
        "phone", ""
    ).strip()

    alternative_phone = request.form.get(
        "alternative_phone", ""
    ).strip()

    email = request.form.get(
        "email", ""
    ).strip().lower()

    address = request.form.get(
        "address", ""
    ).strip()

    city = request.form.get(
        "city", ""
    ).strip()

    county = request.form.get(
        "county", ""
    ).strip()

    tax_pin = request.form.get(
        "tax_pin", ""
    ).strip()

    customer_status = request.form.get(
        "customer_status", "Active"
    ).strip()

    notes = request.form.get(
        "notes", ""
    ).strip()

    if not customer_name:
        return None, "Customer name is required."

    if not phone:
        return None, "Customer phone number is required."

    if customer_type not in ["Individual", "Business"]:
        return None, "Invalid customer type."

    if customer_status not in ["Active", "Inactive"]:
        return None, "Invalid customer status."

    if customer_type == "Business" and not company_name:
        company_name = customer_name

    customer_data = {
        "customer_type": customer_type,
        "customer_name": customer_name,
        "company_name": company_name or None,
        "contact_person": contact_person or None,
        "phone": phone,
        "alternative_phone": alternative_phone or None,
        "email": email or None,
        "address": address or None,
        "city": city or None,
        "county": county or None,
        "tax_pin": tax_pin or None,
        "customer_status": customer_status,
        "notes": notes or None
    }

    return customer_data, None


# =====================================================
# CUSTOMER MANAGEMENT - CUSTOMER DIRECTORY
# =====================================================

@app.route("/customers")
def customers():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        search = request.args.get("search", "").strip()

        status_filter = request.args.get("status", "").strip()

        query = """
            SELECT *
            FROM customers
            WHERE 1=1
        """

        params = []

        if search:

            query += """
                AND (
                    customer_code LIKE %s
                    OR customer_name LIKE %s
                    OR company_name LIKE %s
                    OR contact_person LIKE %s
                    OR phone LIKE %s
                    OR email LIKE %s
                )
            """

            search_value = f"%{search}%"

            params.extend([
                search_value,
                search_value,
                search_value,
                search_value,
                search_value,
                search_value
            ])

        if status_filter in ["Active", "Inactive"]:

            query += " AND customer_status = %s"

            params.append(status_filter)

        query += " ORDER BY created_at DESC"

        cursor.execute(query, tuple(params))

        customer_records = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_customers,

                SUM(
                    CASE
                        WHEN customer_status = 'Active'
                        THEN 1 ELSE 0
                    END
                ) AS active_customers,

                SUM(
                    CASE
                        WHEN customer_status = 'Inactive'
                        THEN 1 ELSE 0
                    END
                ) AS inactive_customers,

                SUM(
                    CASE
                        WHEN customer_type = 'Business'
                        THEN 1 ELSE 0
                    END
                ) AS business_customers

            FROM customers
        """)

        stats = cursor.fetchone()

        return render_template(
            "customers.html",
            customer_records=customer_records,
            stats=stats,
            search=search,
            status_filter=status_filter
        )

    except Exception as e:

        print("Customer directory error:", e)

        flash("Unable to load customer records.", "danger")

        return redirect(url_for("dashboard"))

    finally:

        cursor.close()
        connection.close()


# =====================================================
# CUSTOMER MANAGEMENT - REGISTER CUSTOMER
# =====================================================

@app.route("/customers/new", methods=["GET", "POST"])
def customer_new():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        if request.method == "POST":

            customer_data, error = get_customer_form_data()

            if error:

                flash(error, "danger")

            else:

                customer_code = (
                    f"CUS-{date.today().strftime('%Y%m%d')}-"
                    f"{uuid4().hex[:8].upper()}"
                )

                cursor.execute("""
                    INSERT INTO customers (
                        customer_code,
                        customer_type,
                        customer_name,
                        company_name,
                        contact_person,
                        phone,
                        alternative_phone,
                        email,
                        address,
                        city,
                        county,
                        tax_pin,
                        customer_status,
                        notes
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s
                    )
                """, (
                    customer_code,
                    customer_data["customer_type"],
                    customer_data["customer_name"],
                    customer_data["company_name"],
                    customer_data["contact_person"],
                    customer_data["phone"],
                    customer_data["alternative_phone"],
                    customer_data["email"],
                    customer_data["address"],
                    customer_data["city"],
                    customer_data["county"],
                    customer_data["tax_pin"],
                    customer_data["customer_status"],
                    customer_data["notes"]
                ))

                customer_id = cursor.lastrowid

                connection.commit()

                flash(
                    "Customer registered successfully.",
                    "success"
                )

                return redirect(
                    url_for(
                        "customer_profile",
                        customer_id=customer_id
                    )
                )

        return render_template(
            "customer_form.html",
            customer_record=None,
            form_title="Register Customer"
        )

    except Exception as e:

        connection.rollback()

        print("Customer registration error:", e)

        flash(
            "Unable to register customer.",
            "danger"
        )

        return redirect(url_for("customers"))

    finally:

        cursor.close()
        connection.close()

        # =====================================================
# CUSTOMER MANAGEMENT - CUSTOMER PROFILE
# =====================================================

@app.route("/customers/<int:customer_id>")
def customer_profile(customer_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM customers
            WHERE id = %s
        """, (customer_id,))

        customer_record = cursor.fetchone()

        if not customer_record:

            flash("Customer record was not found.", "warning")

            return redirect(url_for("customers"))

        return render_template(
            "customer_profile.html",
            customer_record=customer_record
        )

    except Exception as e:

        print("Customer profile error:", e)

        flash("Unable to load customer profile.", "danger")

        return redirect(url_for("customers"))

    finally:

        cursor.close()
        connection.close()
        # =====================================================
# CUSTOMER MANAGEMENT - EDIT CUSTOMER
# =====================================================

@app.route(
    "/customers/<int:customer_id>/edit",
    methods=["GET", "POST"]
)
def customer_edit(customer_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM customers
            WHERE id = %s
        """, (customer_id,))

        customer_record = cursor.fetchone()

        if not customer_record:

            flash("Customer record was not found.", "warning")

            return redirect(url_for("customers"))

        if request.method == "POST":

            customer_data, error = get_customer_form_data()

            if error:

                flash(error, "danger")

            else:

                cursor.execute("""
                    UPDATE customers
                    SET
                        customer_type = %s,
                        customer_name = %s,
                        company_name = %s,
                        contact_person = %s,
                        phone = %s,
                        alternative_phone = %s,
                        email = %s,
                        address = %s,
                        city = %s,
                        county = %s,
                        tax_pin = %s,
                        customer_status = %s,
                        notes = %s
                    WHERE id = %s
                """, (
                    customer_data["customer_type"],
                    customer_data["customer_name"],
                    customer_data["company_name"],
                    customer_data["contact_person"],
                    customer_data["phone"],
                    customer_data["alternative_phone"],
                    customer_data["email"],
                    customer_data["address"],
                    customer_data["city"],
                    customer_data["county"],
                    customer_data["tax_pin"],
                    customer_data["customer_status"],
                    customer_data["notes"],
                    customer_id
                ))

                connection.commit()

                flash(
                    "Customer information updated successfully.",
                    "success"
                )

                return redirect(
                    url_for(
                        "customer_profile",
                        customer_id=customer_id
                    )
                )

        return render_template(
            "customer_form.html",
            customer_record=customer_record,
            form_title="Edit Customer"
        )

    except Exception as e:

        connection.rollback()

        print("Customer editing error:", e)

        flash(
            "Unable to update customer information.",
            "danger"
        )

        return redirect(url_for("customers"))

    finally:

        cursor.close()
        connection.close()

        # =====================================================
# CUSTOMER MANAGEMENT - DELETE CUSTOMER
# =====================================================

@app.route(
    "/customers/<int:customer_id>/delete",
    methods=["POST"]
)
def customer_delete(customer_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        flash("Database connection unavailable.", "danger")
        return redirect(url_for("customers"))

    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT id
            FROM customers
            WHERE id = %s
        """, (customer_id,))

        customer_record = cursor.fetchone()

        if not customer_record:

            flash("Customer record was not found.", "warning")

        else:

            cursor.execute("""
                DELETE FROM customers
                WHERE id = %s
            """, (customer_id,))

            connection.commit()

            flash(
                "Customer deleted successfully.",
                "success"
            )

    except Exception as e:

        connection.rollback()

        print("Customer deletion error:", e)

        flash(
            "Unable to delete customer. This customer may have related records.",
            "danger"
        )

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for("customers"))

# =====================================================
# INVOICING AND PAYMENTS - DASHBOARD
# =====================================================

@app.route("/invoicing")
def invoicing():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        # INVOICE STATISTICS

        cursor.execute("""
            SELECT
                COUNT(*) AS total_invoices,

                COALESCE(SUM(
                    CASE
                        WHEN invoice_status = 'Paid'
                        THEN 1 ELSE 0
                    END
                ), 0) AS paid_invoices,

                COALESCE(SUM(
                    CASE
                        WHEN amount_paid = 0
                        THEN 1 ELSE 0
                    END
                ), 0) AS unpaid_invoices,

                COALESCE(SUM(
                    CASE
                        WHEN amount_paid > 0
                        AND balance_due > 0
                        THEN 1 ELSE 0
                    END
                ), 0) AS partially_paid_invoices,

                COALESCE(SUM(balance_due), 0)
                AS outstanding_balance,

                COALESCE(SUM(total_amount), 0)
                AS total_invoiced,

                COALESCE(SUM(amount_paid), 0)
                AS total_collected

            FROM invoices
        """)

        stats = cursor.fetchone()

        # OVERDUE INVOICES

        cursor.execute("""
            SELECT COUNT(*) AS overdue_invoices
            FROM invoices
            WHERE balance_due > 0
            AND due_date < CURDATE()
        """)

        overdue_stats = cursor.fetchone()

        stats["overdue_invoices"] = (
            overdue_stats["overdue_invoices"]
        )

        # RECENT INVOICES

        cursor.execute("""
            SELECT
                invoices.*,
                customers.customer_name,
                customers.company_name

            FROM invoices

            INNER JOIN customers
                ON invoices.customer_id = customers.id

            ORDER BY invoices.created_at DESC

            LIMIT 10
        """)

        recent_invoices = cursor.fetchall()

        return render_template(
            "invoicing.html",
            stats=stats,
            recent_invoices=recent_invoices
        )

    except Exception as e:

        print("Invoicing dashboard error:", e)

        flash(
            "Unable to load invoicing dashboard.",
            "danger"
        )

        return redirect(url_for("dashboard"))

    finally:

        cursor.close()
        connection.close()

# =====================================================
# INVOICE MANAGEMENT - CREATE INVOICE
# =====================================================

@app.route("/invoices/new", methods=["GET", "POST"])
def invoice_new():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, customer_name, company_name
            FROM customers
            WHERE customer_status = 'Active'
            ORDER BY customer_name ASC
        """)

        customers_list = cursor.fetchall()

        if request.method == "POST":

            customer_id = request.form.get("customer_id")
            invoice_date = request.form.get("invoice_date")
            due_date = request.form.get("due_date")
            discount = Decimal(request.form.get("discount_amount", "0"))
            tax_rate = Decimal(request.form.get("tax_rate", "0"))
            notes = request.form.get("notes", "").strip()

            descriptions = request.form.getlist("item_description[]")
            quantities = request.form.getlist("quantity[]")
            prices = request.form.getlist("unit_price[]")

            if not customer_id or not invoice_date or not due_date:
                raise ValueError("Please complete all required invoice fields.")

            invoice_date = date.fromisoformat(invoice_date)
            due_date = date.fromisoformat(due_date)

            if due_date < invoice_date:
                raise ValueError("Due date cannot be before invoice date.")

            if discount < 0 or tax_rate < 0 or tax_rate > 100:
                raise ValueError("Invalid discount or tax rate.")

            cursor.execute("""
                SELECT id FROM customers
                WHERE id = %s
                AND customer_status = 'Active'
            """, (customer_id,))

            if not cursor.fetchone():
                raise ValueError("Please select a valid active customer.")

            if not descriptions:
                raise ValueError("Add at least one invoice item.")

            invoice_items = []
            subtotal = Decimal("0.00")

            for description, quantity, price in zip(
                descriptions, quantities, prices
            ):

                description = description.strip()

                if not description:
                    continue

                quantity = Decimal(quantity)
                price = Decimal(price)

                if quantity <= 0 or price < 0:
                    raise ValueError("Invalid item quantity or price.")

                item_total = (quantity * price).quantize(
                    Decimal("0.01")
                )

                subtotal += item_total

                invoice_items.append((
                    description,
                    quantity,
                    price,
                    item_total
                ))

            if not invoice_items:
                raise ValueError("Add at least one valid invoice item.")

            if discount > subtotal:
                raise ValueError("Discount cannot exceed subtotal.")

            taxable_amount = subtotal - discount

            tax_amount = (
                taxable_amount * tax_rate / Decimal("100")
            ).quantize(Decimal("0.01"))

            total_amount = taxable_amount + tax_amount

            invoice_number = (
                f"INV-{date.today().strftime('%Y%m%d')}-"
                f"{uuid4().hex[:8].upper()}"
            )

            cursor.execute("""
                INSERT INTO invoices (
                    invoice_number,
                    customer_id,
                    invoice_date,
                    due_date,
                    subtotal,
                    discount_amount,
                    tax_rate,
                    tax_amount,
                    total_amount,
                    amount_paid,
                    balance_due,
                    invoice_status,
                    notes
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, 0, %s, 'Unpaid', %s
                )
            """, (
                invoice_number,
                customer_id,
                invoice_date,
                due_date,
                subtotal,
                discount,
                tax_rate,
                tax_amount,
                total_amount,
                total_amount,
                notes or None
            ))

            invoice_id = cursor.lastrowid

            for item in invoice_items:

                cursor.execute("""
                    INSERT INTO invoice_items (
                        invoice_id,
                        item_description,
                        quantity,
                        unit_price,
                        total_price
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    invoice_id,
                    item[0],
                    item[1],
                    item[2],
                    item[3]
                ))

            connection.commit()

            flash("Invoice created successfully.", "success")

            return redirect(
                url_for("invoice_profile", invoice_id=invoice_id)
            )

        return render_template(
            "invoice_form.html",
            customers_list=customers_list,
            invoice_record=None
        )

    except (ValueError, InvalidOperation) as e:

        connection.rollback()
        flash(str(e), "danger")

        return redirect(url_for("invoice_new"))

    except Exception as e:

        connection.rollback()
        print("Invoice creation error:", e)

        flash("Unable to create invoice.", "danger")

        return redirect(url_for("invoicing"))

    finally:

        cursor.close()
        connection.close()

# =====================================================
# INVOICE MANAGEMENT - INVOICE PROFILE
# =====================================================

@app.route("/invoices/<int:invoice_id>")
def invoice_profile(invoice_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        # FETCH INVOICE AND CUSTOMER DETAILS

        cursor.execute("""
            SELECT
                invoices.*,
                customers.customer_code,
                customers.customer_name,
                customers.company_name,
                customers.contact_person,
                customers.phone,
                customers.email,
                customers.address,
                customers.city,
                customers.county,
                customers.tax_pin

            FROM invoices

            INNER JOIN customers
                ON invoices.customer_id = customers.id

            WHERE invoices.id = %s
        """, (invoice_id,))

        invoice_record = cursor.fetchone()

        if not invoice_record:

            flash("Invoice record was not found.", "warning")

            return redirect(url_for("invoicing"))

        # FETCH INVOICE ITEMS

        cursor.execute("""
            SELECT *
            FROM invoice_items
            WHERE invoice_id = %s
            ORDER BY id ASC
        """, (invoice_id,))

        invoice_items = cursor.fetchall()

        # FETCH PAYMENTS

        cursor.execute("""
            SELECT *
            FROM payments
            WHERE invoice_id = %s
            ORDER BY payment_date DESC, id DESC
        """, (invoice_id,))

        payment_records = cursor.fetchall()

        return render_template(
            "invoice_profile.html",
            invoice_record=invoice_record,
            invoice_items=invoice_items,
            payment_records=payment_records
        )

    except Exception as e:

        print("Invoice profile error:", e)

        flash("Unable to load invoice details.", "danger")

        return redirect(url_for("invoicing"))

    finally:

        cursor.close()
        connection.close()

# =====================================================
# INVOICE MANAGEMENT - INVOICE DIRECTORY
# =====================================================

@app.route("/invoices")
def invoice_list():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        search = request.args.get("search", "").strip()
        status_filter = request.args.get("status", "").strip()

        query = """
            SELECT
                invoices.*,
                customers.customer_name,
                customers.company_name

            FROM invoices

            INNER JOIN customers
                ON invoices.customer_id = customers.id

            WHERE 1=1
        """

        params = []

        if search:

            query += """
                AND (
                    invoices.invoice_number LIKE %s
                    OR customers.customer_name LIKE %s
                    OR customers.company_name LIKE %s
                )
            """

            value = f"%{search}%"

            params.extend([value, value, value])

        if status_filter in ["Paid", "Unpaid", "Partially Paid"]:

            query += " AND invoices.invoice_status = %s"

            params.append(status_filter)

        query += " ORDER BY invoices.created_at DESC"

        cursor.execute(query, tuple(params))

        invoice_records = cursor.fetchall()

        return render_template(
            "invoice_list.html",
            invoice_records=invoice_records,
            search=search,
            status_filter=status_filter
        )

    except Exception as e:

        print("Invoice directory error:", e)

        flash("Unable to load invoice records.", "danger")

        return redirect(url_for("invoicing"))

    finally:

        cursor.close()
        connection.close()

# =====================================================
# PAYMENTS - RECORD CUSTOMER PAYMENT
# =====================================================

@app.route("/invoices/<int:invoice_id>/payments/new", methods=["GET", "POST"])
def payment_new(invoice_id):

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                invoices.*,
                customers.customer_name,
                customers.company_name
            FROM invoices
            INNER JOIN customers
                ON invoices.customer_id = customers.id
            WHERE invoices.id = %s
        """, (invoice_id,))

        invoice = cursor.fetchone()

        if not invoice:
            flash("Invoice not found.", "danger")
            return redirect(url_for("invoice_list"))

        if request.method == "POST":

            payment_date = request.form.get("payment_date", "").strip()
            amount_input = request.form.get("amount", "").strip()
            payment_method = request.form.get("payment_method", "").strip()
            transaction_reference = request.form.get("transaction_reference", "").strip()
            received_from = request.form.get("received_from", "").strip()
            notes = request.form.get("notes", "").strip()

            allowed_methods = [
                "Cash",
                "M-Pesa",
                "Bank Transfer",
                "Cheque",
                "Card",
                "Other"
            ]

            if not payment_date or not amount_input or not payment_method:
                raise ValueError("Please complete all required payment fields.")

            if payment_method not in allowed_methods:
                raise ValueError("Invalid payment method selected.")

            payment_date = date.fromisoformat(payment_date)

            amount = Decimal(amount_input).quantize(Decimal("0.01"))

            balance_due = Decimal(str(invoice["balance_due"])).quantize(
                Decimal("0.01")
            )

            amount_paid = Decimal(str(invoice["amount_paid"])).quantize(
                Decimal("0.01")
            )

            if amount <= 0:
                raise ValueError("Payment amount must be greater than zero.")

            if amount > balance_due:
                raise ValueError("Payment cannot exceed the outstanding invoice balance.")

            new_amount_paid = amount_paid + amount
            new_balance = balance_due - amount

            if new_balance == 0:
                new_status = "Paid"
            elif new_amount_paid > 0:
                new_status = "Partially Paid"
            else:
                new_status = "Unpaid"

            payment_number = f"PAY-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"

            cursor.execute("""
                INSERT INTO payments (
                    payment_number,
                    invoice_id,
                    payment_date,
                    amount,
                    payment_method,
                    transaction_reference,
                    received_from,
                    notes,
                    recorded_by
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                payment_number,
                invoice_id,
                payment_date,
                amount,
                payment_method,
                transaction_reference or None,
                received_from or None,
                notes or None,
                session.get("user_id")
            ))

            cursor.execute("""
                UPDATE invoices
                SET
                    amount_paid = %s,
                    balance_due = %s,
                    invoice_status = %s
                WHERE id = %s
            """, (
                new_amount_paid,
                new_balance,
                new_status,
                invoice_id
            ))

            connection.commit()

            flash(
                f"Payment {payment_number} recorded successfully.",
                "success"
            )

            return redirect(
                url_for("invoice_profile", invoice_id=invoice_id)
            )

        return render_template(
            "payment_form.html",
            invoice=invoice,
            today=date.today()
        )

    except (ValueError, InvalidOperation) as e:

        connection.rollback()
        flash(str(e), "danger")

        return redirect(
            url_for("payment_new", invoice_id=invoice_id)
        )

    except Exception as e:

        connection.rollback()
        print("Payment recording error:", e)

        flash("Unable to record payment. Please try again.", "danger")

        return redirect(
            url_for("invoice_profile", invoice_id=invoice_id)
        )

    finally:

        cursor.close()
        connection.close()
# =====================================================
# PAYMENTS - PAYMENT DIRECTORY
# =====================================================

@app.route("/payments")
def payment_list():

    protection = login_required()

    if protection:
        return protection

    connection = get_db_connection()

    if not connection:
        return "Unable to connect to the database.", 500

    cursor = connection.cursor(dictionary=True)

    try:

        search = request.args.get("search", "").strip()
        method_filter = request.args.get("method", "").strip()

        query = """
            SELECT
                payments.*,
                invoices.invoice_number,
                customers.customer_name,
                customers.company_name

            FROM payments

            INNER JOIN invoices
                ON payments.invoice_id = invoices.id

            INNER JOIN customers
                ON invoices.customer_id = customers.id

            WHERE 1=1
        """

        params = []

        if search:

            query += """
                AND (
                    payments.payment_number LIKE %s
                    OR invoices.invoice_number LIKE %s
                    OR customers.customer_name LIKE %s
                    OR customers.company_name LIKE %s
                    OR payments.transaction_reference LIKE %s
                )
            """

            value = f"%{search}%"

            params.extend([value, value, value, value, value])

        if method_filter:

            query += " AND payments.payment_method = %s"

            params.append(method_filter)

        query += " ORDER BY payments.payment_date DESC, payments.id DESC"

        cursor.execute(query, tuple(params))

        payment_records = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_payments,
                COALESCE(SUM(amount), 0) AS total_collected
            FROM payments
        """)

        stats = cursor.fetchone()

        return render_template(
            "payment_list.html",
            payment_records=payment_records,
            stats=stats,
            search=search,
            method_filter=method_filter
        )

    except Exception as e:

        print("Payment directory error:", e)

        flash("Unable to load payment records.", "danger")

        return redirect(url_for("invoicing"))

    finally:

        cursor.close()
        connection.close()
# =====================================================
# REPORTS AND ANALYTICS
# =====================================================

@app.route("/reports")
def reports():

    return render_module_page(
        "Reports & Analytics",
        "Review logistics performance, fleet utilisation, operational costs and business reports.",
        "📊"
    )


# =====================================================
# EMPLOYEES AND ROLES
# =====================================================

@app.route("/employees")
def employees():

    return render_module_page(
        "Employees & Roles",
        "Manage employee accounts, system roles and access permissions.",
        "👤"
    )


# =====================================================
# NOTIFICATIONS
# =====================================================

@app.route("/notifications")
def notifications():

    return render_module_page(
        "Notifications",
        "View important operational alerts, reminders and system notifications.",
        "🔔"
    )


# =====================================================
# SETTINGS
# =====================================================

@app.route("/settings")
def settings():

    return render_module_page(
        "Settings",
        "Configure system preferences, operational settings and business information.",
        "⚙️"
    )


# =====================================================
# LOGOUT
# =====================================================

@app.route("/logout")
def logout():

    session.clear()

    flash("You have successfully logged out.", "success")

    return redirect(url_for("index"))


# =====================================================
# APPLICATION STARTUP
# =====================================================

if __name__ == "__main__":

    if initialize_database():
        app.run(debug=True)

    else:
        print("Application startup stopped: database initialization failed.")