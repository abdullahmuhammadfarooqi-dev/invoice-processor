from fastapi import UploadFile, File
import pandas as pd
import io
import os
import time
import logging
import psycopg2
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel, Field
from openai import AsyncOpenAI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timedelta

from pricing import calculate_cost
from llm_service import process_invoice_pipeline
import uuid
import json
from agent import run_agent_loop
import httpx
from retry_helper import execute_with_retry

# Load environment variables
load_dotenv()

openai_api_key = os.environ.get("OPENAI_API_KEY")

# Initialize the AsyncOpenAI client pointing to OpenAI API
client = AsyncOpenAI(
    api_key=openai_api_key
)

# --- MEMORY STATE ---
chat_memory = {}

# --- PYDANTIC SCHEMAS ---
class AnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=20, max_length=20000)

class LineItem(BaseModel):
    description: str = Field(..., description="Description of the line item.")
    amount: float = Field(..., description="Cost amount of the line item.")

class LLMExtraction(BaseModel):
    vendor_name: str = Field(..., description="The name of the vendor or company.")
    due_date: str = Field(..., description="The due date of the invoice (YYYY-MM-DD).")
    currency: str = Field(..., description="The currency of the invoice (e.g., USD, EUR, GBP).")
    tax: float = Field(..., description="The total tax amount applied. Use 0.0 if no tax is listed.")
    listed_total: float = Field(..., description="The explicit grand total amount written on the document.")
    line_items: List[LineItem] = Field(..., description="Array of individual line items.")
    policy_compliance_notes: str = Field(..., description="Check every single line item and total. State ALL policy violations found. Quote the specific clauses. If none, state 'Compliant'.")

class AnalyzeResponse(LLMExtraction):
    calculated_total: float = Field(..., description="The native Python sum of line items + tax.")
    math_valid: bool = Field(..., description="True if calculated matches listed total.")

class AskRequest(BaseModel):
    question: str
    session_id: str = "default_session"

class SourceInfo(BaseModel):
    document_name: str
    chunk_index: int

class AskResponse(BaseModel):
    answer: str
    sources: List[SourceInfo]

class ActionResponse(BaseModel):
    status: str
    message: str

class InvoiceUpdate(BaseModel):
    vendor_name: str
    due_date: str
    listed_total: float
    calculated_total: float
    tax: float
    line_items: List[dict]

class RollbackRequest(BaseModel):
    reason: str
    message: str = ""

class PolicyRule(BaseModel):
    content: str = Field(..., description="The text of the new compliance policy.")

app = FastAPI()

# Enable CORS for local Vite dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def semantic_search(question: str, top_k: int = 3, doc_filter: str = "%") -> List[dict]:
    DISTANCE_THRESHOLD = 0.82
    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=[question]
    )
    question_embedding = response.data[0].embedding
    vector_str = f"[{','.join(map(str, question_embedding))}]"

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is not set.")

    conn = psycopg2.connect(database_url)
    results = []
    try:
        with conn.cursor() as cur:
            query = """
                SELECT document_name, chunk_index, content, (embedding <=> %s::vector) AS distance
                FROM chunks
                WHERE document_name LIKE %s
                ORDER BY distance ASC
                LIMIT %s;
            """
            cur.execute(query, (vector_str, doc_filter, top_k))
            rows = cur.fetchall()
            for row in rows:
                distance = float(row[3])
                if distance <= DISTANCE_THRESHOLD:
                    results.append({
                        "document_name": row[0],
                        "chunk_index": row[1],
                        "content": row[2],
                        "distance": distance
                    })
    finally:
        conn.close()

    return results

@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze_invoice(request: AnalyzeRequest):
    try:
        chunks = await semantic_search(request.text[:1000], top_k=5)
    except Exception as e:
        logging.error(f"Semantic search failed during analysis: {e}")
        chunks = []

    context_blocks = []
    for chunk in chunks:
        context_blocks.append(
            f"Source: {chunk['document_name']} (Chunk: {chunk['chunk_index']})\n"
            f"Content: {chunk['content']}"
        )
    context_str = "\n\n".join(context_blocks)

    return await process_invoice_pipeline(request.text, context_str)

@app.post("/ask", response_model=AskResponse)
async def ask_rag(request: AskRequest):
    session_id = request.session_id
    now = datetime.now()

    if session_id not in chat_memory or (now - chat_memory[session_id]['last_active']) > timedelta(hours=24):
        chat_memory[session_id] = {'last_active': now, 'history': []}
    
    chat_memory[session_id]['last_active'] = now

    try:
        chunks = await semantic_search(request.question, top_k=3)
    except Exception as e:
        logging.error(f"Semantic search failed: {e}")
        chunks = []

    if not chunks:
        logging.info("path=/ask status=no_chunks")
        return AskResponse(answer="I don't know.", sources=[])

    context_blocks = []
    sources = []
    for chunk in chunks:
        context_blocks.append(
            f"Source: {chunk['document_name']} (Chunk: {chunk['chunk_index']})\n"
            f"Content: {chunk['content']}"
        )
        sources.append(SourceInfo(
            document_name=chunk['document_name'],
            chunk_index=chunk['chunk_index']
        ))

    context_str = "\n\n".join(context_blocks)

    prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "ask_v1.txt")
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            system_template = f.read()
    except Exception as e:
        logging.error(f"Failed to read prompt file: {e}")
        return AskResponse(answer="I don't know.", sources=[])

    system_prompt = system_template.replace("{context}", context_str)

    messages = [{"role": "system", "content": system_prompt}]
    for msg in chat_memory[session_id]['history']:
        messages.append(msg)
    
    messages.append({"role": "user", "content": request.question})

    start_time = time.time()
    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.0
        )
    except Exception as e:
        logging.error(f"LLM chat call failed: {e}")
        return AskResponse(answer="An error occurred while connecting to the policy engine.", sources=[])

    latency_ms = int((time.time() - start_time) * 1000)
    usage = response.usage
    prompt_tokens = usage.prompt_tokens if usage else 0
    completion_tokens = usage.completion_tokens if usage else 0

    # Added cost calculation here!
    cost = calculate_cost(prompt_tokens, completion_tokens)

    logging.info(f"path=/ask tokens_in={prompt_tokens} tokens_out={completion_tokens} cost_dollars={cost:.6f} latency_ms={latency_ms}")

    answer_text = response.choices[0].message.content.strip()

    chat_memory[session_id]['history'].append({"role": "user", "content": request.question})
    chat_memory[session_id]['history'].append({"role": "assistant", "content": answer_text})
    
    if len(chat_memory[session_id]['history']) > 10:
        chat_memory[session_id]['history'] = chat_memory[session_id]['history'][-10:]

    return AskResponse(answer=answer_text, sources=sources)

@app.post("/api/process-invoice")
async def process_invoice(request: Request):
    invoice_data = await request.json()
    try:
        logging.info("Triggering agent loop for structured form invoice")
        conversation_log = run_agent_loop(invoice_data)
    except Exception as e:
        logging.error(f"Agent loop failed: {e}")
        raise HTTPException(status_code=500, detail=f"Agent loop failed: {str(e)}")
    
    final_text = ""
    for msg in reversed(conversation_log):
        if isinstance(msg, dict):
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), str):
                final_text = msg.get("content")
                break
        else:
            if getattr(msg, "role", None) == "assistant" and getattr(msg, "content", None):
                final_text = getattr(msg, "content")
                break
            
    if not final_text:
        final_text = "No final recommendation provided by agent."

    database_url = os.environ.get("DATABASE_URL")
    try:
        conn = psycopg2.connect(database_url)
        with conn.cursor() as cur:
            # 1. Calculate Math Validation
            line_items = invoice_data.get("line_items", [])
            calculated_total = sum(
                float(item.get("unit_price", item.get("price", item.get("amount", 0)))) * int(item.get("quantity", item.get("qty", 1))) 
                for item in line_items
            ) + float(invoice_data.get("tax", invoice_data.get("tax_amount", 0)))
            
            listed_total = float(invoice_data.get("total", invoice_data.get("listed_total", 0)))
            math_valid = abs(calculated_total - listed_total) <= 0.01

            due_date = invoice_data.get("due_date")
            if not due_date or str(due_date).strip() == "":
                due_date = "2026-01-01"

            vendor = invoice_data.get("vendor", invoice_data.get("vendor_name", "Unknown Vendor"))

            # 2. Save the actual invoice and return its assigned database ID
            cur.execute(
                """
                INSERT INTO invoices 
                (vendor_name, due_date, listed_total, calculated_total, math_valid, source_file, prompt_version) 
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
                """,
                (vendor, due_date, listed_total, calculated_total, math_valid, "Structured_Form", "v1")
            )
            real_invoice_id = cur.fetchone()[0]

            # 3. Save the line items linked to this new invoice
            for li in line_items:
                amt = float(li.get("unit_price", li.get("price", li.get("amount", 0)))) * int(li.get("quantity", li.get("qty", 1)))
                cur.execute(
                    "INSERT INTO invoice_line_items (invoice_id, description, amount) VALUES (%s, %s, %s)",
                    (real_invoice_id, li.get("description", "Form Item"), amt)
                )

            # 4. Link the AI Action to the correct generated invoice ID
            cur.execute(
                """
                INSERT INTO pending_actions 
                (invoice_id, action_type, payload, status, idempotency_key, send_id) 
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    real_invoice_id,
                    'payment_recommendation',
                    json.dumps({"agent_decision": final_text}),
                    'pending',
                    uuid.uuid4().hex,
                    str(uuid.uuid4())
                )
            )
        conn.commit()
        conn.close()
        logging.info("Agent decision successfully saved to pending_actions.")
    except Exception as db_err:
        logging.error(f"Failed to log to pending_actions: {db_err}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(db_err)}")
        
    return {"status": "success", "message": "Agent processing complete and logged to pending_actions"}


@app.post("/api/preview-bulk")
async def preview_bulk(file: UploadFile = File(...)):
    contents = await file.read()
    filename_lower = file.filename.lower()
    
    parsed_invoices = []

    # --- 1. NATIVE JSON HANDLING (Bypasses LLM for speed and reliability) ---
    if filename_lower.endswith('.json'):
        try:
            json_data = json.loads(contents.decode('utf-8'))
            
            # Normalize structure whether it's wrapped in an 'invoices' key or a flat object
            if isinstance(json_data, dict):
                if "invoices" in json_data:
                    json_data = json_data["invoices"]
                else:
                    json_data = [json_data]
            
            if isinstance(json_data, list):
                for item in json_data:
                    raw_lines = item.get("line_items", [])
                    
                    if not raw_lines and item.get("description"):
                        raw_lines = [{"description": item.get("description"), "unit_price": item.get("unit_price", item.get("amount", 0)), "quantity": item.get("quantity", 1)}]
                    
                    # COMBINE MULTIPLE ITEMS FOR THE FRONTEND GRID
                    combined_desc = " + ".join([str(li.get("description", "Item")) for li in raw_lines])
                    combined_price = sum([float(li.get("unit_price", li.get("amount", li.get("price", 0)))) * int(li.get("quantity", 1)) for li in raw_lines])

                    parsed_invoices.append({
                        "vendor": str(item.get("vendor", item.get("vendor_name", ""))),
                        "due_date": str(item.get("due_date", "")),
                        "line_items": [{
                            "description": combined_desc or "Bulk Import",
                            "unit_price": combined_price,
                            "quantity": 1
                        }],
                        "tax": float(item.get("tax", 0) or 0),
                        "total": float(item.get("total", item.get("listed_total", 0)) or 0)
                    })
                
                return {
                    "status": "success", 
                    "data": parsed_invoices, 
                    "was_structured": True
                }
        except Exception as e:
            logging.error(f"Failed to natively parse JSON file: {e}")
            raise HTTPException(status_code=400, detail="Invalid JSON file format.")

    # --- 2. CSV / EXCEL / TXT HANDLING ---
    df = None
    raw_text = ""
    is_structured = False

    try:
        if filename_lower.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(contents))
        elif filename_lower.endswith(('.xls', '.xlsx')):
            df = pd.read_excel(io.BytesIO(contents))
        elif filename_lower.endswith('.txt'):
            raw_text = contents.decode('utf-8', errors='ignore').strip()
            if ',' in raw_text and '\n' in raw_text:
                try:
                    df = pd.read_csv(io.StringIO(raw_text))
                except Exception:
                    pass
    except Exception:
        pass

    if df is not None and not df.empty:
        cols = [str(c).lower() for c in df.columns]
        if any('vendor' in c for c in cols) and (any('price' in c for c in cols) or any('total' in c for c in cols)):
            is_structured = True

    if is_structured:
        df = df.where(pd.notnull(df), None)
        for index, row in df.iterrows():
            unit_price = float(row.get('unit_price', row.get('price', 0)) or 0)
            qty = int(row.get('quantity', row.get('qty', 1)) or 1)
            tax = float(row.get('tax', 0) or 0)
            subtotal = unit_price * qty
            total = float(row.get('total', subtotal + tax) or (subtotal + tax))
            
            parsed_invoices.append({
                "vendor": str(row.get('vendor', '') or ''),
                "due_date": str(row.get('due_date', '') or ''),
                "line_items": [{
                    "description": str(row.get('description', '') or ''),
                    "unit_price": unit_price,
                    "quantity": qty
                }],
                "tax": tax,
                "total": total
            })
    else:
        if not raw_text:
            raw_text = contents.decode('utf-8', errors='ignore')[:15000]
            
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "bulk_extract_v1.txt")
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                prompt_template = f.read()
            prompt = prompt_template.replace("{raw_text}", raw_text)
        except Exception as e:
            logging.error(f"Failed to read bulk extract prompt file: {e}")
            raise HTTPException(status_code=500, detail="Configuration error: Missing bulk extract prompt file.")

        try:
            response = await client.chat.completions.create(
                model="gpt-4o-mini",
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": "You are a data extraction AI. Output strict JSON where 'invoices' is an array of invoice objects. Each invoice must contain 'vendor', 'due_date', 'tax', 'total', and a 'line_items' array containing all itemized lines with 'description', 'unit_price', and 'quantity'."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0
            )
            llm_data = json.loads(response.choices[0].message.content)
            extracted = llm_data.get("invoices", [])
            
            for item in extracted:
                raw_lines = item.get("line_items", [])
                
                if not raw_lines and item.get("description"):
                    raw_lines = [{"description": item.get("description"), "unit_price": item.get("unit_price", 0), "quantity": item.get("quantity", 1)}]
                
                # COMBINE MULTIPLE ITEMS FOR THE FRONTEND GRID
                combined_desc = " + ".join([str(li.get("description", "Item")) for li in raw_lines])
                combined_price = sum([float(li.get("unit_price", li.get("amount", 0))) * int(li.get("quantity", 1)) for li in raw_lines])

                parsed_invoices.append({
                    "vendor": str(item.get("vendor", "")),
                    "due_date": str(item.get("due_date", "")),
                    "line_items": [{
                        "description": combined_desc or "Extracted Invoice",
                        "unit_price": combined_price,
                        "quantity": 1
                    }],
                    "tax": float(item.get("tax", 0) or 0),
                    "total": float(item.get("total", item.get("listed_total", 0)) or 0)
                })
        except Exception as e:
            logging.error(f"LLM Bulk extraction failed: {e}")
            raise HTTPException(status_code=500, detail="Failed to extract data from unstructured file.")
            
    return {
        "status": "success", 
        "data": parsed_invoices, 
        "was_structured": is_structured
    }

@app.post("/api/process-bulk")
async def process_bulk(payloads: List[dict]):
    processed_count = 0
    errors = []
    
    database_url = os.environ.get("DATABASE_URL")
    
    for index, payload in enumerate(payloads):
        try:
            logging.info(f"Triggering agent loop for bulk invoice {payload.get('vendor', 'unknown')}")
            # Step 1: Run the Agent
            conversation_log = run_agent_loop(payload)
            
            # Step 2: Extract the Decision
            final_text = ""
            for msg in reversed(conversation_log):
                if isinstance(msg, dict):
                    if msg.get("role") == "assistant" and isinstance(msg.get("content"), str):
                        final_text = msg.get("content")
                        break
                else:
                    if getattr(msg, "role", None) == "assistant" and getattr(msg, "content", None):
                        final_text = getattr(msg, "content")
                        break
                    
            if not final_text:
                final_text = "No final recommendation provided by agent."
                
            # Step 3: Insert into Database (Invoices -> Line Items -> Pending Actions)
            try:
                conn = psycopg2.connect(database_url)
                with conn.cursor() as cur:
                    # 3a. Calculate Math Validation across all line items
                    line_items = payload.get("line_items", [])
                    calculated_total = sum(
                        float(item.get("unit_price", item.get("amount", 0))) * int(item.get("quantity", 1)) 
                        for item in line_items
                    ) + float(payload.get("tax", 0))
                    
                    listed_total = float(payload.get("total", payload.get("listed_total", 0)))
                    math_valid = abs(calculated_total - listed_total) <= 0.01

                    due_date = payload.get("due_date")
                    if not due_date or str(due_date).strip() == "":
                        due_date = "2026-01-01"
                    
                    # 3b. Save the actual invoice and return its assigned database ID
                    cur.execute(
                        """
                        INSERT INTO invoices 
                        (vendor_name, due_date, listed_total, calculated_total, math_valid, source_file, prompt_version) 
                        VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
                        """,
                        (
                            payload.get("vendor", "Unknown Vendor"),
                            due_date,
                            listed_total,
                            calculated_total,
                            math_valid,
                            "Bulk_Upload",
                            "v1"
                        )
                    )
                    real_invoice_id = cur.fetchone()[0]

                    # 3c. Save the line items linked to this new invoice
                    for li in line_items:
                        amt = float(li.get("unit_price", li.get("amount", 0))) * int(li.get("quantity", 1))
                        cur.execute(
                            "INSERT INTO invoice_line_items (invoice_id, description, amount) VALUES (%s, %s, %s)",
                            (real_invoice_id, li.get("description", "Bulk Item"), amt)
                        )

                    # 3d. Link the AI Action to the correct invoice ID
                    cur.execute(
                        """
                        INSERT INTO pending_actions 
                        (invoice_id, action_type, payload, status, idempotency_key, send_id) 
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            real_invoice_id,
                            'payment_recommendation',
                            json.dumps({"agent_decision": final_text}),
                            'pending',
                            uuid.uuid4().hex,
                            str(uuid.uuid4())
                        )
                    )
                conn.commit()
                conn.close()
            except Exception as db_err:
                logging.error(f"Database insertion error in bulk: {str(db_err)}")
                raise db_err
                
            processed_count += 1
            
        except Exception as agent_err:
            logging.error(f"Bulk row {index+1} failed: {agent_err}")
            errors.append(f"Row {index + 1} ({payload.get('vendor', 'Unknown')}): {str(agent_err)}")
            
    if processed_count == 0 and errors:
        raise HTTPException(status_code=400, detail=f"All bulk rows failed: {'; '.join(errors)}")
        
    return {
        "status": "success", 
        "message": f"Successfully processed {processed_count} invoices. " + (f"Errors: {'; '.join(errors)}" if errors else ""),
        "errors": errors
    }

@app.post("/api/policies")
async def add_custom_policy(rule: PolicyRule):
    try:
        response = await client.embeddings.create(
            model="text-embedding-3-small",
            input=[rule.content]
        )
        embedding = response.data[0].embedding
        vector_str = f"[{','.join(map(str, embedding))}]"
    except Exception as e:
        logging.error(f"Embedding generation failed: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate embeddings for the policy rule.")

    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COALESCE(MAX(chunk_index), 0) + 1 FROM chunks WHERE document_name = 'Custom_Rules'")
            next_index = cur.fetchone()[0]
            
            cur.execute(
                "INSERT INTO chunks (document_name, chunk_index, content, embedding) VALUES (%s, %s, %s, %s::vector)",
                ("Custom_Rules", next_index, rule.content, vector_str)
            )
        conn.commit()
        return {"status": "success", "message": "Custom policy added to the vector database."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.get("/invoices")
async def get_invoices():
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, vendor_name, due_date, listed_total, calculated_total, math_valid FROM invoices ORDER BY id DESC")
            rows = cur.fetchall()
            invoices = []
            for row in rows:
                invoices.append({
                    "id": row[0], "vendor_name": row[1], "due_date": str(row[2]) if row[2] else None,
                    "listed_total": float(row[3]) if row[3] is not None else None,
                    "calculated_total": float(row[4]) if row[4] is not None else None, "math_valid": row[5]
                })
        return {"invoices": invoices}
    finally:
        conn.close()

@app.get("/actions")
async def get_pending_actions(status: str = "pending"):
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, invoice_id, action_type, payload, status FROM pending_actions WHERE status = %s", (status,))
            rows = cur.fetchall()
            actions = []
            for row in rows:
                actions.append({
                    "id": row[0], "invoice_id": row[1], "action_type": row[2],
                    "payload": row[3], "status": row[4]
                })
        return {"actions": actions}
    finally:
        conn.close()

@app.post("/actions/{action_id}/approve")
async def approve_action(action_id: int):
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE pending_actions SET status = 'sending' WHERE id = %s AND status = 'pending' RETURNING id, payload, send_id",
                (action_id,)
            )
            row = cur.fetchone()
            if not row:
                return {"status": "success", "message": "already processed, skipped"}
                
            payload, send_id = row[1], row[2]
            
            def send_webhook():
                response = httpx.post("http://localhost:3000/webhook", json={"idempotency_key": send_id, "data": payload}, timeout=5.0)
                response.raise_for_status()
                return response
            
            try:
                execute_with_retry(send_webhook, max_attempts=3)
            except Exception as e:
                cur.execute("UPDATE pending_actions SET status = 'pending' WHERE id = %s", (action_id,))
                conn.commit()
                raise HTTPException(status_code=500, detail=f"Webhook failed after retries: {str(e)}")
            
            cur.execute("UPDATE pending_actions SET status = 'sent', sent_at = CURRENT_TIMESTAMP WHERE id = %s", (action_id,))
            conn.commit()
        return {"status": "success", "message": f"Action {action_id} approved and sent to webhook."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.post("/actions/{action_id}/reject")
async def reject_action(action_id: int):
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE pending_actions SET status = 'rejected', decided_at = CURRENT_TIMESTAMP WHERE id = %s", (action_id,))
            conn.commit()
        return {"status": "success", "message": f"Action {action_id} rejected."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.post("/actions/{action_id}/rollback")
async def rollback_action(action_id: int, request: RollbackRequest):
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT payload FROM pending_actions WHERE id = %s AND status = 'sent'", (action_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=400, detail="Action not found or not in 'sent' state.")

            payload_data = row[0]
            if isinstance(payload_data, str):
                payload_data = json.loads(payload_data)

            rollback_header = f"🚨 [ROLLED BACK: {request.reason}] 🚨\nNotes: {request.message or 'None provided.'}\n\n--- Original AI Analysis ---\n"
            payload_data["agent_decision"] = rollback_header + payload_data.get("agent_decision", "")

            cur.execute(
                "UPDATE pending_actions SET status = 'pending', payload = %s WHERE id = %s",
                (json.dumps(payload_data), action_id)
            )
        conn.commit()
        return {"status": "success", "message": f"Action {action_id} successfully unapproved and rolled back."}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.delete("/api/invoices/{invoice_id}")
async def delete_invoice(invoice_id: int):
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM pending_actions WHERE invoice_id = %s", (invoice_id,))
            cur.execute("DELETE FROM invoices WHERE id = %s", (invoice_id,))
            conn.commit()
        return {"status": "success", "message": f"Invoice #{invoice_id} successfully deleted."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@app.put("/api/invoices/{invoice_id}")
async def update_invoice(invoice_id: int, update_data: InvoiceUpdate):
    invoice_payload = {
        "id": invoice_id,
        "vendor": update_data.vendor_name,
        "due_date": update_data.due_date,
        "subtotal": update_data.calculated_total - update_data.tax,
        "tax": update_data.tax,
        "total": update_data.listed_total,
        "line_items": update_data.line_items
    }

    try:
        logging.info(f"Re-triggering agent loop for updated invoice {invoice_id}")
        conversation_log = run_agent_loop(invoice_payload)
    except Exception as e:
        logging.error(f"Agent loop failed during update: {e}")
        raise HTTPException(status_code=500, detail=f"LLM Agent loop failed: {str(e)}")

    final_text = ""
    for msg in reversed(conversation_log):
        if isinstance(msg, dict):
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), str):
                final_text = msg.get("content")
                break
        else:
            if getattr(msg, "role", None) == "assistant" and getattr(msg, "content", None):
                final_text = getattr(msg, "content")
                break

    if not final_text:
        final_text = "No final recommendation provided by agent after update."

    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            math_valid = update_data.listed_total == update_data.calculated_total
            cur.execute(
                """
                UPDATE invoices 
                SET vendor_name = %s, due_date = %s, listed_total = %s, calculated_total = %s, math_valid = %s
                WHERE id = %s
                """,
                (update_data.vendor_name, update_data.due_date, update_data.listed_total, update_data.calculated_total, math_valid, invoice_id)
            )

            cur.execute("DELETE FROM pending_actions WHERE invoice_id = %s", (invoice_id,))
            cur.execute(
                """
                INSERT INTO pending_actions 
                (invoice_id, action_type, payload, status, idempotency_key, send_id) 
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    invoice_id,
                    'payment_recommendation',
                    json.dumps({"agent_decision": final_text}),
                    'pending',
                    uuid.uuid4().hex,
                    str(uuid.uuid4())
                )
            )
        conn.commit()
        return {"status": "success", "message": f"Invoice #{invoice_id} updated and successfully re-analyzed by AI."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)