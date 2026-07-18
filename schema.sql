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