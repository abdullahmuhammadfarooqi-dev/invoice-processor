# ETL Workflow - Accounting System Integration

This guide documents the data pipeline for synchronizing processed invoices into our central accounting platform. 

Once an invoice passes the LLM-driven Pydantic validation and the native Python math check, the ETL worker triggers a webhook. The payload, containing the vendor_name, calculated_total, and line_items array, is pushed to Zoho Books via a secure API connection. 

If the math_valid boolean flag is False, the webhook aborts, and the invoice is routed to a manual review queue in the dashboard. The sync runs asynchronously every 15 minutes.