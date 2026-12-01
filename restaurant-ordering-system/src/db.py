"""MariaDB/MySQL connection and small parameterized-query utilities."""

from contextlib import contextmanager

import mysql.connector
from mysql.connector import Error

from .config import DB_CONFIG


def get_connection():
    """Create one database connection using settings from config.py."""
    return mysql.connector.connect(**DB_CONFIG)


@contextmanager
def connection_scope():
    """Yield a connection and reliably close it after use."""
    connection = get_connection()
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def transaction():
    """Yield a connection, committing on success and rolling back on errors."""
    with connection_scope() as connection:
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise


def fetch_all(sql, parameters=()):
    """Run a parameterized SELECT and return rows as dictionaries."""
    with connection_scope() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(sql, parameters)
            return cursor.fetchall()
        finally:
            cursor.close()


def fetch_one(sql, parameters=()):
    """Run a parameterized SELECT and return one dictionary or None."""
    with connection_scope() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(sql, parameters)
            return cursor.fetchone()
        finally:
            cursor.close()


def execute(sql, parameters=()):
    """Run one parameterized write and return its generated ID, if any."""
    with transaction() as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(sql, parameters)
            return cursor.lastrowid
        finally:
            cursor.close()


__all__ = ["Error", "connection_scope", "execute", "fetch_all", "fetch_one", "get_connection", "transaction"]
