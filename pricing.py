# Source: https://openai.com/api/pricing/
INPUT_PRICE_PER_MILLION = 0.150
OUTPUT_PRICE_PER_MILLION = 0.600

def calculate_cost(input_tokens: int, output_tokens: int) -> float:
    """Computes the total cost of the LLM call in dollars."""
    input_cost = (input_tokens / 1_000_000) * INPUT_PRICE_PER_MILLION
    output_cost = (output_tokens / 1_000_000) * OUTPUT_PRICE_PER_MILLION
    return input_cost + output_cost
