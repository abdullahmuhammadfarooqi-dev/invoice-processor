# Invoice Processor ETL

* An end-to-end Python ETL pipeline that extracts unstructured invoice text, validates math and formats, and safely loads the data into a PostgreSQL database.

## Setup Instructions (Cold Start)

* To run this project from a fresh clone, execute the following commands exactly in order:

1. **Environment Variables:**
   ```bash
   cp .env.example .env
   # Open .env and add your OPENAI_API_KEY, DATABASE_URL, and WEBHOOK_SITE_URL
Python Backend Setup:

Bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
Database Migrations:
Execute the schema against your Postgres database to create the required tables:

Bash
psql $DATABASE_URL -f schema.sql
Note: The chunks table must be populated with policy data for the RAG search tool to function properly.

Express Webhook Receiver Setup:
Install dependencies for the Node.js webhook service (in the root directory):

Bash
npm install express body-parser
React Dashboard Setup:

Bash
cd frontend
npm install
cd ..
Running the Application
You need three separate terminal tabs running concurrently to operate the full pipeline:

Terminal 1 (FastAPI Backend):

Bash
source venv/bin/activate  # Windows: venv\Scripts\activate
uvicorn api:app --reload --port 8000
Terminal 2 (Express Webhook Receiver):

Bash
node webhook.js
Terminal 3 (React Dashboard):

Bash
cd frontend
npm run dev
Triggering the Pipeline:
Send a test invoice payload to the webhook receiver using cURL:

Bash
curl -X POST http://localhost:3000/webhook/invoices \
-H "Content-Type: application/json" \
-H "Idempotency-Key: test-uuid-12345" \
-d '{"vendor": "GitHub", "line_items": [{"description": "Copilot", "unit_price": 100, "quantity": 1}], "subtotal": 100, "tax": 0, "total": 100}'
Open http://localhost:5173 in your browser to view the dashboard and approve the pending action.

Architecture Notes
1. The Value of the Data Models
The Invoice class (located in models.py) earns its keep because it holds both state (the parsed text data) and behavior (the validation logic). By containing properties like calculated_total and is_math_valid, the class inherently knows how to audit its own financial integrity. This keeps the parsing logic clean and prevents bad math from sneaking into the database layer.

2. AI Engineering Challenges
During development, the Antigravity AI assistant generated excellent syntax, but it lacked architectural boundaries. If left unguided, it defaulted to mixing database connection logic directly into the parsing functions and relying on silent except: pass failures. I had to act as the senior engineer, strictly prompting the agent to separate concerns (Models vs. Logic vs. DB) and forcing it to raise specific ValueError exceptions for missing fields.

Unit Economics & Model Choice
Model: OpenAI gpt-4o-mini. I chose this model because it offers high accuracy for strict JSON schema extraction at a fraction of the cost of flagship models, making it ideal for high-volume invoice processing.

Single Request Cost: $0.000116

Projected Daily Cost (1,000 requests): $0.116

Projected Monthly Cost (30,000 requests): $3.48
**SDK vs Raw HTTP Loop:**
Before utilizing the OpenAI SDK, the agentic loop was built against raw `httpx` POST requests. Transitioning to the SDK provided immense value by automatically serializing/deserializing nested JSON payloads, cleanly abstracting the exact block-types required for `tool_use`, and natively mapping the `tool_call_id` back to the assistant's request. It also handles connection pooling and provides built-in mechanisms for streaming, saving significant boilerplate compared to raw HTTP handling.

Development Notes
One mistake my AI assistant made this week was attempting to write a try/except block that would silently fill in a default date.today() if date validation failed. I rejected this code because silently filling defaults poisons the database; instead, I enforced strict validation that fails loudly and triggers a retry loop.

Stage 3 - Grounded Answers with RAG
Chunking Strategy and Justification
I chose a chunk size of 2,400 characters (600 tokens) with an overlap of 240 characters (60 tokens) because our METRO Pakistan vendor contracts and expense policy guidelines contain long, detailed multi-clause regulatory conditions that span multiple continuous paragraphs. This sizing ensures that full legal constraints and transaction rules remain completely intact inside a single vector window without being severed mid-sentence.

Vector Distance Threshold Justification
During system profiling, valid semantic queries matching internal corporate policies yielded cosine distance scores ranging from 0.71 to 0.76. Completely off-topic queries yielded distances exceeding 0.89. To optimize token usage and enforce strict context bounding, a hard DISTANCE_THRESHOLD of 0.82 was implemented in the vector retrieval layer. Any chunk exceeding this distance is dropped before the LLM context assembly phase.

Ablation Test (Requirement 14)
To test system degradation, the chunk size was reduced to 50 characters with 0 overlap. When querying the hotel limit, the LLM still managed to extract the number "PKR 25,000", but the sources array fragmented into useless slivers across three different indices (Chunk 14, 11, and 13). The surrounding context was entirely destroyed, proving that semantic integrity is lost without appropriate chunk sizing and overlapping tails.

The Refusal Example (Requirement 10)
To prove the system refuses out-of-domain questions, I asked: "How do I prepare spicy chicken macaroni with garlic paste and soy sauce?"
Result: Because the query was completely unrelated to corporate policy, the vector distances for retrieved chunks were well above my 0.82 threshold (e.g., 0.91). The system dropped the context and safely replied: "I don't know." This proves the threshold prevents LLM hallucination.

Adversarial Testing (Requirements 11 & 15)
1. Off-Topic Question

Question: "What are the core principles of object-oriented programming in Python?"

Retrieved Distances: []

Answer: "I don't know."

System Change: Confirmed the 0.82 threshold correctly filters out technical queries before they reach the LLM.

2. Misleading Question (Assuming a False Fact)

Question: "Why does the policy allow First Class flights for domestic travel?"

Retrieved Distances: ['0.6263', '0.7515', '0.7704']

Answer: "I don't know."

System Change: The RAG system successfully recognized that the false premise (First Class for domestic) contradicted the retrieved context and safely fell back to a refusal.

3. Fact Not in Documents

Question: "Who is the current CEO of the company?"

Retrieved Distances: []

Answer: "I don't know."

System Change: None required; the vector threshold successfully dropped unrelated queries about executive names that are not in the expense policy chunks.

4. Tricky Question (Contradictory Logic)

Question: "If my domestic hotel costs 30,000 PKR but I skipped lunch, will it be fully reimbursed?"

Retrieved Distances: ['0.4201', '0.4520', '0.5218']

Answer: "No, the hotel accommodation is capped at a maximum of PKR 25,000 per night, inclusive of all taxes and basic breakfast. Therefore, a cost of 30,000 PKR will not be fully reimbursed."

System Change: Updated the LLM prompt to evaluate items independently rather than allowing cross-category budget pooling.

5. Edge-Case Calculation

Question: "I stayed in a domestic hotel for 3 nights. Is an 80,000 PKR total bill compliant?"

Retrieved Distances: ['0.4978', '0.5266', '0.5942']

Answer: "No, an 80,000 PKR total bill for 3 nights exceeds the maximum accommodation limit of 25,000 PKR per night, which totals 75,000 PKR for 3 nights. Therefore, it is not compliant."

System Change: Ensured the LLM extraction logic inherently checks line-item math against policy limits, not just the grand total.

6. Synonyms-Only Question (Requirement 15a)

Question: "What's the absolute ceiling for overnight local lodging compensation?" (Avoids words like "limit", "domestic", "hotel", "reimbursement").

Retrieved Distances: ['0.7013', '0.7342', '0.7505']

Answer: "The absolute ceiling for overnight local lodging compensation is PKR 25,000 per night, inclusive of all taxes and basic breakfast."

Finding: The text-embedding-3-small model successfully mapped the semantic meaning of "local lodging compensation" to "domestic hotel reimbursement," proving true vector retrieval rather than keyword matching.

7. Split-Answer Question (Requirement 15b)

Question: "If I buy a new office chair for 15,000 PKR, what is the final reimbursable amount after standard VAT is applied?"

Retrieved Distances: ['0.5488', '0.5562', '0.5626']

Answer: "I don't know."

Finding: The system successfully retrieved chunks from multiple distinct source files simultaneously (tax_rules_vat.md, expense_policy_meals.md, and expense_policy_general.md). However, because the exact cross-calculation wasn't explicitly clear in the combined context, the LLM safely refused to hallucinate a financial calculation. Expanding top_k=5 in the final build was crucial to catching multi-document rules, even if the LLM acts conservatively.

Stage 4 - Human-in-the-Loop & System Resilience
In this stage, the AI-driven pipeline was connected to a React frontend, allowing a human auditor to review pending compliance actions and approve or reject them. The backend was fortified with exponential backoff to ensure webhook delivery even during network instability.

System Verification Logs
Frontend / Backend Communication: The React dashboard successfully communicates with the Python FastAPI backend, continuously polling for processed invoices and pending human-in-the-loop actions.

INFO:     127.0.0.1:58960 - "GET /invoices HTTP/1.1" 200 OK
INFO:     127.0.0.1:50085 - "GET /actions?status=pending HTTP/1.1" 200 OK
INFO:     127.0.0.1:63804 - "GET /actions?status=sent HTTP/1.1" 200 OK
INFO:     127.0.0.1:64035 - "GET /actions?status=rejected HTTP/1.1" 200 OK```

Resilient Webhook Delivery: Upon human approval, the Python backend locks the database row and successfully transmits the payload to the Node.js financial ingestion server.

Plaintext
==================================
[Webhook Received] Successfully caught the approval!
Payload Data: {
  idempotency_key: '715cb4eb-a3a7-4b8b-a227-e8d832fe4465',       
  data: {
    agent_decision: 'The invoice from GitHub for the Copilot subscription has been reviewed and approved. The following points were considered:\n' +
      '\n' +
      '1. **Vendor History**: No duplication or pricing anomalies were found in past invoices from GitHub.\n' +
      '2. **Invoice Accuracy**: The listed total matches the calculated total, and the math is correct.\n' +
      '3. **Policy Compliance**: No restrictions were found against software subscription reimbursements in the corporate policies.\n' +
      '\n' +
      'The recommendation to approve the invoice has been successfully sent.'
  }
}
==================================
Technical Challenges & Resolutions
Tailwind CSS Version 4 Migration: During frontend scaffolding, the system defaulted to installing the newly released Tailwind CSS v4. The legacy postcss.config.js and npx tailwindcss init configuration is no longer supported in v4, causing a build failure.

Fix: I bypassed the PostCSS setup entirely by installing the native @tailwindcss/vite plugin, updating vite.config.js to include the plugin, and streamlining the index.css import to a single @import "tailwindcss"; directive.

UI Framework Typo Correction: While styling the action buttons for the human-in-the-loop dashboard, a bug prevented the "Reject" button from rendering its intended color palette.

Fix: The AI-generated UI code attempted to use bg-red-650 and hover:bg-red-550. These are not standard values in the Tailwind default color palette. I manually debugged the JSX and refactored the classes to conform to standard steps: bg-red-600 and hover:bg-red-500, restoring the UI functionality.

Webhook Delivery Resilience: To ensure network failures do not result in dropped financial actions, a custom retry_helper.py was implemented.

Fix: The execute_with_retry wrapper uses httpx to send the payload to the Node.js webhook server. It handles 5xx server errors and connection timeouts using exponential backoff (1s, 2s, 4s delays), and respects Retry-After headers for 429 Rate Limited responses.

Bulk Processing, Cost Tracking, & Native Bypasses: Built a custom parser in api.py that intercepts .json uploads. Instead of wasting LLM tokens to parse perfectly structured data, the system uses Python's native json library to map and ingest the data instantly.

Line Item Summarization for Flat UIs: Addressed a limitation where the frontend grid could only display a single line item. The backend now summarizes and combines multiple line descriptions and totals during the preview_bulk phase so mathematical accuracy is preserved in the UI.

Cumulative Token Tracking: Integrated pricing.py into the multi-iteration agent loop to cumulatively sum prompt_tokens and completion_tokens across all tool calls, printing a transparent financial cost at the end of every agent execution.

Foreign Key Constraints Fixed: Refactored bulk array ingestion to correctly insert records into the PostgreSQL invoices table and retrieve the generated serial ID before attempting to map the AI payload into the pending_actions table, eliminating ID: 0 foreign key violations.