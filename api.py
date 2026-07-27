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

app = FastAPI()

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