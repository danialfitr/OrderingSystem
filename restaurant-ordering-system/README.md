# Restaurant Ordering & Table Management System

A CSF21803 undergraduate project using Python, Flask, vanilla JavaScript, and
MariaDB/MySQL. Supports QR-token customer ordering (`/customer?token=...`) with
per-device order isolation, a live Kitchen Display (`/kitchen`), and a Staff
Counter POS (`/`) for cashiers and managers.

## Features

- QR-token customer ordering (`/customer?token=<qr_token>`) with per-device
  order isolation (`orders.device_token` + HttpOnly session cookie) so each
  phone only sees and modifies its own order, with live 5-second status polling.
- Dedicated Kitchen Display (`/kitchen`) for `kitchen` and `manager` roles
  showing table number, items, quantities, `Hot`/`Cold` temperature, food notes,
  order time, and `Pending` → `Preparing` → `Served` workflow.
- Staff POS (`/`) for `cashier` and `manager` roles with Tables 1–10 status,
  item notes, cash payment with change calculation, and printable receipt.
- Menu category filters, name search, item photos, and availability-aware cards.
- Manager login, menu add/edit/availability controls, table QR link viewer, and
  active order cancellation/status controls.
- Transactional order/payment changes and parameterized SQL statements.
- Quantity limits of 1 through 50, validation messages, and server-side billing.

## Project structure

```text
restaurant-ordering-system/
├── README.md
├── requirements.txt
├── sql/restaurant_db.sql
├── docs/
│   ├── 01_requirements_and_erd.md
│   ├── 02_system_design_flowchart_pseudocode.md
│   └── 03_test_cases.md
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── db.py
│   ├── auth.py
│   ├── menu_service.py
│   ├── order_service.py
│   ├── billing_service.py
│   └── app.py
├── static/css/style.css
├── static/js/app.js
└── templates/index.html
```

## Database schema and seed notes

`sql/restaurant_db.sql` creates the six tables and their foreign keys, then
seeds the three categories, the 15 named menu items, Tables 1-10 with unique
`qr_token` values (`tbl-01-...` through `tbl-10-...`), and three uniform staff
accounts (`manager`, `cashier`, `kitchen` — all using password `password123`).
On startup (and on first request), `src/schema_sync.py` also automatically
creates `restaurant_db` if missing, adds any new columns/indexes, updates the
`users.role` enum, syncs table `qr_token` values, and ensures the uniform staff
accounts exist—so XAMPP MySQL and teammates pulling from Git stay in sync
without manual SQL imports (disable via `AUTO_MIGRATE_DB=false` if needed).
Change all default passwords and `RESTAURANT_SECRET_KEY` before production deployment.

## Billing rules

- `subtotal` is the sum of saved `line_total` values.
- A 10% discount is applied only when subtotal is greater than RM 50.00.
- Tax is 6% of subtotal after discount; there is no service charge in the
  requested database schema.
- Monetary calculations use decimal arithmetic and round half-up to cents.
- Payment is accepted only when cash received is at least the calculated total.
- `change_given` is cash received minus total. A successful payment marks the
  order Paid, sets `paid_at = NOW()`, and makes the table Available if no other
  Pending, Preparing, or Served order remains on it.

## Setup on Windows

1. Install MariaDB or MySQL Server and ensure its service is running. Have a
   database account with permission to create `restaurant_db` and its tables.
2. Open **Command Prompt** in the project folder and import the schema:

   ```bat
   mysql -u root -p < sql\restaurant_db.sql
   ```

   If `mysql.exe` is not on `PATH`, use its full path, for example:
   `C:\Program Files\MariaDB 11.4\bin\mysql.exe -u root -p < sql\restaurant_db.sql`.
3. In PowerShell, from the `restaurant-ordering-system` folder, create the
   virtual environment and install dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```
4. Configure the database account in the same PowerShell window. For a local
   root account with a password:

   ```powershell
   $env:DB_HOST = "127.0.0.1"
   $env:DB_PORT = "3306"
   $env:DB_USER = "root"
   $env:DB_PASSWORD = "your-local-database-password"
   $env:DB_NAME = "restaurant_db"
   $env:RESTAURANT_SECRET_KEY = "replace-with-a-long-random-secret"
   ```

   For a local database account with no password, set
   `$env:DB_PASSWORD = ""`. Environment variables are used so credentials are
   not stored in source files.
5. Start the server:

   ```powershell
   python -m src.app
   ```

6. Open <http://127.0.0.1:5000> for Staff POS, <http://127.0.0.1:5000/kitchen>
   for Kitchen Display, or <http://127.0.0.1:5000/customer?token=tbl-01-9f4a2c8e>
   for Customer QR ordering. Seeded staff accounts (all password `password123`):
   `manager`, `cashier`, `kitchen`. Stop the local server with `Ctrl+C`.

## Free online demo deployment (Render + TiDB Cloud Starter)

The local MariaDB at `127.0.0.1` is not reachable by an online web service.
For a free coursework demo, use a hosted MySQL-compatible database such as
[TiDB Cloud Starter](https://www.pingcap.com/tidb-cloud-pricing/) and a free
[Render Web Service](https://render.com/docs/free). Do not select Render
PostgreSQL unless you also migrate the application's database code. Free
Render services sleep after 15 minutes without traffic and can take about a
minute to wake; this setup is for demos, not a production restaurant.

1. Create a TiDB Cloud Starter instance. In its **Connect** dialog, select a
   public connection and note the host, port, generated username, and password.
   The TiDB user name may include a required instance prefix. TiDB requires
   TLS; download the ISRG Root X1 certificate from
   <https://letsencrypt.org/certs/isrgrootx1.pem>.
2. From the project folder in Command Prompt, import the schema and demo seed
   data into TiDB. Replace the placeholders with the values from TiDB:

   ```bat
   mysql --host=<tidb-host> --port=<tidb-port> --user=<tidb-user> --password --ssl-mode=VERIFY_IDENTITY --ssl-ca="C:\path\to\isrgrootx1.pem" < sql\restaurant_db.sql
   ```

3. Push this project folder to a GitHub repository. The `.gitignore` excludes
   local virtual environments, Python cache files, and `.env` secrets.
4. In Render, choose **New > Web Service**, connect the GitHub repository,
   select the project folder as **Root Directory** if the repository contains
   it in a subfolder, then set:

   | Render setting | Value |
   | --- | --- |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `gunicorn src.app:app --bind 0.0.0.0:$PORT` |
   | Instance type | Free |

5. Add these environment variables in the Render service's **Environment**
   settings. Never commit their values to GitHub.

   | Variable | Value |
   | --- | --- |
   | `DB_HOST` | TiDB host from **Connect** |
   | `DB_PORT` | TiDB port from **Connect** |
   | `DB_USER` | TiDB generated user name |
   | `DB_PASSWORD` | TiDB generated password |
   | `DB_NAME` | `restaurant_db` |
   | `DB_SSL_CA` | `/etc/ssl/certs/ca-certificates.crt` |
   | `SESSION_COOKIE_SECURE` | `true` |
   | `RESTAURANT_SECRET_KEY` | A long, random, unique secret |

6. Deploy and open the `onrender.com` URL shown by Render. Before sharing it,
   replace the demo `manager` password (`admin123`) with a unique one. The
   required SHA-256 password scheme is coursework-only and is not suitable for
   a real public restaurant system.

TiDB Cloud Starter currently includes a limited free monthly allowance; check
the provider's pricing and usage dashboard before deployment. Avoid loading
real customer or payment information into this educational demo.

## Development and security notes

- The Flask built-in server is for local coursework only. Use a production
  WSGI server and disable debug mode before deployment.
- The specified schema uses SHA-256 password hashes. This is implemented as
  required for the course integration but is not a suitable password storage
  scheme for a real production system; use a salted adaptive password hash
  such as Argon2id or scrypt in a production redesign.
- Do not commit credentials or production secret keys. Use a least-privilege
  MariaDB account for an actual deployment.
- SQL data is parameterized through `mysql-connector-python`; user-supplied
  values are never interpolated into SQL statements.
