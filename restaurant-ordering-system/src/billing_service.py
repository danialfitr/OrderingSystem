"""Decimal-based billing, payment, and receipt services."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .config import ACTIVE_ORDER_STATUSES, DISCOUNT_RATE, DISCOUNT_THRESHOLD, TAX_RATE
from .db import fetch_all, fetch_one, transaction

CENT = Decimal("0.01")


class BillingError(ValueError):
    """Raised when an order cannot be billed or payment is invalid."""


def money(value):
    """Convert a numeric value to a two-decimal, half-up Decimal amount."""
    try:
        amount = Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise BillingError("Amount must be a valid number.") from None
    if not amount.is_finite():
        raise BillingError("Amount must be a valid number.")
    return amount


def calculate_amounts(subtotal):
    """Apply the coursework discount and tax rules to a subtotal."""
    subtotal = money(subtotal)
    if subtotal > Decimal(str(DISCOUNT_THRESHOLD)):
        discount = money(subtotal * Decimal(str(DISCOUNT_RATE)))
    else:
        discount = Decimal("0.00")
    taxable_amount = subtotal - discount
    tax = money(taxable_amount * Decimal(str(TAX_RATE)))
    total = money(taxable_amount + tax)
    return {"subtotal": subtotal, "discount": discount, "tax": tax, "total": total}


def get_order_bill(order_id):
    """Fetch order lines and current stored totals for a receipt or cart."""
    order = fetch_one(
        "SELECT order_id, table_id, status, subtotal, discount, tax, total, "
        "cash_paid, change_given, created_at, paid_at FROM orders WHERE order_id = %s",
        (order_id,),
    )
    if order is None:
        raise BillingError("Order was not found.")
    items = fetch_all(
        "SELECT oi.order_item_id, oi.item_id, mi.name, oi.quantity, "
        "oi.unit_price, oi.line_total, oi.note, oi.temperature FROM order_items AS oi "
        "JOIN menu_items AS mi ON mi.item_id = oi.item_id "
        "WHERE oi.order_id = %s ORDER BY oi.order_item_id",
        (order_id,),
    )
    calculated = calculate_amounts(
        sum((money(item["line_total"]) for item in items), Decimal("0.00"))
    )
    return {"order": order, "items": items, "bill": calculated}


def refresh_order_totals(connection, order_id):
    """Recalculate an order from saved line totals within the current transaction."""
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT line_total FROM order_items WHERE order_id = %s",
            (order_id,),
        )
        lines = cursor.fetchall()
        subtotal = sum(
            (money(line["line_total"]) for line in lines), Decimal("0.00")
        )
        bill = calculate_amounts(subtotal)
        cursor.execute(
            "UPDATE orders SET subtotal = %s, discount = %s, tax = %s, total = %s "
            "WHERE order_id = %s",
            (bill["subtotal"], bill["discount"], bill["tax"], bill["total"], order_id),
        )
        return bill
    finally:
        cursor.close()


def pay_order(order_id, cash_paid):
    """Validate cash, persist payment/change, mark Paid, and release the table."""
    cash_amount = money(cash_paid)
    with transaction() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT table_id FROM orders WHERE order_id = %s",
                (order_id,),
            )
            target = cursor.fetchone()
            if target is None:
                raise BillingError("Order was not found.")
            cursor.execute(
                "SELECT table_id FROM restaurant_tables WHERE table_id = %s FOR UPDATE",
                (target["table_id"],),
            )
            if cursor.fetchone() is None:
                raise BillingError("Order table was not found.")
            cursor.execute(
                "SELECT order_id, table_id, status FROM orders "
                "WHERE order_id = %s FOR UPDATE",
                (order_id,),
            )
            order = cursor.fetchone()
            if order is None:
                raise BillingError("Order was not found.")
            if order["status"] not in ACTIVE_ORDER_STATUSES:
                raise BillingError("Only an active unpaid order can be paid.")
            cursor.execute(
                "SELECT line_total FROM order_items WHERE order_id = %s",
                (order_id,),
            )
            lines = cursor.fetchall()
            if not lines:
                raise BillingError("Cannot check out an empty order.")
            subtotal = sum(
                (money(line["line_total"]) for line in lines), Decimal("0.00")
            )
            bill = calculate_amounts(subtotal)
            if cash_amount < bill["total"]:
                raise BillingError(
                    f"Cash paid must be at least {bill['total']:.2f}."
                )
            change = money(cash_amount - bill["total"])
            cursor.execute(
                "UPDATE orders SET subtotal = %s, discount = %s, tax = %s, "
                "total = %s, cash_paid = %s, change_given = %s, "
                "status = 'Paid', paid_at = NOW() WHERE order_id = %s",
                (
                    bill["subtotal"],
                    bill["discount"],
                    bill["tax"],
                    bill["total"],
                    cash_amount,
                    change,
                    order_id,
                ),
            )
            cursor.execute(
                "SELECT COUNT(*) AS active_count FROM orders "
                "WHERE table_id = %s AND status IN (%s, %s, %s)",
                (order["table_id"], *ACTIVE_ORDER_STATUSES),
            )
            active_count = cursor.fetchone()["active_count"]
            if active_count == 0:
                cursor.execute(
                    "UPDATE restaurant_tables SET status = 'Available' "
                    "WHERE table_id = %s",
                    (order["table_id"],),
                )
            return {"bill": bill, "cash_paid": cash_amount, "change_given": change}
        finally:
            cursor.close()

