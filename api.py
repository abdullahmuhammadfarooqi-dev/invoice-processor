import os
import time
import logging
import psycopg2
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel, Field
from openai import AsyncOpenAI

from pricing import calculate_cost
from llm_service import process_invoice_pipeline
import uuid
import json
from fastapi import Request
from agent import run_agent_loop
import httpx
from retry_helper import execute_with_retry

# Load environment variables
load_dotenv()

# Set up logging configuration
logging.basicConfig(level=logging.INFO)

# Initialize the AsyncOpenAI client pointing to GitHub Models API
github_token = os.environ.get("GITHUB_TOKEN")
client = AsyncOpenAI(
    base_url="https://models.inference.ai.azure.com",
    api_key=github_token
)

# Existing Analyze Pydantic Models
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
    policy_compliance_notes: str = Field(..., description="Check every single line item and total. State ALL policy violations found (e.g., exceeding limits, unauthorized expenses). Quote the specific clauses. If none, state 'Compliant'.")

class AnalyzeResponse(LLMExtraction):
    calculated_total: float = Field(..., description="The native Python sum of line items + tax.")
    math_valid: bool = Field(..., description="True if calculated matches listed total.")

# New Ask (RAG) Pydantic Models
class AskRequest(BaseModel):
    question: str

class SourceInfo(BaseModel):
    document_name: str
    chunk_index: int

class AskResponse(BaseModel):
    answer: str
    sources: List[SourceInfo]
from fastapi.middleware.cors import CORSMiddleware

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
    """Helper function to vectorize query and perform similarity search on Supabase using pgvector."""
    DISTANCE_THRESHOLD = 0.82

    # 1. Embed the question
    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=[question]
    )
    question_embedding = response.data[0].embedding
    vector_str = f"[{','.join(map(str, question_embedding))}]"

    # 2. Query Postgres chunks table for nearest vectors
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is not set.")

    conn = psycopg2.connect(database_url)
    results = []
    try:
        with conn.cursor() as cur:
            # We added the WHERE clause here to filter at the database level!
            query = """
                SELECT document_name, chunk_index, content, (embedding <=> %s::vector) AS distance
                FROM chunks
                WHERE document_name LIKE %s
                ORDER BY distance ASC
                LIMIT %s;
            """
            # Pass doc_filter into the execute variables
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
    # Perform semantic search on the first 1000 characters of the invoice text
    try:
        chunks = await semantic_search(request.text[:1000], top_k=5)
    except Exception as e:
        logging.error(f"Semantic search failed during analysis: {e}")
        chunks = []

    # Format retrieved chunks into context_str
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
    # 1. Semantic search for relevant chunks
    try:
        chunks = await semantic_search(request.question, top_k=3)
    except Exception as e:
        logging.error(f"Semantic search failed: {e}")
        chunks = []

    # 2. Return fallback response if no context chunks are found
    if not chunks:
        logging.info(
            "path=/ask tokens_in=0 tokens_out=0 cost_dollars=0.000000 latency_ms=0 "
            "retrieved_chunk_ids=[] distances=[]"
        )
        return AskResponse(answer="I don't know.", sources=[])

    # 3. Format retrieved context blocks
    context_blocks = []
    sources = []
    retrieved_chunk_ids = []
    distances = []
    for chunk in chunks:
        context_blocks.append(
            f"Source: {chunk['document_name']} (Chunk: {chunk['chunk_index']})\n"
            f"Content: {chunk['content']}"
        )
        sources.append(SourceInfo(
            document_name=chunk['document_name'],
            chunk_index=chunk['chunk_index']
        ))
        retrieved_chunk_ids.append(f"{chunk['document_name']}:{chunk['chunk_index']}")
        distances.append(f"{chunk['distance']:.4f}")

    context_str = "\n\n".join(context_blocks)

    # 4. Load the prompt template and format it
    prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "ask_v1.txt")
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            prompt_template = f.read()
    except Exception as e:
        logging.error(f"Failed to read prompt file: {e}")
        return AskResponse(answer="I don't know.", sources=[])

    formatted_prompt = prompt_template.format(context=context_str, question=request.question)

    # 5. Call LLM to answer the question using Azure Inference
    start_time = time.time()
    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "user", "content": formatted_prompt}
            ],
            temperature=0.0
        )
    except Exception as e:
        logging.error(f"LLM chat call failed: {e}")
        return AskResponse(answer="I don't know.", sources=[])

    latency_ms = int((time.time() - start_time) * 1000)

    # 6. Extract token counts and calculate total request cost
    usage = response.usage
    prompt_tokens = usage.prompt_tokens if usage else 0
    completion_tokens = usage.completion_tokens if usage else 0
    cost = calculate_cost(prompt_tokens, completion_tokens)

    # 7. Print structural compliance log line
    logging.info(
        f"path=/ask question=\"{request.question}\" tokens_in={prompt_tokens} tokens_out={completion_tokens} "
        f"cost_dollars={cost:.6f} latency_ms={latency_ms} "
        f"retrieved_chunk_ids={retrieved_chunk_ids} distances={distances}"
    )

    answer_text = response.choices[0].message.content.strip()

    return AskResponse(
        answer=answer_text,
        sources=sources
    )
@app.post("/api/process-invoice")
async def process_invoice(request: Request):
    # Parse the incoming JSON payload from Node.js
    invoice_data = await request.json()
    
    # 1. Run the agent loop
    try:
        logging.info(f"Triggering agent loop for invoice {invoice_data.get('id', 'unknown')}")
        conversation_log = run_agent_loop(invoice_data)
    except Exception as e:
        logging.error(f"Agent loop failed: {e}")
        return {"status": "error", "message": str(e)}
    
# 2. Extract final text response (find the last message from the assistant)
    final_text = ""
    for msg in reversed(conversation_log):
        # Handle regular Python dictionaries
        if isinstance(msg, dict):
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), str):
                final_text = msg.get("content")
                break
        # Handle OpenAI ChatCompletionMessage objects
        else:
            if getattr(msg, "role", None) == "assistant" and getattr(msg, "content", None):
                final_text = getattr(msg, "content")
                break
            
    if not final_text:
        final_text = "No final recommendation provided by agent."    # 3. Log to pending_actions table
    database_url = os.environ.get("DATABASE_URL")
    try:
        conn = psycopg2.connect(database_url)
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pending_actions 
                (invoice_id, action_type, payload, status, idempotency_key, send_id) 
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    invoice_data.get("id", 0),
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
        return {"status": "error", "message": f"Database error: {str(db_err)}"}
        
    return {"status": "success", "message": "Agent processing complete and logged to pending_actions"}
from fastapi import HTTPException
from pydantic import BaseModel

class ActionResponse(BaseModel):
    status: str
    message: str
@app.get("/invoices")
async def get_invoices():
    """Fetch all processed invoices for the dashboard list view."""
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, vendor_name, due_date, listed_total, calculated_total, math_valid FROM invoices ORDER BY id DESC"
            )
            rows = cur.fetchall()
            
            invoices = []
            for row in rows:
                invoices.append({
                    "id": row[0],
                    "vendor_name": row[1],
                    "due_date": str(row[2]) if row[2] else None,
                    "listed_total": float(row[3]) if row[3] is not None else None,
                    "calculated_total": float(row[4]) if row[4] is not None else None,
                    "math_valid": row[5]
                })
        return {"invoices": invoices}
    finally:
        conn.close()

@app.get("/actions")
async def get_pending_actions(status: str = "pending"):
    """Fetch all actions currently waiting for human approval."""
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, invoice_id, action_type, payload, status FROM pending_actions WHERE status = %s",
                (status,)
            )
            rows = cur.fetchall()
            
            actions = []
            for row in rows:
                actions.append({
                    "id": row[0],
                    "invoice_id": row[1],
                    "action_type": row[2],
                    "payload": row[3],
                    "status": row[4]
                })
        return {"actions": actions}
    finally:
        conn.close()

@app.post("/actions/{action_id}/approve")
async def approve_action(action_id: int):
    """Exactly-once approval: Claim the row, then execute the action."""
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            # 1. Claim the row (Exactly-Once Lock)
            cur.execute(
                """
                UPDATE pending_actions 
                SET status = 'sending' 
                WHERE id = %s AND status = 'pending' 
                RETURNING id, payload, send_id
                """,
                (action_id,)
            )
            row = cur.fetchone()
            
            if not row:
                logging.info(f"Action {action_id} already processed, skipped.")
                return {"status": "success", "message": "already processed, skipped"}
                
            payload = row[1]
            send_id = row[2]
            
            # 2. Execute the resilient webhook send via retry_helper
            logging.info(f"Sending notification for action {action_id} with idempotency key {send_id}...")
            
            def send_webhook():
                # This points to your Node.js server running in Terminal 2!
                response = httpx.post(
                    "http://localhost:3000/webhook",
                    json={"idempotency_key": send_id, "data": payload},
                    timeout=5.0
                )
                response.raise_for_status()
                return response
            
            try:
                execute_with_retry(send_webhook, max_attempts=3)
            except Exception as e:
                # If all 3 retries fail, roll back the status so a human can try again later
                cur.execute("UPDATE pending_actions SET status = 'pending' WHERE id = %s", (action_id,))
                conn.commit()
                raise HTTPException(status_code=500, detail=f"Webhook failed after retries: {str(e)}")
            
            # 3. Mark as successfully sent
            cur.execute(
                "UPDATE pending_actions SET status = 'sent', sent_at = CURRENT_TIMESTAMP WHERE id = %s",
                (action_id,)
            )
            conn.commit()
            
        return {"status": "success", "message": f"Action {action_id} approved and sent to webhook."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()
@app.post("/actions/{action_id}/reject")
async def reject_action(action_id: int):
    """Reject the action and send nothing."""
    database_url = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE pending_actions SET status = 'rejected', decided_at = CURRENT_TIMESTAMP WHERE id = %s",
                (action_id,)
            )
            conn.commit()
        return {"status": "success", "message": f"Action {action_id} rejected."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()    

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)