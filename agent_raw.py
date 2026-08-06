import os
import json
import httpx
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.environ.get("OPENAI_API_KEY")
URL = "https://api.openai.com/v1/chat/completions"

# Manually mapped tool schema
tools = [{
    "type": "function",
    "function": {
        "name": "send_notification",
        "description": "Secures a compliance recommendation in the pending queue.",
        "parameters": {
            "type": "object",
            "properties": {
                "invoice_id": {"type": "integer"},
                "recommendation": {"type": "string"},
                "reasoning": {"type": "string"}
            },
            "required": ["invoice_id", "recommendation", "reasoning"]
        }
    }
}]

def mock_send_notification(invoice_id, recommendation, reasoning):
    return "queued for human approval"

def run_raw_agent(invoice_data):
    messages = [{
        "role": "user",
        "content": f"Review this invoice and send a notification: {json.dumps(invoice_data)}"
    }]
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    print("Starting Raw HTTP Agent Loop...")
    
    for iteration in range(1, 11):
        print(f"\n--- Iteration {iteration} ---")
        payload = {
            "model": "gpt-4o-mini",
            "messages": messages,
            "tools": tools,
            "temperature": 0.1
        }
        
        response = httpx.post(URL, headers=headers, json=payload, timeout=15.0)
        response.raise_for_status()
        response_data = response.json()
        
        message = response_data["choices"][0]["message"]
        messages.append(message) # Append the assistant's response exactly as-is
        
        finish_reason = response_data["choices"][0]["finish_reason"]
        
        if finish_reason == "tool_calls":
            for tool_call in message["tool_calls"]:
                tool_id = tool_call["id"]
                name = tool_call["function"]["name"]
                args = json.loads(tool_call["function"]["arguments"])
                
                print(f"Executing Tool: {name} (ID: {tool_id})")
                
                if name == "send_notification":
                    result = mock_send_notification(**args)
                else:
                    result = "Error: Tool not found"
                
                # Manually construct the tool_result block mapping to the exact tool_use_id
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_id,
                    "name": name,
                    "content": result
                })
        elif finish_reason == "stop":
            print("\n=== Final Response ===")
            print(message.get("content"))
            break
    else:
        print("Max iterations reached.")

if __name__ == "__main__":
    test_invoice = {"id": 99, "vendor": "GitHub", "total": 100}
    run_raw_agent(test_invoice)