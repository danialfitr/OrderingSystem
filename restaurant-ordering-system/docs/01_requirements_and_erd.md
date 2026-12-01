# 01 — Requirements Analysis and ERD

## Problem statement

A small restaurant needs a reliable point-of-sale workflow that lets staff
select a table, record and update its food order, monitor kitchen status, and
accept cash payment. Manual tracking can lead to incorrect quantities, stale
prices, billing errors, and tables that remain marked occupied after payment.
This project uses the supplied MariaDB/MySQL schema as the persistent source
of truth for tables, menu items, orders, staff, and payment records.

## Target users

- **Cashier:** selects a table, maintains its order, records cash payment, and
  prints a receipt.
- **Manager:** signs in to maintain menu items and availability, monitor active
  orders, advance their status, or cancel an order.
- **Course instructor/student:** reviews data modeling, SQL, modular
  programming, validation, and the order lifecycle.

## Functional requirements

| ID | Requirement |
|---|---|
| FR01 | Display restaurant Tables 1-10 with Available or Occupied status and allow direct table-number selection. |
| FR02 | Display Food, Drinks, and Dessert categories and available menu items; search and filter the menu. |
| FR03 | Add menu items to a table order and save the current menu price as `order_items.unit_price`. |
| FR04 | Update a line quantity from 1 through 50 or remove a line; recalculate and persist order totals. |
| FR05 | Create an order on the first item, mark its table Occupied, and load active table orders. |
| FR06 | Calculate subtotal, a 10% discount for subtotal over RM 50, 6% tax after discount, and total. |
| FR07 | Accept cash only when `cash_paid >= total`; save change, mark Paid, set `paid_at`, and release the table when no active unpaid order remains. |
| FR08 | Support Pending, Preparing, Served, Paid, and Cancelled order states. Paid is reached by the payment operation. |
| FR09 | Authenticate the seeded manager using SHA-256 and enforce cashier/manager roles for staff operations. |
| FR10 | Let managers add/edit menu items, toggle availability, delete items not referenced by orders, advance active order status, or cancel active orders. |
| FR11 | Show a payment receipt with order number, table, time, line items, bill, cash received, and change; support printing. |
| FR12 | Reject invalid table IDs, missing/non-numeric inputs, unknown or unavailable menu items, empty payment, and insufficient cash with a clear error. |

## Input / Process / Output (IPO)

| Input | Process | Output |
|---|---|---|
| Table number 1-10 | Find and load latest active order for that table | Table status and current cart |
| Item ID and quantity | Validate; lock table/order; snapshot menu price; insert/update line; recalculate totals | Updated order and bill |
| New quantity or remove action | Validate line belongs to an active order; update/delete line | Refreshed cart and totals |
| Manager credentials | Hash submitted password with SHA-256 and compare safely to `users.password_hash` | Signed-in username and role, or an authentication error |
| Menu fields / availability | Manager permission check and validation; parameterized insert/update | Updated catalog |
| Order status | Manager role and lifecycle transition check | New order state and possibly released table |
| Cash amount | Recalculate current bill; require cash >= total; save payment and change | Paid order, released table where applicable, printable receipt |

## Database schema / ERD

The schema has the six specified entities. `restaurant_tables.qr_token` remains
in the database for schema compatibility only; no application query or UI
depends on it.

```mermaid
erDiagram
    CATEGORIES ||--o{ MENU_ITEMS : classifies
    RESTAURANT_TABLES ||--o{ ORDERS : seats
    ORDERS ||--|{ ORDER_ITEMS : contains
    MENU_ITEMS ||--o{ ORDER_ITEMS : selected_as
    USERS {
        INT user_id PK
        VARCHAR username UK
        CHAR password_hash
        ENUM role
    }
    CATEGORIES {
        INT category_id PK
        VARCHAR name UK
    }
    MENU_ITEMS {
        INT item_id PK
        INT category_id FK
        VARCHAR name
        DECIMAL price
        TINYINT is_available
    }
    RESTAURANT_TABLES {
        INT table_id PK
        INT table_number UK
        VARCHAR qr_token UK
        ENUM status
    }
    ORDERS {
        INT order_id PK
        INT table_id FK
        ENUM status
        DECIMAL subtotal
        DECIMAL discount
        DECIMAL tax
        DECIMAL total
        DECIMAL cash_paid
        DECIMAL change_given
        DATETIME created_at
        DATETIME paid_at
    }
    ORDER_ITEMS {
        INT order_item_id PK
        INT order_id FK
        INT item_id FK
        INT quantity
        DECIMAL unit_price
        DECIMAL line_total
    }
```

## Constraints and limitations

- Table numbers are limited to the seeded range 1-10.
- Item quantities are whole numbers 1-50 per order line.
- The selected order lifecycle uses one latest active order per selected table;
  active states are Pending, Preparing, and Served.
- No service charge is included because there is no service-charge column or
  requested rule in this database-backed specification.
- Menu prices are aligned to the currently supplied `restaurant_db`; the brief
  supplies item names but no prices.
- SHA-256 is required to match the supplied 64-character hash column; it is
  not a production-grade password hashing scheme.
- This project does not provide inventory, online payment, table reservations,
  user registration, or historical reporting screens.
