import logging
import os
import sys
from dotenv import load_dotenv

# Set up logging at the very top
logging.basicConfig(
    filename="analyzer.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

# Ensure environment variables are loaded
load_dotenv()

from .db import get_connection, save_invoice
from .logic import process_all_invoices


def main() -> None:
    # Read the target directory from the command line arguments
    if len(sys.argv) < 2:
        logging.error("Missing target directory argument.")
        sys.exit(1)

    directory = sys.argv[1]

    # Process all invoices in the given directory
    try:
        invoices = process_all_invoices(directory)
    except ValueError as e:
        logging.error(f"Failed to process invoices: {str(e)}")
        sys.exit(1)

    logging.info(f"Successfully found and parsed {len(invoices)} files.")

    # Establish database connection
    try:
        conn = get_connection()
    except Exception as e:
        logging.error(f"Database connection failed: {str(e)}")
        sys.exit(1)

    try:
        # Loop through each parsed invoice
        for invoice in invoices:
            # If math validation fails, log a WARNING
            if not invoice.is_math_valid:
                discrepancy = abs(invoice.calculated_total - invoice.listed_total)
                logging.warning(
                    f"Math validation discrepancy detected in {invoice.source_file}: "
                    f"Listed total is {invoice.listed_total}, calculated total is {invoice.calculated_total} "
                    f"(Discrepancy: {discrepancy:.2f})"
                )

            # Attempt to save the invoice to the database
            try:
                save_invoice(conn, invoice)
                logging.info(f"Successfully saved {invoice.source_file} to database.")
            except Exception as e:
                # Log error and continue to the next file
                logging.error(
                    f"Failed to save {invoice.source_file} to database: {str(e)}"
                )
    finally:
        # Close connection
        conn.close()


if __name__ == "__main__":
    main()
