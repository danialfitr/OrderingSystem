"""Application, database, and billing configuration."""

import os

# Environment variables keep local credentials out of the source tree.
DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", ""),
    "database": os.environ.get("DB_NAME", "restaurant_db"),
    "charset": "utf8mb4",
    "use_unicode": True,
    "autocommit": False,
}

DB_SSL_CA = os.environ.get("DB_SSL_CA")
if DB_SSL_CA:
    DB_CONFIG.update(
        ssl_ca=DB_SSL_CA,
        ssl_verify_cert=True,
        ssl_verify_identity=True,
    )

SECRET_KEY = os.environ.get(
    "RESTAURANT_SECRET_KEY", "local-csf21803-key-change-before-deployment"
)
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"

CURRENCY = "RM"
TAX_RATE = 0.06
DISCOUNT_RATE = 0.10
DISCOUNT_THRESHOLD = 50.00
MIN_TABLE_NUMBER = 1
MAX_TABLE_NUMBER = 10
MIN_QUANTITY = 1
MAX_QUANTITY = 50
ACTIVE_ORDER_STATUSES = ("Pending", "Preparing", "Served")
ORDER_STATUSES = ("Pending", "Preparing", "Served", "Paid", "Cancelled")
KITCHEN_TRANSITIONS = {
    "Pending": ("Preparing",),
    "Preparing": ("Served",),
}
SESSION_LIFETIME_DAYS = 7
AUTO_MIGRATE_DB = os.environ.get("AUTO_MIGRATE_DB", "true").lower() == "true"
