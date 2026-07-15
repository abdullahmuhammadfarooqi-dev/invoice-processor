from __future__ import annotations
import logging
import os
from dotenv import load_dotenv
from fastapi import HTTPException
from openai import AsyncOpenAI
from pydantic import ValidationError
from typing import TYPE_CHECKING

from pricing import calculate_cost

if TYPE_CHECKING:
    from api import AnalyzeResponse

# Set up built-in logging
logging.basicConfig(level=logging.INFO)

# Load environment variables
load_dotenv()

MODEL = "gpt-4o-mini"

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

async def analyze_invoice_with_llm(text: str) -> AnalyzeResponse:
    # Local import to prevent circular import at module load time
    from api import AnalyzeResponse

    user_content = f"<invoice>\n{text}\n</invoice>"

    response = await client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        response_format={"type": "json_object"},
    )

    raw_content = response.choices[0].message.content or ""
    cleaned_text = strip_markdown_fences(raw_content)

    try:
        parsed = AnalyzeResponse.model_validate_json(cleaned_text)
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
            {"role": "system", "content": SYSTEM_PROMPT},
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
            messages=retry_messages,
            response_format={"type": "json_object"},
        )

        raw_retry_content = retry_response.choices[0].message.content or ""
        cleaned_retry_text = strip_markdown_fences(raw_retry_content)

        try:
            parsed = AnalyzeResponse.model_validate_json(cleaned_retry_text)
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
