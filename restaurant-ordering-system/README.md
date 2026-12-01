# Restaurant Ordering & Table Management System

A CSF21803 undergraduate project using Python, Flask, vanilla JavaScript, and
MariaDB/MySQL. Staff choose a table directly by table number, add menu items,
track the table's order, accept cash, and manage menu availability and order
status. There is no QR code or QR-token workflow.

## Features

- Direct selection of Tables 1 through 10 and live Available/Occupied status.
- Menu category filters, name search, and availability-aware menu cards.
- Persistent MariaDB orders with quantity changes, item removal, and price
  snapshots at the time each item is added.
- Manager login, menu add/edit/availability controls, and active order status
  controls.
- Cashier or manager payment with change calculation and printable receipt.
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

`sql/restaurant_db.sql` creates the requested six tables and their foreign keys
with the specified column names and data types, then seeds the three
categories, the 15 named menu items, Tables 1-10, and the manager account.
Example menu prices are used because individual prices were not provided in
the project brief. `qr_token` exists only to satisfy the supplied table schema;
the application does not select, display, generate, or use QR tokens.

The seed menu prices/categories match the currently supplied
`restaurant_db` values; the brief specifies menu names but not prices.
The manager seed hash in the brief corresponds to password `admin123`.
Change it and the session secret before deployment. An optional cashier can be
created from the MariaDB prompt, for example:

```sql
INSERT INTO users (username, password_hash, role)
VALUES ('cashier1', SHA2('cashier123', 256), 'cashier');
```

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

6. Open <http://127.0.0.1:5000>. Sign in using the manager account:
   username `manager`, password `admin123`. Stop the local server with
   `Ctrl+C`.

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
