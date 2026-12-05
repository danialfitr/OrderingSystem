"""Table selection, persistent orders, item updates, and order lifecycle."""

from decimal import Decimal

from .billing_service import BillingError, get_order_bill, refresh_order_totals
from .config import (
    ACTIVE_ORDER_STATUSES,
    MAX_QUANTITY,
    MAX_TABLE_NUMBER,
    MIN_QUANTITY,
    MIN_TABLE_NUMBER,
    ORDER_STATUSES,
)
from .db import fetch_all, fetch_one, transaction


class OrderError(ValueError):
    """Raised when a table or order operation is invalid."""


def _positive_integer(value, label, maximum, minimum=1):
    """Validate a positive integer or integer-string within its maximum."""
    if isinstance(value, bool):
        raise OrderError(f"{label} must be a whole number.")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str) and value.strip():
        cleaned = value.strip()
        digit_index = 0
        while digit_index < len(cleaned):
            if cleaned[digit_index] < "0" or cleaned[digit_index] > "9":
                raise OrderError(f"{label} must be a whole number.")
            digit_index += 1
        if not cleaned:
            raise OrderError(f"{label} must be a whole number.")
        normalized = cleaned.lstrip("0") or "0"
        if len(normalized) > len(str(maximum)):
            raise OrderError(f"{label} cannot be more than {maximum}.")
        result = int(normalized)
    else:
        raise OrderError(f"{label} must be a whole number.")
    if result < minimum:
        raise OrderError(f"{label} must be at least {minimum}.")
    if result > maximum:
        raise OrderError(f"{label} cannot be more than {maximum}.")
    return result


def validate_table_number(value):
    """Return a valid restaurant table number from 1 through 10."""
    table_number = _positive_integer(
        value, "Table number", MAX_TABLE_NUMBER, MIN_TABLE_NUMBER
    )
    if table_number < MIN_TABLE_NUMBER:
        raise OrderError("Choose a table from 1 to 10.")
    return table_number


def validate_quantity(value):
    """Return a valid item quantity from 1 through 50."""
    return _positive_integer(value, "Quantity", MAX_QUANTITY, MIN_QUANTITY)


def get_tables():
    """Return all tables and their current status, ordered by table number."""
    return fetch_all(
        "SELECT table_id, table_number, status FROM restaurant_tables "
        "ORDER BY table_number"
    )


def get_active_order(table_number):
    """Return the newest active order for a table, or None if it is empty."""
    table_number = validate_table_number(table_number)
    table = fetch_one(
        "SELECT table_id, table_number, status FROM restaurant_tables "
        "WHERE table_number = %s",
        (table_number,),
    )
    if table is None:
        raise OrderError("That table does not exist.")
    placeholders = ", ".join(["%s"] * len(ACTIVE_ORDER_STATUSES))
    order = fetch_one(
        "SELECT order_id FROM orders WHERE table_id = %s "
        f"AND status IN ({placeholders}) ORDER BY order_id DESC LIMIT 1",
        (table["table_id"], *ACTIVE_ORDER_STATUSES),
    )
    if order is None:
        return {"table": table, "order": None, "items": [], "bill": None}
    try:
        details = get_order_bill(order["order_id"])
    except BillingError as error:
        raise OrderError(str(error)) from error
    return {
        "table": table,
        "order": details["order"],
        "items": details["items"],
        "bill": details["bill"],
    }


def _lock_active_order(cursor, table_id):
    """Lock and return a table's latest active order row."""
    cursor.execute(
        "SELECT order_id, status FROM orders WHERE table_id = %s "
        "AND status IN (%s, %s, %s) ORDER BY order_id DESC LIMIT 1 FOR UPDATE",
        (table_id, *ACTIVE_ORDER_STATUSES),
    )
    return cursor.fetchone()


def _lock_table(cursor, table_number):
    """Lock a known table row so concurrent orders cannot race."""
    cursor.execute(
        "SELECT table_id, table_number, status FROM restaurant_tables "
        "WHERE table_number = %s FOR UPDATE",
        (table_number,),
    )
    table = cursor.fetchone()
    if table is None:
        raise OrderError("That table does not exist.")
    return table


def _lock_table_id(cursor, table_id):
    """Lock a table row by its primary key before locking its order records."""
    cursor.execute(
        "SELECT table_id FROM restaurant_tables WHERE table_id = %s FOR UPDATE",
        (table_id,),
    )
    if cursor.fetchone() is None:
        raise OrderError("That table does not exist.")


def add_item(table_number, item_id, quantity, temperature=None):
    """Add a menu item, snapshotting its current price on the order line."""
    table_number = validate_table_number(table_number)
    amount = validate_quantity(quantity)
    item_id = _positive_integer(item_id, "Menu item ID", 2147483647)
    if temperature not in (None, "Hot", "Cold"):
        raise OrderError("Choose Hot or Cold.")
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            table = _lock_table(cursor, table_number)
            cursor.execute(
                "SELECT mi.item_id, mi.price, mi.is_available, c.name AS category_name "
                "FROM menu_items AS mi "
                "JOIN categories AS c ON c.category_id = mi.category_id "
                "WHERE mi.item_id = %s FOR UPDATE",
                (item_id,),
            )
            menu_item = cursor.fetchone()
            if menu_item is None or not menu_item["is_available"]:
                raise OrderError("That menu item is not available.")
            # Only drinks have a temperature; a drink defaults to Cold.
            if menu_item["category_name"] == "Drinks":
                temperature = temperature or "Cold"
            else:
                temperature = None
            order = _lock_active_order(cursor, table["table_id"])
            if order is None:
                cursor.execute(
                    "INSERT INTO orders (table_id, status, subtotal, discount, tax, total) "
                    "VALUES (%s, 'Pending', 0.00, 0.00, 0.00, 0.00)",
                    (table["table_id"],),
                )
                order_id = cursor.lastrowid
                cursor.execute(
                    "UPDATE restaurant_tables SET status = 'Occupied' WHERE table_id = %s",
                    (table["table_id"],),
                )
            else:
                if order["status"] == "Served":
                    raise OrderError("A served order cannot be edited.")
                order_id = order["order_id"]

            cursor.execute(
                "SELECT order_item_id, quantity FROM order_items "
                "WHERE order_id = %s AND item_id = %s AND temperature <=> %s FOR UPDATE",
                (order_id, item_id, temperature),
            )
            existing_line = cursor.fetchone()
            if existing_line is not None:
                total_quantity = existing_line["quantity"] + amount
                if total_quantity > MAX_QUANTITY:
                    raise OrderError(
                        f"An item cannot exceed {MAX_QUANTITY} in one order."
                    )
                cursor.execute(
                    "UPDATE order_items SET quantity = %s, "
                    "line_total = unit_price * %s WHERE order_item_id = %s",
                    (total_quantity, total_quantity, existing_line["order_item_id"]),
                )
            else:
                price = Decimal(str(menu_item["price"]))
                line_total = price * amount
                cursor.execute(
                    "INSERT INTO order_items "
                    "(order_id, item_id, quantity, unit_price, line_total, temperature) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (order_id, item_id, amount, price, line_total, temperature),
                )
            refresh_order_totals(connection, order_id)
        finally:
            cursor.close()
    return get_active_order(table_number)


def update_item(order_item_id, quantity):
    """Set one active order line to a quantity from 1 through 50."""
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    amount = validate_quantity(quantity)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT o.table_id FROM order_items AS oi "
                "JOIN orders AS o ON o.order_id = oi.order_id "
                "WHERE oi.order_item_id = %s",
                (order_item_id,),
            )
            target = cursor.fetchone()
            if target is None:
                raise OrderError("Order item was not found.")
            _lock_table_id(cursor, target["table_id"])
            cursor.execute(
                "SELECT oi.order_id, oi.unit_price, o.status, t.table_number "
                "FROM order_items AS oi JOIN orders AS o ON o.order_id = oi.order_id "
                "JOIN restaurant_tables AS t ON t.table_id = o.table_id "
                "WHERE oi.order_item_id = %s FOR UPDATE",
                (order_item_id,),
            )
            line = cursor.fetchone()
            if line is None:
                raise OrderError("Order item was not found.")
            if line["status"] not in ACTIVE_ORDER_STATUSES:
                raise OrderError("Only active unpaid order items can be changed.")
            if line["status"] == "Served":
                raise OrderError("A served order cannot be edited.")
            cursor.execute(
                "UPDATE order_items SET quantity = %s, line_total = unit_price * %s "
                "WHERE order_item_id = %s",
                (amount, amount, order_item_id),
            )
            refresh_order_totals(connection, line["order_id"])
            table_number = line["table_number"]
        finally:
            cursor.close()
    return get_active_order(table_number)


def update_item_note(order_item_id, note):
    """Save the customer's request for one line; blank text clears it."""
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    if not isinstance(note, str) or len(note.strip()) > 200:
        raise OrderError("Note must be text of at most 200 characters.")
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT o.table_id FROM order_items AS oi "
                "JOIN orders AS o ON o.order_id = oi.order_id "
                "WHERE oi.order_item_id = %s",
                (order_item_id,),
            )
            target = cursor.fetchone()
            if target is None:
                raise OrderError("Order item was not found.")
            _lock_table_id(cursor, target["table_id"])
            cursor.execute(
                "SELECT o.status FROM order_items AS oi "
                "JOIN orders AS o ON o.order_id = oi.order_id "
                "WHERE oi.order_item_id = %s FOR UPDATE",
                (order_item_id,),
            )
            line = cursor.fetchone()
            if line is None:
                raise OrderError("Order item was not found.")
            if line["status"] not in ("Pending", "Preparing"):
                raise OrderError("Notes can only be changed before the order is served.")
            cursor.execute(
                "UPDATE order_items SET note = %s WHERE order_item_id = %s",
                (note.strip() or None, order_item_id),
            )
        finally:
            cursor.close()
    return {"order_item_id": order_item_id, "note": note.strip()}


def remove_item(order_item_id):
    """Remove a line and cancel an order if its final item was removed."""
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT o.table_id FROM order_items AS oi "
                "JOIN orders AS o ON o.order_id = oi.order_id "
                "WHERE oi.order_item_id = %s",
                (order_item_id,),
            )
            target = cursor.fetchone()
            if target is None:
                raise OrderError("Order item was not found.")
            _lock_table_id(cursor, target["table_id"])
            cursor.execute(
                "SELECT oi.order_id, o.table_id, o.status, t.table_number "
                "FROM order_items AS oi JOIN orders AS o ON o.order_id = oi.order_id "
                "JOIN restaurant_tables AS t ON t.table_id = o.table_id "
                "WHERE oi.order_item_id = %s FOR UPDATE",
                (order_item_id,),
            )
            line = cursor.fetchone()
            if line is None:
                raise OrderError("Order item was not found.")
            if line["status"] not in ACTIVE_ORDER_STATUSES:
                raise OrderError("Only active unpaid order items can be changed.")
            if line["status"] == "Served":
                raise OrderError("A served order cannot be edited.")
            cursor.execute(
                "DELETE FROM order_items WHERE order_item_id = %s",
                (order_item_id,),
            )
            refresh_order_totals(connection, line["order_id"])
            cursor.execute(
                "SELECT COUNT(*) AS item_count FROM order_items WHERE order_id = %s",
                (line["order_id"],),
            )
            if cursor.fetchone()["item_count"] == 0:
                cursor.execute(
                    "UPDATE orders SET status = 'Cancelled' WHERE order_id = %s",
                    (line["order_id"],),
                )
                _release_table_if_idle(cursor, line["table_id"])
            table_number = line["table_number"]
        finally:
            cursor.close()
    return get_active_order(table_number)


def cancel_order(order_id):
    """Cancel an active order and release its table when no active order remains."""
    order_id = _positive_integer(order_id, "Order ID", 2147483647)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT table_id FROM orders WHERE order_id = %s",
                (order_id,),
            )
            target = cursor.fetchone()
            if target is None:
                raise OrderError("Order was not found.")
            _lock_table_id(cursor, target["table_id"])
            cursor.execute(
                "SELECT order_id, table_id, status FROM orders "
                "WHERE order_id = %s FOR UPDATE",
                (order_id,),
            )
            order = cursor.fetchone()
            if order is None:
                raise OrderError("Order was not found.")
            if order["status"] not in ACTIVE_ORDER_STATUSES:
                raise OrderError("Only an active unpaid order can be cancelled.")
            cursor.execute(
                "UPDATE orders SET status = 'Cancelled' WHERE order_id = %s",
                (order_id,),
            )
            _release_table_if_idle(cursor, order["table_id"])
        finally:
            cursor.close()
    return {"order_id": order_id, "status": "Cancelled"}


def update_order_status(order_id, new_status):
    """Apply a valid manager status transition for an active order."""
    order_id = _positive_integer(order_id, "Order ID", 2147483647)
    if new_status not in ORDER_STATUSES:
        raise OrderError("Choose a valid order status.")
    transitions = {
        "Pending": ("Preparing", "Cancelled"),
        "Preparing": ("Served", "Cancelled"),
        "Served": ("Cancelled",),
    }
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT table_id FROM orders WHERE order_id = %s",
                (order_id,),
            )
            target = cursor.fetchone()
            if target is None:
                raise OrderError("Order was not found.")
            _lock_table_id(cursor, target["table_id"])
            cursor.execute(
                "SELECT order_id, table_id, status FROM orders "
                "WHERE order_id = %s FOR UPDATE",
                (order_id,),
            )
            order = cursor.fetchone()
            if order is None:
                raise OrderError("Order was not found.")
            if new_status not in transitions.get(order["status"], ()):
                raise OrderError(
                    f"Cannot change order status from {order['status']} to {new_status}."
                )
            cursor.execute(
                "UPDATE orders SET status = %s WHERE order_id = %s",
                (new_status, order_id),
            )
            if new_status == "Cancelled":
                _release_table_if_idle(cursor, order["table_id"])
            return {"order_id": order_id, "status": new_status}
        finally:
            cursor.close()


def _release_table_if_idle(cursor, table_id):
    """Mark a table Available only when no active unpaid order remains."""
    cursor.execute(
        "SELECT COUNT(*) AS active_count FROM orders "
        "WHERE table_id = %s AND status IN (%s, %s, %s)",
        (table_id, *ACTIVE_ORDER_STATUSES),
    )
    if cursor.fetchone()["active_count"] == 0:
        cursor.execute(
            "UPDATE restaurant_tables SET status = 'Available' WHERE table_id = %s",
            (table_id,),
        )

