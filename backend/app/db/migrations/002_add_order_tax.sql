-- 002_add_order_tax.sql
-- Persist calculated tax explicitly on orders alongside subtotal, delivery_fee, and total_amount.

ALTER TABLE orders ADD COLUMN tax INTEGER NOT NULL DEFAULT 0 CHECK (tax >= 0);
