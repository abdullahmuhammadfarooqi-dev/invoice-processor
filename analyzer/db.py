import os
import psycopg
from analyzer.models import Invoice


def get_connection() -> psycopg.Connection:
    """Reads the DATABASE_URL from the environment and returns a Postgres

    connection using psycopg.connect().
    """
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is not set")
    return psycopg.connect(database_url)


def save_invoice(conn: psycopg.Connection, invoice: Invoice) -> None:
    """Inserts the invoice data into the invoices and invoice_line_items tables.

    Uses parameterized queries and ensures transaction safety (commit on success,
    rollback on failure).
    """
    try:
        with conn.cursor() as cur:
            # Insert invoice and retrieve its auto-generated ID
            cur.execute(
                """
                INSERT INTO invoices (
                    vendor_name,
                    due_date,
                    calculated_total,
                    listed_total,
                    math_valid,
                    source_file
                ) VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    invoice.vendor_name,
                    invoice.due_date,
                    invoice.calculated_total,
                    invoice.listed_total,
                    invoice.is_math_valid,
                    invoice.source_file,
                ),
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("Failed to retrieve generated invoice ID")
            invoice_id = row[0]

            # Insert all associated line items
            for item in invoice.line_items:
                cur.execute(
                    """
                    INSERT INTO invoice_line_items (
                        invoice_id,
                        description,
                        amount
                    ) VALUES (%s, %s, %s)
                    """,
                    (invoice_id, item.description, item.amount),
                )
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
