import os
import sys
import psycopg2
from dotenv import load_dotenv
from openai import OpenAI

def main():
    # 1. Environment & Setup
    load_dotenv()

    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        print("Error: GITHUB_TOKEN environment variable is not set.", file=sys.stderr)
        return

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("Error: DATABASE_URL environment variable is not set.", file=sys.stderr)
        return

    # Initialize OpenAI client pointing to GitHub Models API
    client = OpenAI(
        base_url="https://models.inference.ai.azure.com",
        api_key=github_token
    )

    # 2. Get the Question
    if len(sys.argv) > 1:
        question = sys.argv[1]
    else:
        question = "What is the maximum allowed limit for an overnight hotel stay?"
        
    # 3. Query Vectorization
    print(f"Question: '{question}'\n")
    print("Generating embedding for the query...")
    try:
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=[question]
        )
        question_embedding = response.data[0].embedding
        vector_str = f"[{','.join(map(str, question_embedding))}]"
    except Exception as e:
        print(f"Error: Failed to generate query embedding: {e}", file=sys.stderr)
        return

    print("Embedding generated successfully. Querying database...\n")

    # 4. pgvector Semantic Search
    try:
        conn = psycopg2.connect(database_url)
        try:
            with conn.cursor() as cur:
                query = """
                    SELECT document_name, chunk_index, content, (embedding <=> %s::vector) AS distance
                    FROM chunks
                    ORDER BY distance ASC
                    LIMIT 3;
                """
                cur.execute(query, (vector_str,))
                rows = cur.fetchall()

                print("=== Top 3 Semantic Search Results ===")
                for idx, row in enumerate(rows):
                    doc_name, chunk_idx, content, distance = row
                    print(f"Rank {idx + 1} - Cosine Distance: {distance:.4f}")
                    print(f"Document: {doc_name} (Chunk Index: {chunk_idx})")
                    print("Content:")
                    print(content.strip())
                    print("-" * 50)
                print("=====================================")
        finally:
            conn.close()
    except Exception as e:
        print(f"Error: Database query failed: {e}", file=sys.stderr)
        return

if __name__ == "__main__":
    main()