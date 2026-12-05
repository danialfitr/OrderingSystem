-- Migration script for existing restaurant_db installations
-- Adds device_token isolation on orders, kitchen role, table QR tokens, and uniform staff accounts.
USE restaurant_db;

ALTER TABLE orders
  ADD COLUMN device_token VARCHAR(64) NULL AFTER table_id,
  ADD KEY idx_orders_table_device_status (table_id, device_token, status);

ALTER TABLE users
  MODIFY COLUMN role ENUM('cashier','manager','kitchen') NOT NULL;

UPDATE restaurant_tables SET qr_token = CASE table_number
  WHEN 1 THEN 'tbl-01-9f4a2c8e'
  WHEN 2 THEN 'tbl-02-3d7b1e5a'
  WHEN 3 THEN 'tbl-03-6c2f9a1d'
  WHEN 4 THEN 'tbl-04-8e5a3b7c'
  WHEN 5 THEN 'tbl-05-1a9d4f2e'
  WHEN 6 THEN 'tbl-06-5b8c2e9a'
  WHEN 7 THEN 'tbl-07-4f1e7a3c'
  WHEN 8 THEN 'tbl-08-2d6b9c4f'
  WHEN 9 THEN 'tbl-09-7a3c5e1b'
  WHEN 10 THEN 'tbl-10-0e8f4b6d'
  ELSE qr_token
END
WHERE table_number BETWEEN 1 AND 10;

INSERT INTO users (username, password_hash, role) VALUES
  ('manager', 'ef92b778bafe771e89245b89ecbc08a44a4e166c06659911881f383d4473e94f', 'manager'),
  ('cashier', 'ef92b778bafe771e89245b89ecbc08a44a4e166c06659911881f383d4473e94f', 'cashier'),
  ('kitchen', 'ef92b778bafe771e89245b89ecbc08a44a4e166c06659911881f383d4473e94f', 'kitchen')
ON DUPLICATE KEY UPDATE
  password_hash = VALUES(password_hash),
  role = VALUES(role);
