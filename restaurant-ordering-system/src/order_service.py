"""Table selection, QR-token device isolation, persistent orders, and kitchen lifecycle."""

from decimal import Decimal

from .billing_service import BillingError, get_order_bill, refresh_order_totals
from .config import (
    ACTIVE_ORDER_STATUSES,
    KITCHEN_TRANSITIONS,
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


def validate_qr_token(token):
    """Validate a table QR token string."""
    if not isinstance(token, str):
        raise OrderError("Scan a valid table QR code.")
    cleaned = token.strip()
    if not cleaned or len(cleaned) > 64:
        raise OrderError("Scan a valid table QR code.")
    return cleaned


def validate_device_token(device_token):
    """Validate the per-device session token used to isolate customer orders."""
    if not isinstance(device_token, str):
        raise OrderError("Device session is required.")
    cleaned = device_token.strip()
    if not cleaned or len(cleaned) > 64:
        raise OrderError("Device session is required.")
    return cleaned


def _validate_note(note):
    """Normalize an optional food note (max 200 chars; blank becomes None)."""
    if note is None:
        return None
    if not isinstance(note, str) or len(note.strip()) > 200:
        raise OrderError("Note must be text of at most 200 characters.")
    return note.strip() or None


def get_tables(include_qr_token=False):
    """Return all tables and their current status, ordered by table number."""
    columns = "table_id, table_number, status"
    if include_qr_token:
        columns = "table_id, table_number, qr_token, status"
    return fetch_all(
        f"SELECT {columns} FROM restaurant_tables ORDER BY table_number"
    )


def get_table_by_qr_token(qr_token):
    """Look up a table by its QR token without exposing other tables."""
    qr_token = validate_qr_token(qr_token)
    table = fetch_one(
        "SELECT table_id, table_number, status FROM restaurant_tables "
        "WHERE qr_token = %s",
        (qr_token,),
    )
    if table is None:
        raise OrderError("Invalid or unrecognized table QR code.")
    return table


def _build_table_order_response(table, order_id):
    """Load order, lines, and bill for a matched order_id or return an empty cart."""
    if order_id is None:
        return {"table": table, "order": None, "items": [], "bill": None}
    try:
        details = get_order_bill(order_id)
    except BillingError as error:
        raise OrderError(str(error)) from error
    return {
        "table": table,
        "order": details["order"],
        "items": details["items"],
        "bill": details["bill"],
    }


def get_active_order(table_number, order_id=None):
    """Return an active order for a table (and list of all active orders on that table)."""
    table_number = validate_table_number(table_number)
    table = fetch_one(
        "SELECT table_id, table_number, status FROM restaurant_tables "
        "WHERE table_number = %s",
        (table_number,),
    )
    if table is None:
        raise OrderError("That table does not exist.")
    placeholders = ", ".join(["%s"] * len(ACTIVE_ORDER_STATUSES))
    table_orders = fetch_all(
        "SELECT order_id, status, total, created_at FROM orders WHERE table_id = %s "
        f"AND status IN ({placeholders}) ORDER BY order_id DESC",
        (table["table_id"], *ACTIVE_ORDER_STATUSES),
    )
    selected_id = None
    if order_id is not None:
        requested_id = _positive_integer(order_id, "Order ID", 2147483647)
        if any(row["order_id"] == requested_id for row in table_orders):
            selected_id = requested_id
    if selected_id is None and table_orders:
        selected_id = table_orders[0]["order_id"]
    response = _build_table_order_response(table, selected_id)
    response["table_orders"] = table_orders
    return response


def get_customer_order(qr_token, device_token):
    """Return ONLY the active order belonging to this device and table QR token."""
    qr_token = validate_qr_token(qr_token)
    device_token = validate_device_token(device_token)
    table = get_table_by_qr_token(qr_token)
    placeholders = ", ".join(["%s"] * len(ACTIVE_ORDER_STATUSES))
    order = fetch_one(
        "SELECT order_id FROM orders WHERE table_id = %s AND device_token = %s "
        f"AND status IN ({placeholders}) ORDER BY order_id DESC LIMIT 1",
        (table["table_id"], device_token, *ACTIVE_ORDER_STATUSES),
    )
    safe_table = {"table_number": table["table_number"], "status": table["status"]}
    response = _build_table_order_response(
        safe_table, order["order_id"] if order else None
    )
    last_order = None
    if order is None:
        last_order = fetch_one(
            "SELECT order_id, status, total, cash_paid, change_given, paid_at "
            "FROM orders WHERE table_id = %s AND device_token = %s "
            "AND status IN ('Paid', 'Cancelled') "
            "AND created_at >= DATE_SUB(NOW(), INTERVAL 12 HOUR) "
            "ORDER BY order_id DESC LIMIT 1",
            (table["table_id"], device_token),
        )
    response["last_order"] = last_order
    return response


def _lock_active_order(cursor, table_id, device_token=None):
    """Lock and return a table's latest active order row (optionally scoped by device)."""
    placeholders = ", ".join(["%s"] * len(ACTIVE_ORDER_STATUSES))
    if device_token is not None:
        cursor.execute(
            "SELECT order_id, status FROM orders WHERE table_id = %s "
            f"AND device_token = %s AND status IN ({placeholders}) "
            "ORDER BY order_id DESC LIMIT 1 FOR UPDATE",
            (table_id, device_token, *ACTIVE_ORDER_STATUSES),
        )
    else:
        cursor.execute(
            "SELECT order_id, status FROM orders WHERE table_id = %s "
            f"AND status IN ({placeholders}) ORDER BY order_id DESC LIMIT 1 FOR UPDATE",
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


def _lock_table_by_qr_token(cursor, qr_token):
    """Lock a table row looked up by its QR token."""
    cursor.execute(
        "SELECT table_id, table_number, status FROM restaurant_tables "
        "WHERE qr_token = %s FOR UPDATE",
        (qr_token,),
    )
    table = cursor.fetchone()
    if table is None:
        raise OrderError("Invalid or unrecognized table QR code.")
    return table


def _lock_table_id(cursor, table_id):
    """Lock a table row by its primary key before locking its order records."""
    cursor.execute(
        "SELECT table_id FROM restaurant_tables WHERE table_id = %s FOR UPDATE",
        (table_id,),
    )
    if cursor.fetchone() is None:
        raise OrderError("That table does not exist.")


def _lock_order_line(cursor, order_item_id, required_table_id=None, device_token=None):
    """Lock the table and order item line, enforcing optional device/table ownership."""
    cursor.execute(
        "SELECT o.table_id, o.device_token FROM order_items AS oi "
        "JOIN orders AS o ON o.order_id = oi.order_id "
        "WHERE oi.order_item_id = %s",
        (order_item_id,),
    )
    target = cursor.fetchone()
    if target is None:
        raise OrderError("Order item was not found.")
    if required_table_id is not None and target["table_id"] != required_table_id:
        raise OrderError("Order item was not found.")
    if device_token is not None and target["device_token"] != device_token:
        raise OrderError("Order item was not found.")

    _lock_table_id(cursor, target["table_id"])
    cursor.execute(
        "SELECT oi.order_id, oi.unit_price, o.table_id, o.device_token, o.status, t.table_number "
        "FROM order_items AS oi JOIN orders AS o ON o.order_id = oi.order_id "
        "JOIN restaurant_tables AS t ON t.table_id = o.table_id "
        "WHERE oi.order_item_id = %s FOR UPDATE",
        (order_item_id,),
    )
    line = cursor.fetchone()
    if line is None:
        raise OrderError("Order item was not found.")
    if required_table_id is not None and line["table_id"] != required_table_id:
        raise OrderError("Order item was not found.")
    if device_token is not None and line["device_token"] != device_token:
        raise OrderError("Order item was not found.")
    return line


def _add_item_in_tx(
    cursor, connection, table, item_id, amount, temperature=None, note=None, device_token=None
):
    """Insert or increment an order line inside an active transaction."""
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

    order = _lock_active_order(cursor, table["table_id"], device_token=device_token)
    if order is None:
        cursor.execute(
            "INSERT INTO orders (table_id, device_token, status, subtotal, discount, tax, total) "
            "VALUES (%s, %s, 'Pending', 0.00, 0.00, 0.00, 0.00)",
            (table["table_id"], device_token),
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
        "WHERE order_id = %s AND item_id = %s AND temperature <=> %s AND note <=> %s FOR UPDATE",
        (order_id, item_id, temperature, note),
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
            "(order_id, item_id, quantity, unit_price, line_total, note, temperature) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (order_id, item_id, amount, price, line_total, note, temperature),
        )
    refresh_order_totals(connection, order_id)


def add_item(table_number, item_id, quantity, temperature=None, note=None):
    """Add a menu item from staff POS, snapshotting its current price on the order line."""
    table_number = validate_table_number(table_number)
    amount = validate_quantity(quantity)
    item_id = _positive_integer(item_id, "Menu item ID", 2147483647)
    if temperature not in (None, "Hot", "Cold"):
        raise OrderError("Choose Hot or Cold.")
    cleaned_note = _validate_note(note)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            table = _lock_table(cursor, table_number)
            _add_item_in_tx(
                cursor, connection, table, item_id, amount, temperature, cleaned_note
            )
        finally:
            cursor.close()
    return get_active_order(table_number)


def add_customer_item(qr_token, device_token, item_id, quantity, temperature=None, note=None):
    """Add a menu item for a customer's own QR-table + device order."""
    qr_token = validate_qr_token(qr_token)
    device_token = validate_device_token(device_token)
    amount = validate_quantity(quantity)
    item_id = _positive_integer(item_id, "Menu item ID", 2147483647)
    if temperature not in (None, "Hot", "Cold"):
        raise OrderError("Choose Hot or Cold.")
    cleaned_note = _validate_note(note)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            table = _lock_table_by_qr_token(cursor, qr_token)
            _add_item_in_tx(
                cursor,
                connection,
                table,
                item_id,
                amount,
                temperature,
                cleaned_note,
                device_token=device_token,
            )
        finally:
            cursor.close()
    return get_customer_order(qr_token, device_token)


def _update_item_in_tx(
    cursor, connection, order_item_id, amount, required_table_id=None, device_token=None
):
    """Update line quantity inside a transaction with optional device ownership check."""
    line = _lock_order_line(
        cursor, order_item_id, required_table_id=required_table_id, device_token=device_token
    )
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
    return line


def update_item(order_item_id, quantity):
    """Set one active order line to a quantity from 1 through 50 (staff POS)."""
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    amount = validate_quantity(quantity)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            line = _update_item_in_tx(cursor, connection, order_item_id, amount)
            table_number = line["table_number"]
            order_id = line["order_id"]
        finally:
            cursor.close()
    return get_active_order(table_number, order_id=order_id)


def update_customer_item(qr_token, device_token, order_item_id, quantity):
    """Update quantity on a customer's own order item."""
    qr_token = validate_qr_token(qr_token)
    device_token = validate_device_token(device_token)
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    amount = validate_quantity(quantity)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            table = _lock_table_by_qr_token(cursor, qr_token)
            _update_item_in_tx(
                cursor,
                connection,
                order_item_id,
                amount,
                required_table_id=table["table_id"],
                device_token=device_token,
            )
        finally:
            cursor.close()
    return get_customer_order(qr_token, device_token)


def _update_item_note_in_tx(
    cursor, order_item_id, cleaned_note, required_table_id=None, device_token=None
):
    """Save note on a Pending/Preparing order line with optional device ownership check."""
    line = _lock_order_line(
        cursor, order_item_id, required_table_id=required_table_id, device_token=device_token
    )
    if line["status"] not in ("Pending", "Preparing"):
        raise OrderError("Notes can only be changed before the order is served.")
    cursor.execute(
        "UPDATE order_items SET note = %s WHERE order_item_id = %s",
        (cleaned_note, order_item_id),
    )


def update_item_note(order_item_id, note):
    """Save the customer's request for one line (staff POS); blank text clears it."""
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    cleaned_note = _validate_note(note)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            _update_item_note_in_tx(cursor, order_item_id, cleaned_note)
        finally:
            cursor.close()
    return {"order_item_id": order_item_id, "note": cleaned_note or ""}


def update_customer_item_note(qr_token, device_token, order_item_id, note):
    """Save a food note on the customer's own order item."""
    qr_token = validate_qr_token(qr_token)
    device_token = validate_device_token(device_token)
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    cleaned_note = _validate_note(note)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            table = _lock_table_by_qr_token(cursor, qr_token)
            _update_item_note_in_tx(
                cursor,
                order_item_id,
                cleaned_note,
                required_table_id=table["table_id"],
                device_token=device_token,
            )
        finally:
            cursor.close()
    return {"order_item_id": order_item_id, "note": cleaned_note or ""}


def _remove_item_in_tx(
    cursor, connection, order_item_id, required_table_id=None, device_token=None
):
    """Remove an order line inside a transaction and cancel empty orders."""
    line = _lock_order_line(
        cursor, order_item_id, required_table_id=required_table_id, device_token=device_token
    )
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
    return line


def remove_item(order_item_id):
    """Remove a line and cancel an order if its final item was removed (staff POS)."""
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            line = _remove_item_in_tx(cursor, connection, order_item_id)
            table_number = line["table_number"]
        finally:
            cursor.close()
    return get_active_order(table_number)


def remove_customer_item(qr_token, device_token, order_item_id):
    """Remove a line from the customer's own order."""
    qr_token = validate_qr_token(qr_token)
    device_token = validate_device_token(device_token)
    order_item_id = _positive_integer(order_item_id, "Order item ID", 2147483647)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            table = _lock_table_by_qr_token(cursor, qr_token)
            _remove_item_in_tx(
                cursor,
                connection,
                order_item_id,
                required_table_id=table["table_id"],
                device_token=device_token,
            )
        finally:
            cursor.close()
    return get_customer_order(qr_token, device_token)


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


def _apply_status_transition(order_id, new_status, allowed_transitions, valid_targets):
    """Validate and apply an order status change inside a transaction."""
    order_id = _positive_integer(order_id, "Order ID", 2147483647)
    if new_status not in valid_targets:
        raise OrderError("Choose a valid order status.")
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
            if new_status not in allowed_transitions.get(order["status"], ()):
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


def update_order_status(order_id, new_status):
    """Apply a valid manager status transition for an active order."""
    transitions = {
        "Pending": ("Preparing", "Cancelled"),
        "Preparing": ("Served", "Cancelled"),
        "Served": ("Cancelled",),
    }
    return _apply_status_transition(order_id, new_status, transitions, ORDER_STATUSES)


def update_kitchen_order_status(order_id, new_status):
    """Apply a kitchen-only status transition (Pending -> Preparing -> Served)."""
    return _apply_status_transition(
        order_id, new_status, KITCHEN_TRANSITIONS, ("Preparing", "Served")
    )


def get_kitchen_orders():
    """Return active orders with table number, time, and itemized notes/temperatures."""
    placeholders = ", ".join(["%s"] * len(ACTIVE_ORDER_STATUSES))
    orders = fetch_all(
        "SELECT o.order_id, o.status, o.created_at, t.table_number "
        "FROM orders AS o "
        "JOIN restaurant_tables AS t ON t.table_id = o.table_id "
        f"WHERE o.status IN ({placeholders}) "
        "ORDER BY FIELD(o.status, 'Pending', 'Preparing', 'Served'), o.created_at ASC, o.order_id ASC",
        ACTIVE_ORDER_STATUSES,
    )
    if not orders:
        return []
    order_ids = [row["order_id"] for row in orders]
    id_placeholders = ", ".join(["%s"] * len(order_ids))
    lines = fetch_all(
        "SELECT oi.order_item_id, oi.order_id, oi.item_id, mi.name, "
        "oi.quantity, oi.temperature, oi.note "
        "FROM order_items AS oi "
        "JOIN menu_items AS mi ON mi.item_id = oi.item_id "
        f"WHERE oi.order_id IN ({id_placeholders}) "
        "ORDER BY oi.order_item_id ASC",
        tuple(order_ids),
    )
    by_order = {row["order_id"]: [] for row in orders}
    for line in lines:
        by_order[line["order_id"]].append(line)
    for order in orders:
        order["items"] = by_order.get(order["order_id"], [])
    return orders


def _release_table_if_idle(cursor, table_id):
    """Mark a table Available only when no active unpaid order remains."""
    placeholders = ", ".join(["%s"] * len(ACTIVE_ORDER_STATUSES))
    cursor.execute(
        "SELECT COUNT(*) AS active_count FROM orders "
        f"WHERE table_id = %s AND status IN ({placeholders})",
        (table_id, *ACTIVE_ORDER_STATUSES),
    )
    if cursor.fetchone()["active_count"] == 0:
        cursor.execute(
            "UPDATE restaurant_tables SET status = 'Available' WHERE table_id = %s",
            (table_id,),
        )
