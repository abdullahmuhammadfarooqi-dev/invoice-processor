# Actionable Task List

* **System Flow Description:** The system is awakened by a webhook receiving an incoming invoice from an external source. Once triggered, the backend agent extracts data, validates math, and uses RAG tools to cross-reference corporate policies and past vendor invoices to flag anomalies. The agent's final payment recommendation is held securely as a pending action in the database; it does not send automatically. A human auditor reviews this pending action on a React dashboard, and only upon explicit approval does the system execute the outbound notification.

* **Initialize & Document:** Create PLAN.md and set up the foundational .env and .env.example files to secure secrets.

* **Configure Notification Channel:** Obtain a webhook.site URL and save it to the environment.

* **Database Migrations:** Write and execute the SQL schema for the pending_actions table (enforcing idempotency and send UUID constraints) and the events table.

* **Construct Agent Tools:** Write three standalone Python functions (query_invoices, search_policy, send_notification) with Pydantic schemas and test them locally in a Python shell.

* **Build Agent Loop:** Develop the core execution while-loop that passes tool definitions to Claude/OpenAI, executes tools, appends tool_result blocks, and halts at a strict 10-iteration cap.

* **Implement Tool Fault Tolerance:** Wrap all tool executions in try/except blocks to return is_error=True states back to the LLM instead of crashing the agent loop.

* **Webhook Receiver (Express):** Build an Express Node.js service that validates the incoming invoice JSON, checks the idempotency key, acks with an HTTP 200 fast, and triggers the Python agent.

* **Exponential Backoff & Retries:** Wrap external calls (API, notifications) in a retry helper that implements exponential backoff (handling 5xx and timeouts, instantly failing 4xx, and respecting 429 Retry-After headers).

* **Approval Gate & Exactly-Once Endpoints:** Modify the notification tool to save a 'pending' state to the database instead of sending. Build FastAPI endpoints to fetch pending actions, approve them using conditional SQL updates to prevent double-sends, and reject them.

* **React Dashboard:** Build the Vite/React/Tailwind frontend to list invoices and pending actions, manually verifying loading, empty, and error states.

* **Bulk File Support & Parsing:** Implement `pandas` and `openpyxl` to support CSV and Excel ingestion in the bulk processing pipeline. 

* **Native JSON Bypass:** Build a high-speed bypass that natively parses `.json` uploads in Python, skipping the LLM entirely to save time and API tokens.

* **Frontend Flat-Grid Compatibility:** Summarize and merge multi-line invoices in the backend `preview_bulk` route so they render correctly on the single-row React UI table without triggering mathematical validation errors.

* **Database Insertion Sequencing:** Ensure bulk uploads generate valid PostgreSQL serial IDs in the `invoices` table before inserting dependent rows into `pending_actions` to prevent Foreign Key constraint crashes.

* **Token Cost Cumulative Tracking:** Wire the `pricing.py` calculator into the agent loop to sum up token usage across all recursive tool calls and output the exact financial cost of each execution.