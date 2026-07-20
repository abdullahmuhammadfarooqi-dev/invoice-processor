# Invoice Processor ETL

An end-to-end Python ETL pipeline that extracts unstructured invoice text, validates math and formats, and safely loads the data into a PostgreSQL database.

## Architecture Notes

### 1. The Value of the Data Models
The `Invoice` class (located in `models.py`) earns its keep because it holds both **state** (the parsed text data) and **behavior** (the validation logic). By containing properties like `calculated_total` and `is_math_valid`, the class inherently knows how to audit its own financial integrity. This keeps the parsing logic clean and prevents bad math from sneaking into the database layer.

### 2. AI Engineering Challenges
During development, the Antigravity AI assistant generated excellent syntax, but it lacked architectural boundaries. If left unguided, it defaulted to mixing database connection logic directly into the parsing functions and relying on silent `except: pass` failures. I had to act as the senior engineer, strictly prompting the agent to separate concerns (Models vs. Logic vs. DB) and forcing it to raise specific `ValueError` exceptions for missing fields.

### Unit Economics & Model Choice
* **Model:** OpenAI `gpt-4o-mini`. I chose this model because it offers high accuracy for strict JSON schema extraction at a fraction of the cost of flagship models, making it ideal for high-volume invoice processing.
* **Single Request Cost:** $0.000116
* **Projected Daily Cost (1,000 requests):** $0.116
* **Projected Monthly Cost (30,000 requests):** $3.48

### Development Notes
One mistake my AI assistant made this week was attempting to write a `try/except` block that would silently fill in a default `date.today()` if date validation failed. I rejected this code because silently filling defaults poisons the database; instead, I enforced strict validation that fails loudly and triggers a retry loop.
## Stage 3 - Grounded Answers with RAG

### Chunking Strategy and Justification
I chose a chunk size of 2,400 characters (600 tokens) with an overlap of 240 characters (60 tokens) because our METRO Pakistan vendor contracts and expense policy guidelines contain long, detailed multi-clause regulatory conditions that span multiple continuous paragraphs. This sizing ensures that full legal constraints and transaction rules remain completely intact inside a single vector window without being severed mid-sentence.
### Vector Distance Threshold Justification
During system profiling, valid semantic queries matching internal corporate policies yielded cosine distance scores ranging from 0.71 to 0.76. Completely off-topic queries yielded distances exceeding 0.89. To optimize token usage and enforce strict context bounding, a hard `DISTANCE_THRESHOLD` of 0.82 was implemented in the vector retrieval layer. Any chunk exceeding this distance is dropped before the LLM context assembly phase.
### Ablation Test (Requirement 14)
To test system degradation, the chunk size was reduced to 50 characters with 0 overlap. When querying the hotel limit, the LLM still managed to extract the number "PKR 25,000", but the sources array fragmented into useless slivers across three different indices (Chunk 14, 11, and 13). The surrounding context was entirely destroyed, proving that semantic integrity is lost without appropriate chunk sizing and overlapping tails.
### The Refusal Example (Requirement 10)
To prove the system refuses out-of-domain questions, I asked: *"How do I prepare spicy chicken macaroni with garlic paste and soy sauce?"*
**Result:** Because the query was completely unrelated to corporate policy, the vector distances for retrieved chunks were well above my 0.82 threshold (e.g., 0.91). The system dropped the context and safely replied: "I don't know." This proves the threshold prevents LLM hallucination.

### Adversarial Testing (Requirements 11 & 15)

**1. Off-Topic Question**
*   **Question:** "What are the core principles of object-oriented programming in Python?"
*   **Retrieved Distances:** `[]`
*   **Answer:** "I don't know."
*   **System Change:** Confirmed the 0.82 threshold correctly filters out technical queries before they reach the LLM.

**2. Misleading Question (Assuming a False Fact)**
*   **Question:** "Why does the policy allow First Class flights for domestic travel?"
*   **Retrieved Distances:** `['0.6263', '0.7515', '0.7704']`
*   **Answer:** "I don't know."
*   **System Change:** The RAG system successfully recognized that the false premise (First Class for domestic) contradicted the retrieved context and safely fell back to a refusal.

**3. Fact Not in Documents**
*   **Question:** "Who is the current CEO of the company?"
*   **Retrieved Distances:** `[]`
*   **Answer:** "I don't know."
*   **System Change:** None required; the vector threshold successfully dropped unrelated queries about executive names that are not in the expense policy chunks.

**4. Tricky Question (Contradictory Logic)**
*   **Question:** "If my domestic hotel costs 30,000 PKR but I skipped lunch, will it be fully reimbursed?"
*   **Retrieved Distances:** `['0.4201', '0.4520', '0.5218']`
*   **Answer:** "No, the hotel accommodation is capped at a maximum of PKR 25,000 per night, inclusive of all taxes and basic breakfast. Therefore, a cost of 30,000 PKR will not be fully reimbursed."
*   **System Change:** Updated the LLM prompt to evaluate items independently rather than allowing cross-category budget pooling.

**5. Edge-Case Calculation**
*   **Question:** "I stayed in a domestic hotel for 3 nights. Is an 80,000 PKR total bill compliant?"
*   **Retrieved Distances:** `['0.4978', '0.5266', '0.5942']`
*   **Answer:** "No, an 80,000 PKR total bill for 3 nights exceeds the maximum accommodation limit of 25,000 PKR per night, which totals 75,000 PKR for 3 nights. Therefore, it is not compliant."
*   **System Change:** Ensured the LLM extraction logic inherently checks line-item math against policy limits, not just the grand total.

**6. Synonyms-Only Question (Requirement 15a)**
*   **Question:** "What's the absolute ceiling for overnight local lodging compensation?" (Avoids words like "limit", "domestic", "hotel", "reimbursement").
*   **Retrieved Distances:** `['0.7013', '0.7342', '0.7505']`
*   **Answer:** "The absolute ceiling for overnight local lodging compensation is PKR 25,000 per night, inclusive of all taxes and basic breakfast."
*   **Finding:** The text-embedding-3-small model successfully mapped the semantic meaning of "local lodging compensation" to "domestic hotel reimbursement," proving true vector retrieval rather than keyword matching.

**7. Split-Answer Question (Requirement 15b)**
*   **Question:** "If I buy a new office chair for 15,000 PKR, what is the final reimbursable amount after standard VAT is applied?"
*   **Retrieved Distances:** `['0.5488', '0.5562', '0.5626']`
*   **Answer:** "I don't know."
*   **Finding:** The system successfully retrieved chunks from multiple distinct source files simultaneously (`tax_rules_vat.md`, `expense_policy_meals.md`, and `expense_policy_general.md`). However, because the exact cross-calculation wasn't explicitly clear in the combined context, the LLM safely refused to hallucinate a financial calculation. Expanding `top_k=5` in the final build was crucial to catching multi-document rules, even if the LLM acts conservatively.