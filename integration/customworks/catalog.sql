-- Minimal disposable schema for the public catalog route only.
CREATE TABLE products (
  id varchar(50) PRIMARY KEY,
  name varchar(255) NOT NULL,
  price numeric(10,2) NOT NULL,
  stock integer NOT NULL,
  status varchar(50) NOT NULL,
  variants text
);
INSERT INTO products VALUES ('cw-demo', 'Exhibit test mug', 250, 12, 'Active', '[]');

-- The backend polls for pending payments every five minutes, even in test mode.
-- Keep this table empty so the job never has a payment to process.
CREATE TABLE orders (
  id varchar(50) PRIMARY KEY,
  date timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
  payment jsonb NOT NULL,
  status varchar(50) NOT NULL,
  CONSTRAINT no_lab_orders CHECK (false)
);
