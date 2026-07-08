# Invoice Processor Architecture

**Package Name:** `analyzer/`

## Files & Responsibilities
1. `models.py`: Contains strictly stateless data classes (e.g., `Invoice`, `LineItem`).
2. `logic.py`: Contains the pure functions that read the `.txt` files, parse strings into models, and validate the math.
3. `db.py`: Contains all PostgreSQL database interactions (inserts, connections). Uses strictly parameterized queries.
4. `__main__.py`: The CLI entry point. Coordinates reading files, passing them to logic, and saving them via db.

## Import Rules (Strict One-Way)
* `__main__.py` imports from `logic.py`, `models.py`, and `db.py`.
* `logic.py` imports from `models.py`.
* `db.py` imports from `models.py`.
* `models.py` imports NOTHING from our project.