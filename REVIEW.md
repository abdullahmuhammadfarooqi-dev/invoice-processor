# AI Review Log

## 2026-07-10
* **Goal:** Generate the data models and text-parsing logic for the pipeline.
* **What I asked:** I prompted Antigravity to create an `Invoice` dataclass and a `parse_invoice_file` function. 
* **What the AI got wrong:** It wanted to use bare exceptions and silent failures for bad data, and tried to lump database logic into the same file as the parser.
* **What I changed:** I explicitly restricted its architecture. I told it to rely purely on returning objects and raising explicit `ValueError` messages, completely isolating the logic from the database layer.