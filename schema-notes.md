# Database Schema Design

## Table 1: invoices
* `id`: SERIAL PRIMARY KEY
* `vendor_name`: VARCHAR(255)
* `due_date`: DATE
* `calculated_total`: NUMERIC(10, 2) (The total we calculate from line items)
* `listed_total`: NUMERIC(10, 2) (The total printed on the text file)
* `math_valid`: BOOLEAN (True if calculated == listed)
* `source_file`: VARCHAR(255)
* `created_at`: TIMESTAMP DEFAULT CURRENT_TIMESTAMP

## Table 2: invoice_line_items
* `id`: SERIAL PRIMARY KEY
* `invoice_id`: INT FOREIGN KEY REFERENCES invoices(id)
* `description`: VARCHAR(255)
* `amount`: NUMERIC(10, 2)