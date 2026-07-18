# Internal Audit Procedures - Invoice Discrepancies

The automated invoice processor relies on native Python calculations to verify the LLM's data extraction. 

If an invoice's calculated_total (the sum of line items plus tax) does not perfectly match the listed_total (the total explicitly printed on the document), the math_valid flag is set to False. 

Audit procedures dictate that any invoice with a False flag cannot be paid automatically. The Accounts Payable team must manually review the physical document. If the vendor made a mathematical error on the physical invoice, the invoice must be sent back to the vendor for correction and re-issuance before payment can proceed.