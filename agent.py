import os
import json
from openai import OpenAI
from agent_tools import agent_tools, query_invoices, search_policy, send_notification
from pricing import calculate_cost

def run_agent_loop(invoice_data: dict) -> list:
    """
    Implements the core agentic loop using the OpenAI SDK.
    Runs a while loop with a hard cap of 10 iterations to process tool calls and compliance logic.
    """
    openai_api_key = os.environ.get("OPENAI_API_KEY")
    if not openai_api_key:
        raise ValueError("OPENAI_API_KEY environment variable is not set")

    # Initialize OpenAI client
    client = OpenAI(
        api_key=openai_api_key
    )

    # Convert Anthropic tool schemas to OpenAI format on the fly
    openai_tools = []
    for tool in agent_tools:
        openai_tools.append({
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"]
            }
        })

    # Formulate initial prompt
    prompt = (
        f"You are a compliance and financial audit assistant. Please review the following invoice "
        f"data against the corporate policies. Check past vendor invoices for duplication or pricing anomalies "
        f"using `query_invoices`, search relevant travel, meals, or vendor policy details using `search_policy`, "
        f"and send your final recommendation ('approve' or 'reject') with reasoning using `send_notification`.\n\n"
        f"Invoice Data:\n{json.dumps(invoice_data, indent=2)}"
    )

    messages = [{"role": "user", "content": prompt}]
    
    print("Starting agentic loop (OpenAI)...")
    
    # Initialize Cumulative Token Trackers
    total_input_tokens = 0
    total_output_tokens = 0

    for iteration in range(1, 11):
        print(f"\n--- Iteration {iteration}/10 ---")
        
        try:
            # Switched to gpt-4o-mini for maximum cost efficiency and speed
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                tools=openai_tools,
                temperature=0.1
            )
        except Exception as err:
            print(f"Network error calling API: {err}")
            break

        # Accumulate Tokens for this specific iteration
        if response.usage:
            total_input_tokens += response.usage.prompt_tokens
            total_output_tokens += response.usage.completion_tokens

        response_message = response.choices[0].message
        
        # Append the assistant's message to the conversation so it remembers its own tool calls
        messages.append(response_message)

        # Check if the model wants to call tools
        if response_message.tool_calls:
            for tool_call in response_message.tool_calls:
                tool_id = tool_call.id
                tool_name = tool_call.function.name
                tool_input_str = tool_call.function.arguments
                
                print(f"[{iteration}] Tool Call: {tool_name} | ID: {tool_id} | Input: {tool_input_str}")
                
                # Parse the JSON string arguments into a Python dictionary
                try:
                    tool_input = json.loads(tool_input_str)
                except json.JSONDecodeError:
                    tool_input = {}

                # Execute the matching Python function
                is_error = False
                try:
                    if tool_name == "query_invoices":
                        result = query_invoices(**tool_input)
                    elif tool_name == "search_policy":
                        result = search_policy(**tool_input)
                    elif tool_name == "send_notification":
                        result = send_notification(**tool_input)
                    else:
                        result = f"Error: Tool {tool_name} not found."
                        is_error = True
                except Exception as exc:
                    result = f"Error executing tool: {str(exc)}"
                    is_error = True

                # Log the execution output
                print(f"[{iteration}] Tool Result length: {len(result)} characters")

                # OpenAI requires tool results appended as separate messages with role="tool"
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_id,
                    "name": tool_name,
                    # We pass the is_error flag inside the result to ensure fault tolerance
                    "content": json.dumps({"result": result, "is_error": is_error}) 
                })
        else:
            # If there are no tool calls, the model has reached its final conclusion
            print("\n=== Final Assistant Message ===")
            print(response_message.content)
            break
    else:
        print("Warning: Hard cap of 10 iterations reached.")

    # Calculate and Print Final Agent Run Cost
    total_cost = calculate_cost(total_input_tokens, total_output_tokens)
    print("\n=========================================")
    print(f"🎯 AGENT TASK COMPLETED")
    print(f"📊 Tokens Used : {total_input_tokens} In | {total_output_tokens} Out")
    print(f"💸 Total Cost  : ${total_cost:.6f}")
    print("=========================================\n")

    return messages

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    # Sample mock invoice data
    mock_invoice = {
        "id": 42,
        "vendor_name": "GitHub",
        "due_date": "2026-08-10",
        "listed_total": 250.00,
        "calculated_total": 250.00,
        "math_valid": True,
        "line_items": [
            {"description": "Copilot Enterprise Subscriptions", "amount": 150.00},
            {"description": "GitHub Actions Overage", "amount": 100.00}
        ]
    }

    # Run agent loop
    try:
        conversation_log = run_agent_loop(mock_invoice)
        print("\n=== Conversation Log Successfully Generated ===")
    except Exception as e:
        print(f"Agent execution failed: {e}")