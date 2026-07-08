import datetime
import os
from analyzer.models import Invoice, LineItem


def parse_invoice_file(filepath: str) -> Invoice:
    """Reads a text file and parses out the Vendor Name, Due Date, Listed Total, and all Line Items.

    Raises a specific ValueError if any field is missing or format is invalid.
    """
    if not os.path.exists(filepath):
        raise ValueError(f"File not found: {filepath}")

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        raise ValueError(f"Failed to read file {filepath}: {str(e)}")

    lines = [line.strip() for line in content.splitlines()]
    lines = [line for line in lines if line]

    if not lines:
        raise ValueError(f"Failed to parse {filepath}: File is empty")

    vendor_line = None
    due_date_line = None
    line_items_header_idx = None
    total_line = None

    for i, line in enumerate(lines):
        if line.startswith("Vendor:"):
            vendor_line = line
        elif line.startswith("Due Date:"):
            due_date_line = line
        elif line.startswith("Line Items:"):
            line_items_header_idx = i
        elif line.startswith("Total:"):
            total_line = line

    if not vendor_line:
        raise ValueError(f"Failed to parse {filepath}: missing 'Vendor:' line")
    if not due_date_line:
        raise ValueError(f"Failed to parse {filepath}: missing 'Due Date:' line")
    if line_items_header_idx is None:
        raise ValueError(
            f"Failed to parse {filepath}: missing 'Line Items:' section"
        )
    if not total_line:
        raise ValueError(f"Failed to parse {filepath}: missing 'Total:' line")

    # Parse Vendor Name
    vendor_name = vendor_line[len("Vendor:") :].strip()
    if not vendor_name:
        raise ValueError(f"Failed to parse {filepath}: empty vendor name")

    # Parse Due Date
    due_date_str = due_date_line[len("Due Date:") :].strip()
    try:
        parsed_date = datetime.date.fromisoformat(due_date_str)
    except ValueError:
        raise ValueError(
            f"Failed to parse {filepath}: invalid due date format '{due_date_str}' (expected YYYY-MM-DD)"
        )

    # Parse Listed Total
    total_str = total_line[len("Total:") :].strip()
    if total_str.startswith("$"):
        total_str_clean = total_str[1:].strip()
    else:
        total_str_clean = total_str

    try:
        listed_total = float(total_str_clean)
    except ValueError:
        raise ValueError(
            f"Failed to parse {filepath}: invalid listed total '{total_str}'"
        )

    # Find the index of the total line in filtered non-empty lines
    try:
        total_line_idx = lines.index(total_line)
    except ValueError:
        raise ValueError(
            f"Failed to parse {filepath}: total line missing in structured content"
        )

    if total_line_idx <= line_items_header_idx + 1:
        raise ValueError(
            f"Failed to parse {filepath}: no line items found in 'Line Items:' section"
        )

    line_items = []
    for idx in range(line_items_header_idx + 1, total_line_idx):
        line = lines[idx]
        if ":" not in line:
            raise ValueError(
                f"Failed to parse {filepath}: invalid line item format '{line}'"
            )

        desc, amt_str = line.rsplit(":", 1)
        desc = desc.strip()
        amt_str = amt_str.strip()

        if amt_str.startswith("$"):
            amt_str_clean = amt_str[1:].strip()
        else:
            amt_str_clean = amt_str

        try:
            amount = float(amt_str_clean)
        except ValueError:
            raise ValueError(
                f"Failed to parse {filepath}: invalid line item amount '{amt_str}' in line '{line}'"
            )

        if not desc:
            raise ValueError(
                f"Failed to parse {filepath}: empty line item description in line '{line}'"
            )

        line_items.append(LineItem(description=desc, amount=amount))

    return Invoice(
        vendor_name=vendor_name,
        due_date=parsed_date,
        listed_total=listed_total,
        line_items=line_items,
        source_file=os.path.basename(filepath),
    )


def process_all_invoices(directory: str) -> list[Invoice]:
    """Iterates through all .txt files in the given directory,

    calls parse_invoice_file on each, and returns a list of all
    successfully parsed Invoice objects.
    """
    if not os.path.isdir(directory):
        raise ValueError(f"Directory not found: {directory}")

    invoices = []
    # Sort files to process them in a deterministic order
    for filename in sorted(os.listdir(directory)):
        if filename.endswith(".txt"):
            filepath = os.path.join(directory, filename)
            invoices.append(parse_invoice_file(filepath))

    return invoices
