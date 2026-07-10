# Invoice Processor ETL

An end-to-end Python ETL pipeline that extracts unstructured invoice text, validates math and formats, and safely loads the data into a PostgreSQL database.

## Architecture Notes

### 1. The Value of the Data Models
The `Invoice` class (located in `models.py`) earns its keep because it holds both **state** (the parsed text data) and **behavior** (the validation logic). By containing properties like `calculated_total` and `is_math_valid`, the class inherently knows how to audit its own financial integrity. This keeps the parsing logic clean and prevents bad math from sneaking into the database layer.

### 2. AI Engineering Challenges
During development, the Antigravity AI assistant generated excellent syntax, but it lacked architectural boundaries. If left unguided, it defaulted to mixing database connection logic directly into the parsing functions and relying on silent `except: pass` failures. I had to act as the senior engineer, strictly prompting the agent to separate concerns (Models vs. Logic vs. DB) and forcing it to raise specific `ValueError` exceptions for missing fields.