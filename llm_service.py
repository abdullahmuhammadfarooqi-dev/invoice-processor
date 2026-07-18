from __future__ import annotations
import logging
import os
from dotenv import load_dotenv
from fastapi import HTTPException
from openai import AsyncOpenAI
from pydantic import ValidationError
from typing import TYPE_CHECKING

from pricing import calculate_cost
from analyzer.db import get_connection, save_invoice

if TYPE_CHECKING:
    from api import LLMExtraction

# Set up built-in logging
logging.basicConfig(level=logging.INFO)

# Load environment variables
load_dotenv()

MODEL = "gpt-4o-mini"
MAX_TOKENS = 1000

# Read the system prompt at startup
PROMPT_PATH = os.path.join(os.path.dirname(__file__), "prompts", "analyze_v1.txt")
with open(PROMPT_PATH, "r", encoding="utf-8") as f:
    SYSTEM_PROMPT = f.read()

# Initialize the asynchronous OpenAI client
client = AsyncOpenAI(
    base_url="https://models.inference.ai.azure.com",
    api_key=os.environ.get("GITHUB_TOKEN"),
)

def strip_markdown_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()

async def analyze_invoice_with_llm(text: str, context: str = "") -> LLMExtraction:
    from api import LLMExtraction

    user_content = f"<invoice>\n{text}\n</invoice>"
    system_content = SYSTEM_PROMPT.replace("{context}", context)

    response = await client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
        ],
        response_format={"type": "json_object"},
    )

    raw_content = response.choices[0].message.content or ""
    cleaned_text = strip_markdown_fences(raw_content)

    try:
        parsed = LLMExtraction.model_validate_json(cleaned_text)
        usage = response.usage
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        cost = calculate_cost(prompt_tokens, completion_tokens)
        logging.info(
            f"tokens_in={prompt_tokens} tokens_out={completion_tokens} "
            f"cost_dollars={cost:.6f} prompt_version=v1"
        )
        return parsed
    except ValidationError as e:
        retry_messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
            {"role": "assistant", "content": raw_content},
            {
                "role": "user",
                "content": (
                    f"The response was invalid JSON or did not match the required schema. "
                    f"Validation error details:\n{str(e)}\n\n"
                    f"Please correct the JSON output according to the schema errors above."
                )
            }
        ]

        retry_response = await client.chat.completions.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            messages=retry_messages,
            response_format={"type": "json_object"},
        )

        raw_retry_content = retry_response.choices[0].message.content or ""
        cleaned_retry_text = strip_markdown_fences(raw_retry_content)

        try:
            parsed = LLMExtraction.model_validate_json(cleaned_retry_text)
            usage = retry_response.usage
            prompt_tokens = usage.prompt_tokens if usage else 0
            completion_tokens = usage.completion_tokens if usage else 0
            cost = calculate_cost(prompt_tokens, completion_tokens)
            logging.info(
                f"tokens_in={prompt_tokens} tokens_out={completion_tokens} "
                f"cost_dollars={cost:.6f} prompt_version=v1"
            )
            return parsed
        except ValidationError as e2:
            raise HTTPException(
                status_code=502,
                detail=f"Failed to parse invoice after retry. ValidationError: {str(e2)}"
            )

async def process_invoice_pipeline(text: str, context: str = "") -> dict:
    # 1. AI Extraction
    parsed_invoice = await analyze_invoice_with_llm(text, context)
    
    # 2. Python Native Math Check
    calculated_total = sum(item.amount for item in parsed_invoice.line_items) + parsed_invoice.tax
    math_valid = abs(calculated_total - parsed_invoice.listed_total) <= 0.01
    
    # 3. Database Commit
    conn = get_connection()
    try:
        save_invoice(conn, parsed_invoice, calculated_total, math_valid, source_file="API_Request", prompt_version="v1")
    finally:
        conn.close()
        
    # 4. Return the data dictionary
    return {
        "vendor_name": parsed_invoice.vendor_name,
        "due_date": parsed_invoice.due_date,
        "currency": parsed_invoice.currency,
        "tax": parsed_invoice.tax,
        "line_items": parsed_invoice.line_items,
        "listed_total": parsed_invoice.listed_total,
        "calculated_total": round(calculated_total, 2),
        "math_valid": math_valid,
        "policy_compliance_notes": parsed_invoice.policy_compliance_notes
    }