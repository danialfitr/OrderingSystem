"""Flask pages and JSON endpoints for staff POS, kitchen display, and QR customer ordering."""

import logging
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal

from flask import Flask, jsonify, render_template, request, session
from mysql.connector import Error as MySQL_Error

from . import auth, billing_service, menu_service, order_service, schema_sync
from .auth import require_role
from .config import AUTO_MIGRATE_DB, SECRET_KEY, SESSION_COOKIE_SECURE, SESSION_LIFETIME_DAYS
from .db import fetch_all

app = Flask(__name__, template_folder="../templates", static_folder="../static")
app.config.update(
    SECRET_KEY=SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
    PERMANENT_SESSION_LIFETIME=timedelta(days=SESSION_LIFETIME_DAYS),
)


def _json_value(value):
    """Convert database Decimal and datetime values to JSON-safe values."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ", timespec="seconds") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _json_body():
    """Require a JSON object request body."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValueError("Send the request as a JSON object.")
    return payload


def _signed_in_user():
    return session.get("staff")


def _manager():
    return require_role(_signed_in_user(), ("manager",))


def _staff():
    return require_role(_signed_in_user(), ("cashier", "manager"))


def _kitchen():
    return require_role(_signed_in_user(), ("kitchen", "manager"))


def _customer_device_id():
    """Return the browser's persistent device token stored in the HttpOnly session."""
    device_id = session.get("customer_device_id")
    if not isinstance(device_id, str) or not device_id.strip():
        device_id = secrets.token_urlsafe(24)
        session["customer_device_id"] = device_id
    session.permanent = True
    return device_id


def _reset_staff_session():
    """Clear the staff sign-in but keep this browser's customer order identity."""
    keep = {
        key: session[key]
        for key in ("customer_device_id", "customer_qr_token")
        if key in session
    }
    session.clear()
    session.update(keep)
    if keep:
        session.permanent = True


def _resolve_customer_token(payload=None):
    """Read the table QR token from request args, JSON payload, or session."""
    token = None
    if isinstance(payload, dict) and payload.get("token"):
        token = payload.get("token")
    elif request.args.get("token"):
        token = request.args.get("token")
    elif session.get("customer_qr_token"):
        token = session.get("customer_qr_token")
    return order_service.validate_qr_token(token)


@app.before_request
def ensure_schema_synced():
    if AUTO_MIGRATE_DB and not app.testing:
        schema_sync.ensure_database_ready()


@app.errorhandler(ValueError)
def handle_input_error(error):
    return jsonify({"error": str(error)}), 400


@app.errorhandler(PermissionError)
def handle_permission_error(error):
    return jsonify({"error": str(error)}), 401


@app.errorhandler(MySQL_Error)
def handle_database_error(error):
    app.logger.error("Database operation failed: %s", error)
    return jsonify({"error": "Database unavailable or operation failed. Check MariaDB and database settings."}), 503


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/customer")
def customer_page():
    return render_template("customer.html")


@app.get("/kitchen")
def kitchen_page():
    return render_template("kitchen.html")


@app.get("/api/me")
def current_staff():
    staff = _signed_in_user()
    if staff is None:
        return jsonify({"staff": None})
    return jsonify({"staff": staff})


@app.post("/api/login")
def login():
    payload = _json_body()
    user = auth.authenticate(payload.get("username"), payload.get("password"))
    if user is None:
        return jsonify({"error": "Username or password is incorrect."}), 401
    _reset_staff_session()
    session["staff"] = user
    return jsonify({"staff": user})


@app.post("/api/logout")
def logout():
    _reset_staff_session()
    return jsonify({"staff": None})


@app.get("/api/tables")
def tables():
    staff = _staff()
    include_qr = staff["role"] == "manager"
    return jsonify({"tables": _json_value(order_service.get_tables(include_qr_token=include_qr))})


@app.get("/api/menu")
def menu():
    category_value = request.args.get("category_id")
    category_id = None
    if category_value:
        category_id = menu_service.validate_category_id(category_value)
    include_unavailable = request.args.get("include_unavailable") == "1"
    if include_unavailable:
        _manager()
    categories = menu_service.get_categories()
    items = menu_service.get_menu_items(category_id, available_only=not include_unavailable)
    return jsonify({"categories": _json_value(categories), "items": _json_value(items)})


@app.get("/api/order")
def active_order():
    _staff()
    table_number = request.args.get("table_number")
    if table_number is None:
        raise ValueError("Select a table number.")
    order_id = request.args.get("order_id")
    return jsonify(_json_value(order_service.get_active_order(table_number, order_id=order_id)))


@app.get("/api/orders/active")
def active_orders():
    _manager()
    statuses = ("Pending", "Preparing", "Served")
    placeholders = ", ".join(["%s"] * len(statuses))
    orders = fetch_all(
        "SELECT o.order_id, o.status, o.total, o.created_at, "
        "t.table_number FROM orders AS o "
        "JOIN restaurant_tables AS t ON t.table_id = o.table_id "
        f"WHERE o.status IN ({placeholders}) ORDER BY o.created_at, o.order_id",
        statuses,
    )
    return jsonify({"orders": _json_value(orders)})


@app.post("/api/order/items")
def add_order_item():
    _staff()
    payload = _json_body()
    table_number = payload.get("table_number")
    item_id = payload.get("item_id")
    quantity = payload.get("quantity", 1)
    result = order_service.add_item(
        table_number, item_id, quantity, payload.get("temperature"), payload.get("note")
    )
    return jsonify(_json_value(result))


@app.patch("/api/order/items/<int:order_item_id>")
def change_order_item(order_item_id):
    _staff()
    payload = _json_body()
    if "quantity" not in payload:
        raise ValueError("Quantity is required.")
    return jsonify(_json_value(order_service.update_item(order_item_id, payload["quantity"])))


@app.patch("/api/order/items/<int:order_item_id>/note")
def change_order_item_note(order_item_id):
    _staff()
    payload = _json_body()
    if "note" not in payload:
        raise ValueError("Note is required.")
    return jsonify(order_service.update_item_note(order_item_id, payload["note"]))


@app.delete("/api/order/items/<int:order_item_id>")
def delete_order_item(order_item_id):
    _staff()
    return jsonify(_json_value(order_service.remove_item(order_item_id)))


@app.delete("/api/orders/<int:order_id>")
def cancel_order(order_id):
    _manager()
    return jsonify(order_service.cancel_order(order_id))


@app.post("/api/orders/<int:order_id>/pay")
def pay_order(order_id):
    _staff()
    payload = _json_body()
    if "cash_paid" not in payload:
        raise ValueError("Cash paid is required.")
    payment = billing_service.pay_order(order_id, payload["cash_paid"])
    details = billing_service.get_order_bill(order_id)
    return jsonify(
        _json_value(
            {
                "payment": payment,
                "order": details["order"],
                "items": details["items"],
                "bill": details["bill"],
            }
        )
    )


@app.patch("/api/orders/<int:order_id>/status")
def change_order_status(order_id):
    _manager()
    payload = _json_body()
    if "status" not in payload:
        raise ValueError("Order status is required.")
    return jsonify(order_service.update_order_status(order_id, payload["status"]))


@app.post("/api/menu/items")
def create_menu_item():
    _manager()
    payload = _json_body()
    item_id = menu_service.create_menu_item(
        payload.get("name"), payload.get("category_id"), payload.get("price")
    )
    return jsonify({"item_id": item_id}), 201


@app.patch("/api/menu/items/<int:item_id>")
def edit_menu_item(item_id):
    _manager()
    payload = _json_body()
    menu_service.update_menu_item(
        item_id, payload.get("name"), payload.get("category_id"), payload.get("price")
    )
    return jsonify({"item_id": item_id, "updated": True})


@app.patch("/api/menu/items/<int:item_id>/availability")
def change_menu_availability(item_id):
    _manager()
    payload = _json_body()
    if "is_available" not in payload:
        raise ValueError("Availability is required.")
    menu_service.set_item_availability(item_id, payload["is_available"])
    return jsonify({"item_id": item_id, "is_available": payload["is_available"]})


@app.delete("/api/menu/items/<int:item_id>")
def delete_menu_item(item_id):
    _manager()
    menu_service.delete_menu_item(item_id)
    return jsonify({"item_id": item_id, "deleted": True})


# --- Kitchen display endpoints (kitchen & manager roles) ---


@app.get("/api/kitchen/orders")
def kitchen_orders():
    _kitchen()
    return jsonify({"orders": _json_value(order_service.get_kitchen_orders())})


@app.patch("/api/kitchen/orders/<int:order_id>/status")
def kitchen_change_order_status(order_id):
    _kitchen()
    payload = _json_body()
    if "status" not in payload:
        raise ValueError("Order status is required.")
    return jsonify(order_service.update_kitchen_order_status(order_id, payload["status"]))


# --- Customer QR-token endpoints (per-device isolated) ---


@app.get("/api/customer/menu")
def customer_menu():
    category_value = request.args.get("category_id")
    category_id = None
    if category_value:
        category_id = menu_service.validate_category_id(category_value)
    categories = menu_service.get_categories()
    items = menu_service.get_menu_items(category_id, available_only=True)
    return jsonify({"categories": _json_value(categories), "items": _json_value(items)})


@app.get("/api/customer/order")
def customer_order():
    token = _resolve_customer_token()
    device_id = _customer_device_id()
    result = order_service.get_customer_order(token, device_id)
    session["customer_qr_token"] = token
    return jsonify(_json_value(result))


@app.post("/api/customer/order/items")
def customer_add_order_item():
    payload = _json_body()
    token = _resolve_customer_token(payload)
    device_id = _customer_device_id()
    result = order_service.add_customer_item(
        token,
        device_id,
        payload.get("item_id"),
        payload.get("quantity", 1),
        payload.get("temperature"),
        payload.get("note"),
    )
    session["customer_qr_token"] = token
    return jsonify(_json_value(result))


@app.patch("/api/customer/order/items/<int:order_item_id>")
def customer_change_order_item(order_item_id):
    payload = _json_body()
    token = _resolve_customer_token(payload)
    device_id = _customer_device_id()
    if "quantity" not in payload:
        raise ValueError("Quantity is required.")
    result = order_service.update_customer_item(
        token, device_id, order_item_id, payload["quantity"]
    )
    return jsonify(_json_value(result))


@app.patch("/api/customer/order/items/<int:order_item_id>/note")
def customer_change_order_item_note(order_item_id):
    payload = _json_body()
    token = _resolve_customer_token(payload)
    device_id = _customer_device_id()
    if "note" not in payload:
        raise ValueError("Note is required.")
    return jsonify(
        order_service.update_customer_item_note(
            token, device_id, order_item_id, payload["note"]
        )
    )


@app.delete("/api/customer/order/items/<int:order_item_id>")
def customer_delete_order_item(order_item_id):
    payload = request.get_json(silent=True)
    token = _resolve_customer_token(payload)
    device_id = _customer_device_id()
    return jsonify(
        _json_value(order_service.remove_customer_item(token, device_id, order_item_id))
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if AUTO_MIGRATE_DB:
        try:
            schema_sync.ensure_database_ready()
        except MySQL_Error as error:
            app.logger.warning("Database auto-sync deferred until MySQL is reachable: %s", error)
    app.run(host="0.0.0.0", port=5000, debug=True)
