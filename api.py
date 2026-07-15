from typing import List
from fastapi import FastAPI
from llm_service import analyze_invoice_with_llm
from pydantic import BaseModel, Field
from analyzer.db import get_connection, save_invoice

class AnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=20, max_length=20000)

class LineItem(BaseModel):
    description: str = Field(..., description="Description of the line item.")
    amount: float = Field(..., description="Cost amount of the line item.")

class AnalyzeResponse(BaseModel):
    vendor_name: str = Field(..., description="The name of the vendor or company.")
    due_date: str = Field(..., description="The due date of the invoice (YYYY-MM-DD).")
    currency: str = Field(..., description="The currency of the invoice (e.g., USD, EUR, GBP).")
    tax: float = Field(..., description="The total tax amount applied. Use 0.0 if no tax is listed.")
    listed_total: float = Field(..., description="The explicit grand total amount written on the document.")
    line_items: List[LineItem] = Field(..., description="Array of individual line items.")

app = FastAPI()

@app.post("/analyze")
async def analyze_invoice(request: AnalyzeRequest):
    # 1. Get structured data (line items, tax, total) from LLM
    parsed_invoice = await analyze_invoice_with_llm(request.text)
    
    # 2. THE DOMAIN CODE CHECK: Python does the math, NOT the LLM!
    calculated_total = sum(item.amount for item in parsed_invoice.line_items) + parsed_invoice.tax
    math_valid = abs(calculated_total - parsed_invoice.listed_total) <= 0.01
    
    # 3. Save to Postgres
    conn = get_connection()
    try:
        save_invoice(conn, parsed_invoice, calculated_total, math_valid, source_file="API_Request", prompt_version="v1")
    finally:
        conn.close()
        
    # 4. Return the result (combining LLM extraction + Python logic)
    return {
        "vendor_name": parsed_invoice.vendor_name,
        "due_date": parsed_invoice.due_date,
        "currency": parsed_invoice.currency,
        "tax": parsed_invoice.tax,
        "line_items": parsed_invoice.line_items,
        "listed_total": parsed_invoice.listed_total,
        "calculated_total": round(calculated_total, 2),
        "math_valid": math_valid
    }