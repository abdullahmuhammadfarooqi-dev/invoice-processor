'''
PREDICTION BEFORE RUNNING:
1. A vs B (Paraphrases) - Highest Similarity
2. C vs D (Same topic, different meaning) - High Similarity
3. A vs C (Different topics, same domain) - Moderate Similarity
4. E vs F (Completely unrelated) - Lowest Similarity
'''

import os
import sys
import numpy as np
from dotenv import load_dotenv
from openai import OpenAI

# 2. Define the sentences
A = "The corporate limit for domestic hotel stays is 25,000 PKR per night."
B = "Employees cannot exceed twenty-five thousand rupees daily for local lodging."
C = "All international flights require C-Suite approval and 14 days notice."
D = "Domestic flights must be booked in Economy Class through the travel desk."
E = "The relational database schema is structured to comply with third normal form."
F = "The homemade macaroni is prepared with garlic paste, soy sauce, and chili without butter."

# 5. Raw Math Implementation for Cosine Similarity
def compute_similarity(vec1, vec2) -> float:
    """Calculates cosine similarity manually using numpy's dot product and norms."""
    dot_product = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(dot_product / (norm1 * norm2))

def main():
    # 3. Load environment and setup client
    load_dotenv()
    
    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        print("Error: GITHUB_TOKEN environment variable is not set.", file=sys.stderr)
        return
        
    client = OpenAI(
        base_url="https://models.inference.ai.azure.com",
        api_key=github_token
    )

    # 4. Vectorization: Exactly one batch embeddings API call
    sentences = [A, B, C, D, E, F]
    print("Requesting embeddings batch from API...")
    try:
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=sentences
        )
    except Exception as e:
        print(f"Error: Embeddings generation failed: {e}", file=sys.stderr)
        return

    # Extract vectors in the corresponding index order
    vectors = [np.array(data.embedding) for data in response.data]
    vA, vB, vC, vD, vE, vF = vectors

    # 6. Calculate similarities for targeted pairs
    results = [
        ("A vs B (Paraphrases)", compute_similarity(vA, vB)),
        ("C vs D (Same topic, different meaning)", compute_similarity(vC, vD)),
        ("A vs C (Different topics, same domain)", compute_similarity(vA, vC)),
        ("E vs F (Completely unrelated)", compute_similarity(vE, vF))
    ]

    # Sort in descending order (highest similarity first)
    sorted_results = sorted(results, key=lambda x: x[1], reverse=True)

    print("\n=== Similarity Calibration Results ===")
    for label, score in sorted_results:
        print(f"{label}: {score:.4f}")
    print("=======================================")

if __name__ == "__main__":
    main()
