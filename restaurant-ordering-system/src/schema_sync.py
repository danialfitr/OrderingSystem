"""Automatic idempotent database creation and schema migration on startup."""

import logging
import re
import threading

import mysql.connector
from mysql.connector import errorcode

from .auth import hash_password
from .config import DB_CONFIG

logger = logging.getLogger(__name__)

_sync_lock = threading.Lock()
_schema_synced = False

_DB_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")

TABLE_DEFINITIONS = (
    """
    CREATE TABLE IF NOT EXISTS categories (
      category_id INT NOT NULL AUTO_INCREMENT,
      name VARCHAR(50) NOT NULL,
      PRIMARY KEY (category_id),
      UNIQUE KEY uq_categories_name (name)
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS menu_items (
      item_id INT NOT NULL AUTO_INCREMENT,
      category_id INT NOT NULL,
      name VARCHAR(100) NOT NULL,
      price DECIMAL(8,2) NOT NULL,
      is_available TINYINT(1) NOT NULL DEFAULT 1,
      PRIMARY KEY (item_id),
      KEY idx_menu_items_category (category_id),
      CONSTRAINT fk_menu_items_category
        FOREIGN KEY (category_id) REFERENCES categories (category_id)
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS restaurant_tables (
      table_id INT NOT NULL AUTO_INCREMENT,
      table_number INT NOT NULL,
      qr_token VARCHAR(64) NOT NULL,
      status ENUM('Available','Occupied') NOT NULL DEFAULT 'Available',
      PRIMARY KEY (table_id),
      UNIQUE KEY uq_restaurant_tables_number (table_number),
      UNIQUE KEY uq_restaurant_tables_qr_token (qr_token)
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS orders (
      order_id INT NOT NULL AUTO_INCREMENT,
      table_id INT NOT NULL,
      device_token VARCHAR(64) NULL,
      status ENUM('Pending','Preparing','Served','Paid','Cancelled')
        NOT NULL DEFAULT 'Pending',
      subtotal DECIMAL(10,2) NOT NULL,
      discount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
      tax DECIMAL(10,2) NOT NULL,
      total DECIMAL(10,2) NOT NULL,
      cash_paid DECIMAL(10,2) NULL,
      change_given DECIMAL(10,2) NULL,
      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      paid_at DATETIME NULL,
      PRIMARY KEY (order_id),
      KEY idx_orders_table_status (table_id, status),
      KEY idx_orders_table_device_status (table_id, device_token, status),
      CONSTRAINT fk_orders_table
        FOREIGN KEY (table_id) REFERENCES restaurant_tables (table_id)
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS order_items (
      order_item_id INT NOT NULL AUTO_INCREMENT,
      order_id INT NOT NULL,
      item_id INT NOT NULL,
      quantity INT NOT NULL,
      unit_price DECIMAL(8,2) NOT NULL,
      line_total DECIMAL(10,2) NOT NULL,
      note VARCHAR(200) NULL,
      temperature ENUM('Hot','Cold') NULL,
      PRIMARY KEY (order_item_id),
      KEY idx_order_items_order (order_id),
      KEY idx_order_items_item (item_id),
      CONSTRAINT fk_order_items_order
        FOREIGN KEY (order_id) REFERENCES orders (order_id),
      CONSTRAINT fk_order_items_menu_item
        FOREIGN KEY (item_id) REFERENCES menu_items (item_id)
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
      user_id INT NOT NULL AUTO_INCREMENT,
      username VARCHAR(50) NOT NULL,
      password_hash CHAR(64) NOT NULL,
      role ENUM('cashier','manager','kitchen') NOT NULL,
      PRIMARY KEY (user_id),
      UNIQUE KEY uq_users_username (username)
    ) ENGINE=InnoDB
    """,
)

SEED_CATEGORIES = (
    (1, "Food"),
    (2, "Drinks"),
    (3, "Dessert"),
)

SEED_MENU_ITEMS = (
    (1, 1, "Nasi Lemak", "8.50", 1),
    (2, 1, "Mee Goreng", "7.50", 1),
    (3, 1, "Chicken Rice", "9.00", 1),
    (4, 1, "Satay 10 Pieces", "12.00", 1),
    (5, 1, "Nasi Ayam Penyet", "11.50", 1),
    (6, 1, "Laksa", "9.50", 1),
    (7, 2, "Teh Tarik", "3.50", 1),
    (8, 2, "Milo Ais", "4.50", 1),
    (9, 2, "Kopi O", "3.00", 1),
    (10, 2, "Sirap Bandung", "4.00", 1),
    (11, 2, "Air Mineral", "2.00", 1),
    (12, 3, "Cendol", "5.50", 1),
    (13, 3, "ABC", "6.50", 1),
    (14, 3, "Kuih Seri Muka", "3.00", 1),
    (15, 3, "Roti Bakar", "4.50", 1),
)

SEED_TABLES = (
    (1, 1, "tbl-01-9f4a2c8e", "Available"),
    (2, 2, "tbl-02-3d7b1e5a", "Available"),
    (3, 3, "tbl-03-6c2f9a1d", "Available"),
    (4, 4, "tbl-04-8e5a3b7c", "Available"),
    (5, 5, "tbl-05-1a9d4f2e", "Available"),
    (6, 6, "tbl-06-5b8c2e9a", "Available"),
    (7, 7, "tbl-07-4f1e7a3c", "Available"),
    (8, 8, "tbl-08-2d6b9c4f", "Available"),
    (9, 9, "tbl-09-7a3c5e1b", "Available"),
    (10, 10, "tbl-10-0e8f4b6d", "Available"),
)

DEFAULT_STAFF_PASSWORD = "password123"


def _open_or_create_database():
    """Connect to the configured DB, creating it first if missing (e.g. fresh XAMPP)."""
    db_name = DB_CONFIG["database"]
    if not _DB_NAME_RE.match(db_name):
        raise ValueError("Database name must contain only letters, numbers, and underscores.")
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except mysql.connector.Error as err:
        if err.errno != errorcode.ER_BAD_DB_ERROR:
            raise
        server_config = {k: v for k, v in DB_CONFIG.items() if k != "database"}
        connection = mysql.connector.connect(**server_config)
        cursor = connection.cursor()
        try:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cursor.execute(f"USE `{db_name}`")
        finally:
            cursor.close()
        return connection


def _get_table_columns(cursor, db_name, table_name):
    """Return {column_name: column_type} from information_schema."""
    cursor.execute(
        "SELECT COLUMN_NAME, COLUMN_TYPE FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s",
        (db_name, table_name),
    )
    return {row[0].lower(): row[1] for row in cursor.fetchall()}


def _has_index(cursor, db_name, table_name, index_name):
    """Return True if an index exists on table_name."""
    cursor.execute(
        "SELECT 1 FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s LIMIT 1",
        (db_name, table_name, index_name),
    )
    return cursor.fetchone() is not None


def sync_database_schema():
    """Create missing tables/columns/indexes and sync baseline seed records."""
    db_name = DB_CONFIG["database"]
    connection = _open_or_create_database()
    cursor = connection.cursor()
    try:
        for ddl in TABLE_DEFINITIONS:
            cursor.execute(ddl)

        orders_cols = _get_table_columns(cursor, db_name, "orders")
        if "device_token" not in orders_cols:
            cursor.execute(
                "ALTER TABLE orders ADD COLUMN device_token VARCHAR(64) NULL AFTER table_id"
            )
        if not _has_index(cursor, db_name, "orders", "idx_orders_table_device_status"):
            cursor.execute(
                "ALTER TABLE orders ADD KEY idx_orders_table_device_status "
                "(table_id, device_token, status)"
            )

        order_items_cols = _get_table_columns(cursor, db_name, "order_items")
        if "note" not in order_items_cols:
            cursor.execute(
                "ALTER TABLE order_items ADD COLUMN note VARCHAR(200) NULL AFTER line_total"
            )
        if "temperature" not in order_items_cols:
            cursor.execute(
                "ALTER TABLE order_items ADD COLUMN temperature ENUM('Hot','Cold') NULL AFTER note"
            )

        users_cols = _get_table_columns(cursor, db_name, "users")
        role_type = (users_cols.get("role") or "").lower()
        if "kitchen" not in role_type:
            cursor.execute(
                "ALTER TABLE users MODIFY COLUMN role ENUM('cashier','manager','kitchen') NOT NULL"
            )

        cursor.executemany(
            "INSERT INTO categories (category_id, name) VALUES (%s, %s) "
            "ON DUPLICATE KEY UPDATE category_id = category_id",
            SEED_CATEGORIES,
        )
        cursor.executemany(
            "INSERT INTO menu_items (item_id, category_id, name, price, is_available) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE item_id = menu_items.item_id",
            SEED_MENU_ITEMS,
        )
        cursor.executemany(
            "INSERT INTO restaurant_tables (table_id, table_number, qr_token, status) "
            "VALUES (%s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE qr_token = VALUES(qr_token)",
            SEED_TABLES,
        )

        pw_hash = hash_password(DEFAULT_STAFF_PASSWORD)
        cursor.executemany(
            "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE password_hash = VALUES(password_hash), role = VALUES(role)",
            (
                ("manager", pw_hash, "manager"),
                ("cashier", pw_hash, "cashier"),
                ("kitchen", pw_hash, "kitchen"),
            ),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def ensure_database_ready():
    """Run sync_database_schema once per process in a thread-safe manner."""
    global _schema_synced
    if _schema_synced:
        return
    with _sync_lock:
        if _schema_synced:
            return
        sync_database_schema()
        _schema_synced = True
        logger.info("Database schema and seed data verified.")
