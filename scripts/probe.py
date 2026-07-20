import os
import itertools
import numpy as np
from openai import OpenAI
from dotenv import load_dotenv

"""
PREDICTION LOG:
Before running the embeddings, I predict the cosine similarity rankings will be:
1. Paraphrase pair (S1 & S2): ~0.85 to 0.90 (Highest similarity)
2. Same topic, different meaning (S3 & S4): ~0.60 to 0.75 (Moderate similarity)
3. Unrelated pair (S5 & S6): ~0.10 to 0.25 (Lowest similarity)
4. All other cross-category pairs will fall between 0.10 and 0.40.

ACTUAL RESULTS (Paste terminal output below after running):
Score: 0.7283 | S1 & S2
Score: 0.4463 | S3 & S4
Score: 0.2544 | S1 & S3
Score: 0.2390 | S2 & S3
Score: 0.2320 | S1 & S4
Score: 0.2207 | S2 & S4
Score: 0.0904 | S3 & S5
Score: 0.0748 | S4 & S6
Score: 0.0606 | S3 & S6
Score: 0.0588 | S4 & S5
Score: 0.0555 | S2 & S6
Score: 0.0510 | S1 & S6
Score: 0.0270 | S5 & S6
Score: 0.0136 | S1 & S5
Score: 0.0094 | S2 & S5

REFLECTION:
My prediction overestimated the similarity scores; the text-embedding-3-small model is much stricter than anticipated (paraphrases scored ~0.73 instead of 0.90). Because unrelated items scored ~0.02 similarity (distance ~0.98) and loosely related cross-pairs scored ~0.25 similarity (distance ~0.75), my pgvector distance threshold of 0.82 perfectly sits in the gap, allowing related context while safely dropping pure hallucinations.
"""

# 1. Six sentences representing the domain
sentences = [
    # Paraphrase pair (Same meaning, different words)
    "Employees are allowed a maximum of 25000 PKR per night for domestic hotel stays.", # S1
    "The daily cap for lodging within the country is strictly set at 25000 PKR.",        # S2
    
    # Same topic, different meaning
    "International flights must be booked in economy class.",                           # S3
    "International flight baggage fees are not reimbursable under any circumstances.",  # S4
    
    # Unrelated pair
    "The new server architecture uses a load balancer for traffic distribution.",       # S5
    "Chocolate chip cookies require baking at 350 degrees for twelve minutes."          # S6
]

def cosine_similarity(a, b):
    """Calculate manual cosine similarity (dot product divided by product of norms)."""
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

def run_probe():
    load_dotenv()
    client = OpenAI(
        base_url="https://models.inference.ai.azure.com",
        api_key=os.environ.get("GITHUB_TOKEN")
    )
    
    print("Vectorizing 6 sentences...")
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=sentences
    )
    
    embeddings = [item.embedding for item in response.data]
    results = []
    
    # Calculate all 15 combinations (6 choose 2)
    for i, j in itertools.combinations(range(len(sentences)), 2):
        score = cosine_similarity(embeddings[i], embeddings[j])
        results.append((score, i+1, j+1))
        
    # Sort by similarity descending (highest first)
    results.sort(reverse=True, key=lambda x: x[0])
    
    print("\n--- COSINE SIMILARITY RESULTS ---")
    for score, i, j in results:
        print(f"Score: {score:.4f} | S{i} & S{j}")
        
    print("\nRemember: This is SIMILARITY (1.0 = identical).")
    print("pgvector <=> uses DISTANCE (0.0 = identical).")
    print("Distance = 1.0 - Similarity.")

if __name__ == "__main__":
    run_probe()