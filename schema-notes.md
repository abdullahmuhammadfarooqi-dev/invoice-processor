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
* `prompt_version`: VARCHAR(50) DEFAULT 'v1'

## Table 2: invoice_line_items
* `id`: SERIAL PRIMARY KEY
* `invoice_id`: INT FOREIGN KEY REFERENCES invoices(id) ON DELETE CASCADE
* `description`: VARCHAR(255)
* `amount`: NUMERIC(10, 2)

## Table 3: chunks
* `id`: SERIAL PRIMARY KEY
* `document_name`: VARCHAR(255) NOT NULL
* `chunk_index`: INT NOT NULL
* `content`: TEXT NOT NULL
* `embedding`: vector(1536)

## Table 4: events
* `id`: SERIAL PRIMARY KEY
* `idempotency_key`: VARCHAR(255) UNIQUE NOT NULL
* `payload`: JSONB NOT NULL
* `created_at`: TIMESTAMP DEFAULT CURRENT_TIMESTAMP

## Table 5: pending_actions
* `id`: SERIAL PRIMARY KEY
* `invoice_id`: INT FOREIGN KEY REFERENCES invoices(id) ON DELETE CASCADE
* `action_type`: VARCHAR(100) NOT NULL DEFAULT 'payment_recommendation'
* `payload`: JSONB NOT NULL
* `status`: VARCHAR(50) NOT NULL DEFAULT 'pending' (pending, approved, rejected, sending, sent)
* `idempotency_key`: VARCHAR(255) UNIQUE NOT NULL
* `send_id`: UUID UNIQUE NOT NULL
* `created_at`: TIMESTAMP DEFAULT CURRENT_TIMESTAMP
* `decided_at`: TIMESTAMP
* `sent_at`: TIMESTAMP