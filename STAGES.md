# Workflow Stages

1.  **Extract Invoice Data:** Read-only. The system extracts data from incoming files using LLMs or native parsers.
2.  **Verify Vendor History:** Read-only. The agent queries the database for past vendor invoices to identify duplicates or anomalies.
3.  **Cross-Reference Corporate Policy (RAG):** Read-only. The agent retrieves relevant policy chunks from the vector database to assess compliance.
4.  **Formulate Recommendation:** Read-only. The agent analyzes findings and determines whether to approve or reject the invoice.
5.  **Human Approval Gate:** The human gate must be placed immediately before the final notification is dispatched, ensuring that no external systems (e.g., payment gateways or vendor emails) are triggered without explicit authorization based on the agent's proposed reasoning.
6.  **Dispatch Notification:** External-action. The system sends the final approved decision to the external webhook via an HTTP POST.