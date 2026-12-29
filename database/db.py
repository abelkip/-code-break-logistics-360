
import os
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv

load_dotenv()


def get_db_connection():
    try:
        connection = mysql.connector.connect(
            host=os.getenv("DB_HOST", "127.0.0.1"),
            port=int(os.getenv("DB_PORT", 3307)),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            database=os.getenv("DB_NAME")
        )
        return connection

    except Error as e:
        print(f"Database connection error: {e}")
        return None


def initialize_database():

    connection = get_db_connection()

    if connection is None:
        print("Unable to initialize database.")
        return False

    cursor = None

    try:
        cursor = connection.cursor()

        # ==========================================
        # ROLES
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS roles (
                id INT AUTO_INCREMENT PRIMARY KEY,
                role_name VARCHAR(100) NOT NULL UNIQUE,
                description VARCHAR(255),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # USERS
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                full_name VARCHAR(150) NOT NULL,
                email VARCHAR(150) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role_id INT NOT NULL,
                is_active BOOLEAN DEFAULT TRUE,
                last_login DATETIME NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (role_id) REFERENCES roles(id)
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # VEHICLES
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vehicles (
                id INT AUTO_INCREMENT PRIMARY KEY,
                registration_number VARCHAR(30) NOT NULL UNIQUE,
                make VARCHAR(100) NOT NULL,
                model VARCHAR(100) NOT NULL,
                vehicle_type VARCHAR(100) NOT NULL,
                manufacturing_year YEAR NULL,
                capacity_kg DECIMAL(12,2) DEFAULT 0,
                fuel_type VARCHAR(50) NOT NULL,
                current_mileage DECIMAL(12,2) DEFAULT 0,
                operational_status VARCHAR(50) DEFAULT 'Available',
                insurance_expiry DATE NULL,
                inspection_expiry DATE NULL,
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # DRIVERS
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS drivers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                driver_code VARCHAR(30) NOT NULL UNIQUE,
                full_name VARCHAR(150) NOT NULL,
                phone VARCHAR(30) NOT NULL,
                email VARCHAR(150) NULL UNIQUE,
                national_id VARCHAR(30) NULL UNIQUE,
                address VARCHAR(255) NULL,
                license_number VARCHAR(80) NOT NULL UNIQUE,
                license_class VARCHAR(50) NOT NULL,
                license_expiry DATE NOT NULL,
                hire_date DATE NULL,
                employment_status VARCHAR(30) NOT NULL DEFAULT 'Active',
                availability_status VARCHAR(30) NOT NULL DEFAULT 'Available',
                emergency_contact_name VARCHAR(150) NULL,
                emergency_contact_phone VARCHAR(30) NULL,
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_driver_name (full_name),
                INDEX idx_driver_employment_status (employment_status),
                INDEX idx_driver_availability (availability_status),
                INDEX idx_driver_license_expiry (license_expiry)
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # DEFAULT ROLES
        # ==========================================

        default_roles = [
            ("System Administrator", "Full system administration access"),
            ("Operations Manager", "Manages logistics operations"),
            ("Fleet Manager", "Manages vehicles and fleet activities"),
            ("Driver", "Manages assigned trips and deliveries"),
            ("Finance Officer", "Manages invoices and payments"),
            ("General Employee", "Standard employee access")
        ]

        cursor.executemany("""
            INSERT IGNORE INTO roles (role_name, description)
            VALUES (%s, %s)
        """, default_roles)

        # ==========================================
        # CUSTOMER MANAGEMENT
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                customer_code VARCHAR(40) NOT NULL UNIQUE,
                customer_type VARCHAR(30) NOT NULL DEFAULT 'Individual',
                customer_name VARCHAR(150) NOT NULL,
                company_name VARCHAR(150) NULL,
                contact_person VARCHAR(150) NULL,
                phone VARCHAR(30) NOT NULL,
                alternative_phone VARCHAR(30) NULL,
                email VARCHAR(150) NULL,
                address VARCHAR(255) NULL,
                city VARCHAR(100) NULL,
                county VARCHAR(100) NULL,
                tax_pin VARCHAR(50) NULL,
                customer_status VARCHAR(30) NOT NULL DEFAULT 'Active',
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_customer_name (customer_name),
                INDEX idx_customer_phone (phone),
                INDEX idx_customer_email (email),
                INDEX idx_customer_type (customer_type),
                INDEX idx_customer_status (customer_status)
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # INVOICING MANAGEMENT
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS invoices (
                id INT AUTO_INCREMENT PRIMARY KEY,
                invoice_number VARCHAR(50) NOT NULL UNIQUE,
                customer_id INT NOT NULL,
                invoice_date DATE NOT NULL,
                due_date DATE NOT NULL,
                subtotal DECIMAL(14,2) NOT NULL DEFAULT 0,
                discount_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
                tax_rate DECIMAL(6,2) NOT NULL DEFAULT 0,
                tax_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
                total_amount DECIMAL(14,2) NOT NULL DEFAULT 0,
                amount_paid DECIMAL(14,2) NOT NULL DEFAULT 0,
                balance_due DECIMAL(14,2) NOT NULL DEFAULT 0,
                invoice_status VARCHAR(30) NOT NULL DEFAULT 'Unpaid',
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,

                INDEX idx_invoice_customer (customer_id),
                INDEX idx_invoice_date (invoice_date),
                INDEX idx_invoice_due_date (due_date),
                INDEX idx_invoice_status (invoice_status),

                CONSTRAINT fk_invoice_customer
                    FOREIGN KEY (customer_id)
                    REFERENCES customers(id)
                    ON DELETE RESTRICT
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # INVOICE ITEMS
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS invoice_items (
                id INT AUTO_INCREMENT PRIMARY KEY,
                invoice_id INT NOT NULL,
                item_description VARCHAR(255) NOT NULL,
                quantity DECIMAL(12,2) NOT NULL DEFAULT 1,
                unit_price DECIMAL(14,2) NOT NULL DEFAULT 0,
                total_price DECIMAL(14,2) NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                INDEX idx_invoice_item_invoice (invoice_id),

                CONSTRAINT fk_invoice_item_invoice
                    FOREIGN KEY (invoice_id)
                    REFERENCES invoices(id)
                    ON DELETE CASCADE
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # PAYMENTS MANAGEMENT
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id INT AUTO_INCREMENT PRIMARY KEY,
                payment_number VARCHAR(50) NOT NULL UNIQUE,
                invoice_id INT NOT NULL,
                payment_date DATE NOT NULL,
                amount DECIMAL(14,2) NOT NULL,
                payment_method VARCHAR(50) NOT NULL,
                transaction_reference VARCHAR(150) NULL,
                received_from VARCHAR(150) NULL,
                notes TEXT NULL,
                recorded_by INT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,

                INDEX idx_payment_invoice (invoice_id),
                INDEX idx_payment_date (payment_date),
                INDEX idx_payment_method (payment_method),
                INDEX idx_payment_reference (transaction_reference),

                CONSTRAINT fk_payment_invoice
                    FOREIGN KEY (invoice_id)
                    REFERENCES invoices(id)
                    ON DELETE RESTRICT,

                CONSTRAINT fk_payment_user
                    FOREIGN KEY (recorded_by)
                    REFERENCES users(id)
                    ON DELETE SET NULL
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # FUEL MANAGEMENT
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fuel_records (
                id INT AUTO_INCREMENT PRIMARY KEY,
                vehicle_id INT NOT NULL,
                driver_id INT NULL,
                fuel_station VARCHAR(150) NOT NULL,
                fuel_type VARCHAR(50) NOT NULL,
                litres DECIMAL(12,2) NOT NULL,
                cost_per_litre DECIMAL(12,2) NOT NULL,
                total_cost DECIMAL(12,2) NOT NULL,
                odometer_reading DECIMAL(12,2) NOT NULL,
                fuel_date DATE NOT NULL,
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,

                INDEX idx_fuel_vehicle (vehicle_id),
                INDEX idx_fuel_driver (driver_id),
                INDEX idx_fuel_date (fuel_date),

                CONSTRAINT fk_fuel_vehicle
                    FOREIGN KEY (vehicle_id)
                    REFERENCES vehicles(id)
                    ON DELETE RESTRICT,

                CONSTRAINT fk_fuel_driver
                    FOREIGN KEY (driver_id)
                    REFERENCES drivers(id)
                    ON DELETE SET NULL
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # MAINTENANCE MANAGEMENT
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS maintenance_records (
                id INT AUTO_INCREMENT PRIMARY KEY,
                vehicle_id INT NOT NULL,
                maintenance_type VARCHAR(80) NOT NULL,
                description TEXT NOT NULL,
                service_provider VARCHAR(150) NULL,
                maintenance_date DATE NOT NULL,
                next_service_date DATE NULL,
                odometer_reading DECIMAL(12,2) NOT NULL DEFAULT 0,
                parts_cost DECIMAL(12,2) NOT NULL DEFAULT 0,
                labour_cost DECIMAL(12,2) NOT NULL DEFAULT 0,
                total_cost DECIMAL(12,2) NOT NULL DEFAULT 0,
                maintenance_status VARCHAR(50) NOT NULL DEFAULT 'Completed',
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,

                INDEX idx_maintenance_vehicle (vehicle_id),
                INDEX idx_maintenance_date (maintenance_date),
                INDEX idx_maintenance_status (maintenance_status),

                CONSTRAINT fk_maintenance_vehicle
                    FOREIGN KEY (vehicle_id)
                    REFERENCES vehicles(id)
                    ON DELETE RESTRICT
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # SHIPMENTS
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shipments (
                id INT AUTO_INCREMENT PRIMARY KEY,
                shipment_number VARCHAR(50) NOT NULL UNIQUE,
                customer_name VARCHAR(150) NOT NULL,
                customer_phone VARCHAR(30) NULL,
                customer_email VARCHAR(150) NULL,
                pickup_location VARCHAR(255) NOT NULL,
                delivery_address VARCHAR(255) NOT NULL,
                cargo_description TEXT NOT NULL,
                quantity DECIMAL(12,2) DEFAULT 1,
                quantity_unit VARCHAR(30) DEFAULT 'Units',
                weight_kg DECIMAL(12,2) DEFAULT 0,
                shipment_date DATE NOT NULL,
                expected_delivery_date DATE NULL,
                trip_id INT NULL,
                shipment_status VARCHAR(50) NOT NULL DEFAULT 'Pending',
                delivered_at DATETIME NULL,
                received_by VARCHAR(150) NULL,
                receiver_contact VARCHAR(30) NULL,
                delivery_notes TEXT NULL,
                proof_of_delivery_path VARCHAR(255) NULL,
                notes TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,

                INDEX idx_shipment_customer (customer_name),
                INDEX idx_shipment_status (shipment_status),
                INDEX idx_shipment_date (shipment_date),
                INDEX idx_shipment_trip (trip_id),

                CONSTRAINT fk_shipment_trip
                    FOREIGN KEY (trip_id)
                    REFERENCES trips(id)
                    ON DELETE SET NULL
            ) ENGINE=InnoDB
        """)

        # ==========================================
        # SHIPMENT DELIVERY HISTORY
        # ==========================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shipment_delivery_history (
                id INT AUTO_INCREMENT PRIMARY KEY,
                shipment_id INT NOT NULL,
                previous_status VARCHAR(50) NULL,
                new_status VARCHAR(50) NOT NULL,
                location VARCHAR(255) NULL,
                event_notes TEXT NULL,
                recorded_by INT NULL,
                event_date DATETIME DEFAULT CURRENT_TIMESTAMP,

                INDEX idx_delivery_history_shipment (shipment_id),
                INDEX idx_delivery_history_date (event_date),

                CONSTRAINT fk_delivery_history_shipment
                    FOREIGN KEY (shipment_id)
                    REFERENCES shipments(id)
                    ON DELETE CASCADE,

                CONSTRAINT fk_delivery_history_user
                    FOREIGN KEY (recorded_by)
                    REFERENCES users(id)
                    ON DELETE SET NULL
            ) ENGINE=InnoDB
        """)

        connection.commit()

        print("Database tables initialized successfully.")
        return True

    except Error as e:
        connection.rollback()
        print(f"Database initialization error: {e}")
        return False

    finally:
        if cursor:
            cursor.close()

        connection.close()
