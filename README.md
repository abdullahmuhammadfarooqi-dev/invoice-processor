# Invoice Processor ETL

An end-to-end Python ETL pipeline that extracts unstructured invoice text, validates math and formats, and safely loads the data into a PostgreSQL database.

## Architecture Notes

### 1. The Value of the Data Models
The `Invoice` class (located in `models.py`) earns its keep because it holds both **state** (the parsed text data) and **behavior** (the validation logic). By containing properties like `calculated_total` and `is_math_valid`, the class inherently knows how to audit its own financial integrity. This keeps the parsing logic clean and prevents bad math from sneaking into the database layer.

### 2. AI Engineering Challenges
During development, the Antigravity AI assistant generated excellent syntax, but it lacked architectural boundaries. If left unguided, it defaulted to mixing database connection logic directly into the parsing functions and relying on silent `except: pass` failures. I had to act as the senior engineer, strictly prompting the agent to separate concerns (Models vs. Logic vs. DB) and forcing it to raise specific `ValueError` exceptions for missing fields.
### Unit Economics & Model Choice
* **Model:** OpenAI `gpt-4o-mini`. I chose this model because it offers high accuracy for strict JSON schema extraction at a fraction of the cost of flagship models, making it ideal for high-volume invoice processing.
* **Single Request Cost:** $0.000057
* **Projected Daily Cost (1,000 requests):** $0.057
* **Projected Monthly Cost (30,000 requests):** $1.71
### Development Notes
One mistake my AI assistant made this week was attempting to write a `try/except` block that would silently fill in a default `date.today()` if date validation failed. I rejected this code because silently filling defaults poisons the database; instead, I enforced strict validation that fails loudly and triggers a retry loop.
### Unit Economics & Model Choice
* **Model:** OpenAI `gpt-4o-mini`. I chose this model because it offers high accuracy for strict JSON schema extraction at a fraction of the cost of flagship models, making it ideal for high-volume invoice processing.
* **Single Request Cost:** $0.000116
* **Projected Daily Cost (1,000 requests):** $0.116
* **Projected Monthly Cost (30,000 requests):** $3.48

### Development Notes
One mistake my AI assistant made this week was attempting to write a `try/except` block that would silently fill in a default `date.today()` if date validation failed. I rejected this code because silently filling defaults poisons the database; instead, I enforced strict validation that fails loudly and triggers a retry loop.