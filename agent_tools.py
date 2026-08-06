import os
import psycopg2
import requests
import uuid
import json
from pydantic import BaseModel, Field
from openai import OpenAI

def query_invoices(vendor_name: str) -> str:
    """
    Connects to the PostgreSQL database using psycopg2 and the DATABASE_URL environment variable,
    queries the invoices table, and returns a formatted string of the past 5 invoices for the specific vendor.
    """
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is not set")

    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, due_date, listed_total, calculated_total, math_valid
                FROM invoices
                WHERE vendor_name ILIKE %s
                ORDER BY created_at DESC, id DESC
                LIMIT 5
                """,
                (f"%{vendor_name}%",)
            )
            rows = cur.fetchall()
            if not rows:
                return f"No invoices found for vendor: {vendor_name}"

            lines = []
            for row in rows:
                inv_id, due_date, listed_total, calculated_total, math_valid = row
                # Format dates and decimals nicely
                due_date_str = due_date.strftime("%Y-%m-%d") if hasattr(due_date, "strftime") else str(due_date)
                lines.append(
                    f"ID: {inv_id} | Due Date: {due_date_str} | Listed Total: {listed_total} | Calculated Total: {calculated_total} | Math Valid: {math_valid}"
                )
            return "\n".join(lines)
    finally:
        conn.close()


class QueryInvoicesInput(BaseModel):
    vendor_name: str = Field(
        ...,
        description="The exact name of the vendor to search for in the database (e.g., 'GitHub', 'Pearl Continental Lahore')."
    )


query_invoices_tool = {
    "name": "query_invoices",
    "description": (
        "Queries the database for the past 5 invoices of a specific vendor. "
        "Returns a formatted string containing invoice ID, due date, listed total, calculated total, and math validation status."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "vendor_name": {
                "type": "string",
                "description": "The exact name of the vendor (e.g., 'GitHub', 'Pearl Continental Lahore')."
            }
        },
        "required": ["vendor_name"]
    }
}


def search_policy(query: str) -> str:
    """
    Generates an embedding for the query using text-embedding-3-small,
    performs a pgvector cosine similarity search against the chunks table,
    and returns a formatted string of the top 3 closest policy matches.
    """
    openai_api_key = os.environ.get("OPENAI_API_KEY")
    if not openai_api_key:
        raise ValueError("OPENAI_API_KEY environment variable is not set")

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is not set")

    # Initialize OpenAI client 
    client = OpenAI(
        api_key=openai_api_key
    )

    # 1. Generate embedding
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=[query]
    )
    query_embedding = response.data[0].embedding
    vector_str = f"[{','.join(map(str, query_embedding))}]"

    # 2. Query Postgres
    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT document_name, chunk_index, content, (embedding <=> %s::vector) AS distance
                FROM chunks
                ORDER BY distance ASC
                LIMIT 3
                """,
                (vector_str,)
            )
            rows = cur.fetchall()
            if not rows:
                return "No policy matches found."

            blocks = []
            for row in rows:
                doc_name, chunk_idx, content, distance = row
                blocks.append(
                    f"Document: {doc_name} (Chunk: {chunk_idx}) | Distance: {distance:.4f}\n"
                    f"Content: {content.strip()}"
                )
            return "\n\n---\n\n".join(blocks)
    finally:
        conn.close()


class SearchPolicyInput(BaseModel):
    query: str = Field(
        ...,
        description="The natural language query or rule to search for in corporate travel/expense policies."
    )


search_policy_tool = {
    "name": "search_policy",
    "description": (
        "Searches corporate expense policies, vendor contracts, and compliance guides "
        "using semantic vector search. Returns the top 3 most relevant policy text snippets."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query or rule description to search policies for (e.g., 'hotel daily limit', 'alcohol reimbursement')."
            }
        },
        "required": ["query"]
    }
}


def send_notification(invoice_id: int, recommendation: str, reasoning: str) -> str:
    """
    Saves a compliance recommendation to the database for human approval.
    Does NOT send a notification directly.
    """
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        return "Error: DATABASE_URL environment variable is not set"

    payload = {
        "agent_decision": f"Recommendation: {recommendation}\nReasoning: {reasoning}"
    }

    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            # Generate the unique send_id here, once per row, before it ever enters a retry loop
            send_id = str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO pending_actions 
                (invoice_id, action_type, payload, status, idempotency_key, send_id) 
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    invoice_id,
                    'payment_recommendation',
                    json.dumps(payload),
                    'pending',
                    uuid.uuid4().hex, # Internal idempotency key for row creation
                    send_id
                )
            )
        conn.commit()
        return "queued for human approval"
    except Exception as e:
        conn.rollback()
        return f"Error queuing notification: {str(e)}"
    finally:
        conn.close()


class SendNotificationInput(BaseModel):
    invoice_id: int = Field(
        ...,
        description="The database ID of the invoice being notified."
    )
    recommendation: str = Field(
        ...,
        description="The compliance recommendation ('approve' or 'reject')."
    )
    reasoning: str = Field(
        ...,
        description="Detailed justification/reasons for the recommendation, quoting relevant policy rules if applicable."
    )


send_notification_tool = {
    "name": "send_notification",
    "description": (
        "Sends a compliance recommendation notification for an invoice. "
        "Sends a POST request containing invoice_id, recommendation, and reasoning to the configured webhook URL."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "invoice_id": {
                "type": "integer",
                "description": "The database ID of the invoice."
            },
            "recommendation": {
                "type": "string",
                "description": "The recommendation for the invoice, either 'approve' or 'reject'."
            },
            "reasoning": {
                "type": "string",
                "description": "Detailed reasoning/justification for the recommendation, referencing policies if applicable."
            }
        },
        "required": ["invoice_id", "recommendation", "reasoning"]
    }
}

agent_tools = [query_invoices_tool, search_policy_tool, send_notification_tool]

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    print("=== Testing query_invoices ===")
    try:
        print(query_invoices("GitHub"))
    except Exception as err:
        print(f"Error executing query_invoices: {err}")

    print("\n=== Testing search_policy ===")
    try:
        print(search_policy("hotel limit"))
    except Exception as err:
        print(f"Error executing search_policy: {err}")

    print("\n=== Testing send_notification ===")
    try:
        print(send_notification(1, "approve", "test"))
    except Exception as err:
        print(f"Error executing send_notification: {err}")