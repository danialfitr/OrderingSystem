# 02 — System Design, Flowchart, and Pseudocode

## Architecture

```text
Browser: semantic HTML + responsive CSS + vanilla JavaScript
    │ JSON requests and responses
    ▼
Flask application (src/app.py)
    ├── auth.py           SHA-256 authentication and role checks
    ├── menu_service.py   category and menu-item queries/manager writes
    ├── order_service.py  table locks, order lifecycle, item persistence
    ├── billing_service.py Decimal totals, payment, and table release
    └── db.py             parameterized MariaDB/MySQL connections
    │
    ▼
restaurant_db: categories, menu_items, restaurant_tables,
               orders, order_items, users
```

SQL statements use `%s` parameters for user-controlled data. Transactions
commit together on success and roll back on failed validation or database
errors. The first add-item operation creates a Pending order and sets that
table Occupied. Paying or cancelling closes the active order and releases the
table only when no other active unpaid order remains.

## Order state flow

```mermaid
flowchart TD
    A([Start]) --> B[Load menu and table statuses]
    B --> C[Select table by number 1-10]
    C --> D{Valid existing table?}
    D -->|No| E[Show table validation error]
    E --> C
    D -->|Yes| F[Load latest active order]
    F --> G[Add, update, or remove menu items]
    G --> H{Input valid and menu item available?}
    H -->|No| I[Return clear error; roll back transaction]
    I --> G
    H -->|Yes| J[Persist order item with unit-price snapshot]
    J --> K[Recalculate subtotal, discount, tax, and total]
    K --> L{Manager status action?}
    L -->|Preparing or Served| M[Validate and save next order status]
    M --> G
    L -->|Cancel| N[Mark Cancelled; release table if no active order]
    N --> O([Order closed])
    L -->|Take payment| P{Staff signed in and cart non-empty?}
    P -->|No| I
    P -->|Yes| Q{Cash received >= total?}
    Q -->|No| R[Show insufficient-cash message]
    R --> P
    Q -->|Yes| S[Save cash and change; mark Paid and set paid_at]
    S --> T[Release table if no active unpaid order]
    T --> U[Show and print receipt]
    U --> O
```

## Pseudocode

### Select a table and add a menu item

```text
FUNCTION add_item(table_number, item_id, quantity):
    VALIDATE table_number is an integer from 1 through 10
    VALIDATE item_id is a positive integer
    VALIDATE quantity is an integer from 1 through 50

    BEGIN TRANSACTION
    LOCK the restaurant_tables row for table_number
    IF table does not exist:
        ROLLBACK and return a clear error

    LOCK menu_items row for item_id
    IF item does not exist or is_available is false:
        ROLLBACK and return "That menu item is not available"

    LOCK the table's latest Pending, Preparing, or Served order
    IF no active order exists:
        INSERT a Pending order with zero totals
        UPDATE table status to Occupied

    IF this item already exists on the order:
        new_quantity = stored quantity + requested quantity
        IF new_quantity > 50:
            ROLLBACK and return a quantity-boundary error
        UPDATE quantity and line_total using the saved unit_price
    ELSE:
        INSERT order_items with unit_price = current menu_items.price
        INSERT line_total = unit_price * quantity

    RECOMPUTE order totals and UPDATE orders
    COMMIT
    RETURN current table order and bill
```

### Calculate bill and payment

```text
FUNCTION calculate_bill(order_lines):
    subtotal = sum(each saved line_total)
    IF subtotal > RM 50.00:
        discount = round_half_up(subtotal * 10%, 2 decimal places)
    ELSE:
        discount = RM 0.00
    taxable_amount = subtotal - discount
    tax = round_half_up(taxable_amount * 6%, 2 decimal places)
    total = taxable_amount + tax
    RETURN subtotal, discount, tax, total

FUNCTION pay_order(order_id, cash_paid):
    VALIDATE cash_paid is a finite numeric amount
    BEGIN TRANSACTION and LOCK order
    IF order is not Pending, Preparing, or Served:
        ROLLBACK and return "Only an active unpaid order can be paid"
    IF order has no items:
        ROLLBACK and return "Cannot check out an empty order"

    bill = calculate_bill(saved order lines)
    IF cash_paid < bill.total:
        ROLLBACK and return required cash amount

    change_given = cash_paid - bill.total
    UPDATE orders with bill, cash_paid, change_given,
           status = Paid, paid_at = NOW()
    IF no other active unpaid order exists for this table:
        UPDATE restaurant_tables.status = Available
    COMMIT and return the itemized receipt
```

### Manager order-status transition

```text
FUNCTION update_status(user, order, next_status):
    REQUIRE user.role = manager
    IF order.status = Pending AND next_status is Preparing or Cancelled:
        allow transition
    ELSE IF order.status = Preparing AND next_status is Served or Cancelled:
        allow transition
    ELSE IF order.status = Served AND next_status is Cancelled:
        allow transition
    ELSE:
        return "Invalid order status transition"

    SAVE next_status
    IF next_status = Cancelled:
        release table only if no active unpaid order remains
```

## Programming fundamentals

- **Constants:** database settings, currency, tax/discount rules, quantity
  bounds, and order states are defined in `src/config.py`.
- **Data types:** dictionaries represent configuration and API rows; lists hold
  menu categories and order lines; strings represent names and statuses;
  integers represent identifiers and quantities; `Decimal` represents money;
  booleans represent availability and permission outcomes.
- **Conditionals:** validate inputs, discount eligibility, order statuses,
  availability, and user roles.
- **Loops:** iterate order lines and menu items to calculate and render totals.
- **Parameterized SQL:** every query with user-controlled values binds them
  through MySQL Connector `%s` parameters.
- **Functions/modules:** database, authentication, menu, order, billing, and
  HTTP responsibilities are separated into focused modules.
