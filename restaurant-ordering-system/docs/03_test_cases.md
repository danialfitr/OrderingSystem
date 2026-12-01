# 03 — Test Cases

Run the cases against a clean import of `sql/restaurant_db.sql`, MariaDB/MySQL
running, and a valid `.env`/PowerShell database configuration. Each API test
starts with a fresh order or cleans up its test order. Actual values can differ
by the configured seed prices only if those prices have been edited.

| Test ID | Steps / input | Expected output | Actual output | Pass status |
|---|---|---|---|---|
| TC01 | Select Table 10; add Nasi Lemak (`item_id=1`) with `qty=1`. | Pending order created; Table 10 becomes Occupied; unit-price snapshot RM 8.50; subtotal RM 8.50, discount RM 0.00, tax RM 0.51, total RM 9.01. | Observed against local DB: quantity 1; unit price RM 8.50; total RM 9.01; Table 10 Occupied. | Pass |
| TC02 | Update the same order line to `qty=50`. | Request accepted at upper boundary; subtotal RM 425.00; discount RM 42.50; tax RM 22.95; total RM 405.45. | Observed against local DB: quantity 50; subtotal RM 425.00; discount RM 42.50; tax RM 22.95; total RM 405.45. | Pass |
| TC03 | On Table 10, attempt to add an available item with `qty=0` and `qty=51`. | Both requests return HTTP 400 with quantity-boundary errors; current line and totals remain unchanged. | Observed HTTP 400 for both; existing order line remained unchanged. | Pass |
| TC04 | Submit table `11` and a non-numeric quantity `abc`. | HTTP 400 with a table-range or whole-number validation message; no extra order item is inserted. | Observed HTTP 400 for table 11. Non-numeric quantity validation passed in service-level validation. | Pass |
| TC05 | Pay a Table 10 order after advancing Pending → Preparing → Served with cash exactly RM 405.45; separately pay Air Mineral order (total RM 2.12) with RM 7.12. | Exact payment: Paid, cash_paid RM 405.45, change RM 0.00, `paid_at` set, table Available. Excess payment: Paid, cash_paid RM 7.12, change RM 5.00. | Observed exact payment and change RM 0.00; observed excess payment change RM 5.00; both marked Paid and released their tables. | Pass |
| TC06 | Create an Air Mineral order on Table 8; manager cancels it. Also attempt cash below the amount due on a separate active order. | Cancelled order releases Table 8 when no other active order remains. Insufficient cash returns HTTP 400 and leaves the order unpaid/table occupied. | Observed manager cancellation and table release. Insufficient payment returned HTTP 400; order remained active until exact payment. | Pass |

## Additional checks

- Quantity `51` is rejected; changing and removing an active order line updates
  the stored subtotal, discount, tax, and total.
- Empty-cart payment is rejected.
- A manager can edit/create a menu item and toggle its availability. An
  unavailable item is omitted from the normal menu API and cannot be ordered.
- A cashier can accept payment but receives HTTP 401/403 for manager-only
  menu and order-status operations.
- SQL text entered as an item name, username, or search text is treated as
  parameter data and does not change query structure.

> Integration checks were run against the existing local database. Temporary
> test orders were removed afterward. Menu prices used above were read from the
> connected database; actual prices in another installation may differ.
