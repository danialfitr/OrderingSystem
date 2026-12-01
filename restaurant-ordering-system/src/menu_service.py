"""Database operations for menu reading and manager catalog maintenance."""

from decimal import Decimal, InvalidOperation

from .db import fetch_all, fetch_one, transaction


class MenuError(ValueError):
    """Raised for invalid menu data or missing catalog records."""


def validate_category_id(value):
    """Validate a positive integer category ID."""
    if isinstance(value, bool):
        raise MenuError("Choose a valid menu category.")
    if isinstance(value, int):
        category_id = value
    elif isinstance(value, str) and value.strip().isdigit():
        normalized = value.strip().lstrip("0") or "0"
        if len(normalized) > 10:
            raise MenuError("Choose a valid menu category.")
        category_id = int(normalized)
    else:
        raise MenuError("Choose a valid menu category.")
    if category_id < 1:
        raise MenuError("Choose a valid menu category.")
    return category_id


def get_categories():
    """Return category identifiers and names in display order."""
    return fetch_all(
        "SELECT category_id, name FROM categories ORDER BY category_id"
    )


def get_menu_items(category_id=None, available_only=True):
    """Return menu items, optionally filtered by category and availability."""
    sql = (
        "SELECT mi.item_id, mi.category_id, c.name AS category_name, "
        "mi.name, mi.price, mi.is_available "
        "FROM menu_items AS mi "
        "JOIN categories AS c ON c.category_id = mi.category_id"
    )
    conditions = []
    parameters = []
    if available_only:
        conditions.append("mi.is_available = %s")
        parameters.append(1)
    if category_id is not None:
        conditions.append("mi.category_id = %s")
        parameters.append(category_id)
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY c.category_id, mi.name"
    return fetch_all(sql, tuple(parameters))


def validate_item_data(name, category_id, price):
    """Normalize and validate fields shared by menu create and edit."""
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        raise MenuError("Item name is required and must be at most 100 characters.")
    category_id = validate_category_id(category_id)
    if fetch_one("SELECT category_id FROM categories WHERE category_id = %s", (category_id,)) is None:
        raise MenuError("Choose a valid menu category.")
    try:
        amount = Decimal(str(price)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise MenuError("Price must be a valid number.") from None
    if not amount.is_finite() or amount <= 0 or amount > Decimal("999999.99"):
        raise MenuError("Price must be greater than zero and within the supported range.")
    return name.strip(), category_id, amount


def create_menu_item(name, category_id, price):
    """Create one menu item as available by default."""
    name, category_id, amount = validate_item_data(name, category_id, price)
    with transaction() as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "INSERT INTO menu_items (category_id, name, price, is_available) "
                "VALUES (%s, %s, %s, 1)",
                (category_id, name, amount),
            )
            return cursor.lastrowid
        finally:
            cursor.close()


def update_menu_item(item_id, name, category_id, price):
    """Update an item's name, category, and price without changing availability."""
    name, category_id, amount = validate_item_data(name, category_id, price)
    with transaction() as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "UPDATE menu_items SET category_id = %s, name = %s, price = %s "
                "WHERE item_id = %s",
                (category_id, name, amount, item_id),
            )
            if cursor.rowcount == 0:
                exists = fetch_one(
                    "SELECT item_id FROM menu_items WHERE item_id = %s", (item_id,)
                )
                if exists is None:
                    raise MenuError("Menu item was not found.")
        finally:
            cursor.close()


def set_item_availability(item_id, is_available):
    """Enable or disable an item using an explicit boolean input."""
    if not isinstance(is_available, bool):
        raise MenuError("Availability must be true or false.")
    with transaction() as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "UPDATE menu_items SET is_available = %s WHERE item_id = %s",
                (int(is_available), item_id),
            )
            if cursor.rowcount == 0:
                exists = fetch_one(
                    "SELECT item_id FROM menu_items WHERE item_id = %s", (item_id,)
                )
                if exists is None:
                    raise MenuError("Menu item was not found.")
        finally:
            cursor.close()


def delete_menu_item(item_id):
    """Delete an unsold menu item; historical order lines prevent deletion."""
    with transaction() as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "SELECT item_id FROM menu_items WHERE item_id = %s FOR UPDATE",
                (item_id,),
            )
            if cursor.fetchone() is None:
                raise MenuError("Menu item was not found.")
            cursor.execute(
                "SELECT COUNT(*) FROM order_items WHERE item_id = %s",
                (item_id,),
            )
            if cursor.fetchone()[0] > 0:
                raise MenuError(
                    "This item is referenced by an order and cannot be deleted. "
                    "Mark it unavailable instead."
                )
            cursor.execute("DELETE FROM menu_items WHERE item_id = %s", (item_id,))
        finally:
            cursor.close()

