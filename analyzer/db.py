import os
import psycopg2

def get_connection():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is not set")
    return psycopg2.connect(database_url)

def save_invoice(
    conn, 
    invoice, 
    calculated_total: float,
    math_valid: bool,
    source_file: str = 'API_Request', 
    prompt_version: str = 'v1'
) -> None:
    try:
        with conn.cursor() as cur:
            # Insert main invoice
            cur.execute(
                """
                INSERT INTO invoices (
                    vendor_name, due_date, calculated_total, listed_total,
                    math_valid, source_file, prompt_version
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    invoice.vendor_name,
                    invoice.due_date,
                    calculated_total,
                    invoice.listed_total,
                    math_valid,
                    source_file,
                    prompt_version,
                ),
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("Failed to retrieve generated invoice ID")
            invoice_id = row[0]

            # Insert line items using our restored loop
            for item in invoice.line_items:
                cur.execute(
                    """
                    INSERT INTO invoice_line_items (
                        invoice_id, description, amount
                    ) VALUES (%s, %s, %s)
                    """,
                    (invoice_id, item.description, item.amount),
                )
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e