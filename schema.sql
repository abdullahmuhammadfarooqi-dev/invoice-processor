DROP TABLE IF EXISTS invoice_line_items;
DROP TABLE IF EXISTS invoices;

CREATE TABLE invoices (
    id SERIAL PRIMARY KEY,
    vendor_name VARCHAR(255) NOT NULL,
    due_date DATE NOT NULL,
    calculated_total NUMERIC(10, 2) NOT NULL,
    listed_total NUMERIC(10, 2) NOT NULL,
    math_valid BOOLEAN NOT NULL,
    source_file VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    prompt_version VARCHAR(50) NOT NULL DEFAULT 'v1'
);

CREATE TABLE invoice_line_items (
    id SERIAL PRIMARY KEY,
    invoice_id INT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    description VARCHAR(255) NOT NULL,
    amount NUMERIC(10, 2) NOT NULL
);
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id SERIAL PRIMARY KEY,
    document_name VARCHAR(255) NOT NULL,
    chunk_index INT NOT NULL,
    content TEXT NOT NULL,
    embedding vector(1536)
);
-- Incoming Webhook Events Tracking
CREATE TABLE IF NOT EXISTS events (
    id SERIAL PRIMARY KEY,
    idempotency_key VARCHAR(255) UNIQUE NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Human-in-the-Loop Pending Actions Gateway
CREATE TABLE IF NOT EXISTS pending_actions (
    id SERIAL PRIMARY KEY,
    invoice_id INT REFERENCES invoices(id) ON DELETE CASCADE,
    action_type VARCHAR(100) NOT NULL DEFAULT 'payment_recommendation',
    payload JSONB NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending', -- pending, approved, rejected, sending, sent
    idempotency_key VARCHAR(255) UNIQUE NOT NULL,
    send_id UUID UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    decided_at TIMESTAMP,
    sent_at TIMESTAMP
);