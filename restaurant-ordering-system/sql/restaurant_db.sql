-- CSF21803 Restaurant Ordering & Table Management System
-- Import this file into MariaDB/MySQL. The application never reads qr_token.
CREATE DATABASE IF NOT EXISTS restaurant_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE restaurant_db;

CREATE TABLE IF NOT EXISTS categories (
  category_id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(50) NOT NULL,
  PRIMARY KEY (category_id),
  UNIQUE KEY uq_categories_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS menu_items (
  item_id INT NOT NULL AUTO_INCREMENT,
  category_id INT NOT NULL,
  name VARCHAR(100) NOT NULL,
  price DECIMAL(8,2) NOT NULL,
  is_available TINYINT(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (item_id),
  KEY idx_menu_items_category (category_id),
  CONSTRAINT fk_menu_items_category
    FOREIGN KEY (category_id) REFERENCES categories (category_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS restaurant_tables (
  table_id INT NOT NULL AUTO_INCREMENT,
  table_number INT NOT NULL,
  qr_token VARCHAR(64) NOT NULL,
  status ENUM('Available','Occupied') NOT NULL DEFAULT 'Available',
  PRIMARY KEY (table_id),
  UNIQUE KEY uq_restaurant_tables_number (table_number),
  UNIQUE KEY uq_restaurant_tables_qr_token (qr_token)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS orders (
  order_id INT NOT NULL AUTO_INCREMENT,
  table_id INT NOT NULL,
  status ENUM('Pending','Preparing','Served','Paid','Cancelled')
    NOT NULL DEFAULT 'Pending',
  subtotal DECIMAL(10,2) NOT NULL,
  discount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  tax DECIMAL(10,2) NOT NULL,
  total DECIMAL(10,2) NOT NULL,
  cash_paid DECIMAL(10,2) NULL,
  change_given DECIMAL(10,2) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  paid_at DATETIME NULL,
  PRIMARY KEY (order_id),
  KEY idx_orders_table_status (table_id, status),
  CONSTRAINT fk_orders_table
    FOREIGN KEY (table_id) REFERENCES restaurant_tables (table_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_items (
  order_item_id INT NOT NULL AUTO_INCREMENT,
  order_id INT NOT NULL,
  item_id INT NOT NULL,
  quantity INT NOT NULL,
  unit_price DECIMAL(8,2) NOT NULL,
  line_total DECIMAL(10,2) NOT NULL,
  note VARCHAR(200) NULL,
  temperature ENUM('Hot','Cold') NULL,
  PRIMARY KEY (order_item_id),
  KEY idx_order_items_order (order_id),
  KEY idx_order_items_item (item_id),
  CONSTRAINT fk_order_items_order
    FOREIGN KEY (order_id) REFERENCES orders (order_id),
  CONSTRAINT fk_order_items_menu_item
    FOREIGN KEY (item_id) REFERENCES menu_items (item_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
  user_id INT NOT NULL AUTO_INCREMENT,
  username VARCHAR(50) NOT NULL,
  password_hash CHAR(64) NOT NULL,
  role ENUM('cashier','manager') NOT NULL,
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_users_username (username)
) ENGINE=InnoDB;

INSERT INTO categories (category_id, name) VALUES
  (1, 'Food'),
  (2, 'Drinks'),
  (3, 'Dessert')
ON DUPLICATE KEY UPDATE category_id = category_id;

INSERT INTO menu_items (item_id, category_id, name, price, is_available) VALUES
  (1, 1, 'Nasi Lemak', 8.50, 1),
  (2, 1, 'Mee Goreng', 7.50, 1),
  (3, 1, 'Chicken Rice', 9.00, 1),
  (4, 1, 'Satay 10 Pieces', 12.00, 1),
  (5, 1, 'Nasi Ayam Penyet', 11.50, 1),
  (6, 1, 'Laksa', 9.50, 1),
  (7, 2, 'Teh Tarik', 3.50, 1),
  (8, 2, 'Milo Ais', 4.50, 1),
  (9, 2, 'Kopi O', 3.00, 1),
  (10, 2, 'Sirap Bandung', 4.00, 1),
  (11, 2, 'Air Mineral', 2.00, 1),
  (12, 3, 'Cendol', 5.50, 1),
  (13, 3, 'ABC', 6.50, 1),
  (14, 3, 'Kuih Seri Muka', 3.00, 1),
  (15, 3, 'Roti Bakar', 4.50, 1)
ON DUPLICATE KEY UPDATE
  item_id = menu_items.item_id;

INSERT INTO restaurant_tables (table_id, table_number, qr_token, status) VALUES
  (1, 1, 'unused-table-seed-01', 'Available'),
  (2, 2, 'unused-table-seed-02', 'Available'),
  (3, 3, 'unused-table-seed-03', 'Available'),
  (4, 4, 'unused-table-seed-04', 'Available'),
  (5, 5, 'unused-table-seed-05', 'Available'),
  (6, 6, 'unused-table-seed-06', 'Available'),
  (7, 7, 'unused-table-seed-07', 'Available'),
  (8, 8, 'unused-table-seed-08', 'Available'),
  (9, 9, 'unused-table-seed-09', 'Available'),
  (10, 10, 'unused-table-seed-10', 'Available')
ON DUPLICATE KEY UPDATE
  table_id = restaurant_tables.table_id;

-- The matching demo password is documented in README.md; change it after first login.
INSERT INTO users (username, password_hash, role) VALUES
  ('manager', '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9', 'manager')
ON DUPLICATE KEY UPDATE
  user_id = users.user_id;
