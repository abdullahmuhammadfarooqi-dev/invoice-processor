import os
import sys
import argparse
import psycopg2
from dotenv import load_dotenv
from openai import OpenAI

# Global Constants for manual chunking
CHUNK_SIZE = 2400
CHUNK_OVERLAP = 240

def manual_chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Manually chunks raw text into parts using index arithmetic and a native python while loop.
    No external framework wrappers are used.
    """
    if size <= overlap:
        raise ValueError("CHUNK_SIZE must be greater than CHUNK_OVERLAP")
        
    chunks = []
    text_len = len(text)
    start = 0
    
    while start < text_len:
        end = min(start + size, text_len)
        chunk = text[start:end]
        
        cleaned = chunk.strip()
        if cleaned:
            chunks.append(cleaned)
            
        if end >= text_len:
            break
            
        start += (size - overlap)
        
    return chunks

def main():
    # 1. Environment & Setup
    load_dotenv()

    # Default to global constants
    chunk_size = CHUNK_SIZE
    chunk_overlap = CHUNK_OVERLAP

    # Check for CLI overrides
    if len(sys.argv) == 3:
        try:
            chunk_size = int(sys.argv[1])
            chunk_overlap = int(sys.argv[2])
        except ValueError:
            print("Warning: CLI arguments must be integers. Falling back to default constants.", file=sys.stderr)

    # Print out active settings for verification
    print(f"Active CHUNK_SIZE: {chunk_size}")
    print(f"Active CHUNK_OVERLAP: {chunk_overlap}\n")
    
    # Updated to use official OpenAI API Key
    openai_api_key = os.environ.get("OPENAI_API_KEY")
    if not openai_api_key:
        print("Error: OPENAI_API_KEY environment variable is not set.", file=sys.stderr)
        return
        
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("Error: DATABASE_URL environment variable is not set.", file=sys.stderr)
        return

    # Initialize OpenAI client using official API
    client = OpenAI(
        api_key=openai_api_key,
    )

    # 3. Processing Pipeline: Read docs/
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    docs_dir = os.path.join(base_dir, "docs")
    
    if not os.path.exists(docs_dir):
        # Fallback if executed directly within script root
        base_dir = os.path.dirname(os.path.abspath(__file__))
        docs_dir = os.path.join(base_dir, "docs")
        if not os.path.exists(docs_dir):
            print(f"Error: docs/ directory not found at {docs_dir}", file=sys.stderr)
            return
        
    chunk_collection = []
    
    for filename in sorted(os.listdir(docs_dir)):
        if filename.endswith(".txt") or filename.endswith(".md"):
            filepath = os.path.join(docs_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()
            except Exception as e:
                print(f"Warning: Failed to read {filename}: {e}", file=sys.stderr)
                continue
                
            chunks = manual_chunk_text(content, chunk_size, chunk_overlap)
            for idx, chunk_content in enumerate(chunks):
                chunk_collection.append({
                    "document_name": filename,
                    "chunk_index": idx,
                    "content": chunk_content
                })

    # 4. Verification Print
    print("=== Verification Print: First 3 Chunks ===")
    for i, c in enumerate(chunk_collection[:3]):
        print(f"--- Chunk {i+1} ({c['document_name']}, Index {c['chunk_index']}) ---")
        print(c['content'])
        print("=" * 40)
    print(f"Total count of processed chunks: {len(chunk_collection)}")
    print("=========================================\n")

    if not chunk_collection:
        print("No chunks to process.", file=sys.stderr)
        return

    # 5. Defeating N+1 with Batching: Generate Embeddings exactly ONCE
    texts = [c["content"] for c in chunk_collection]
    api_calls_count = 0
    
    print("Calling OpenAI Embedding API in batch...")
    try:
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=texts
        )
        api_calls_count += 1
    except Exception as e:
        print(f"Error: Failed to generate embeddings via OpenAI API: {e}", file=sys.stderr)
        return
        
    print(f"Embeddings generated successfully. API calls made: {api_calls_count}\n")
    
    # Map returned vectors back to their corresponding chunk dictionaries
    for i, item in enumerate(response.data):
        # Format the embedding vector as a string representation compatible with pgvector: '[v1, v2, ...]'
        vector_str = f"[{','.join(map(str, item.embedding))}]"
        chunk_collection[i]["embedding"] = vector_str

    # 6. Bulk Database Commit
    print("Connecting to database...")
    try:
        conn = psycopg2.connect(database_url)
        try:
            # Ensure chunks table exists with vector support
            with conn.cursor() as cur:
                try:
                    cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                    conn.commit()
                except Exception:
                    conn.rollback()
                    
                try:
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS chunks (
                            id SERIAL PRIMARY KEY,
                            document_name VARCHAR(255) NOT NULL,
                            chunk_index INT NOT NULL,
                            content TEXT NOT NULL,
                            embedding vector(1536)
                        );
                    """)
                    conn.commit()
                except Exception:
                    conn.rollback()

            # Execute TRUNCATE and bulk INSERT in a single transaction block
            with conn.cursor() as cur:
                print("Clearing old chunk states...")
                cur.execute("TRUNCATE TABLE chunks;")
                
                print("Executing bulk database insert...")
                insert_query = """
                    INSERT INTO chunks (document_name, chunk_index, content, embedding)
                    VALUES (%s, %s, %s, %s)
                """
                records = [
                    (c["document_name"], c["chunk_index"], c["content"], c["embedding"])
                    for c in chunk_collection
                ]
                cur.executemany(insert_query, records)
                
            conn.commit()
            print("Bulk database commit completed successfully!")
            
        finally:
            conn.close()
            
    except Exception as e:
        print(f"Error: Database transaction failed: {e}", file=sys.stderr)
        return

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Wipe database and re-embed")
    args = parser.parse_args()

    if args.reset:
        print("Reset flag provided. Wiping and rebuilding vector database...")
        main()
    else:
        print("Skipping ingestion to save costs. Run with 'python chunk_doc.py --reset' to rebuild the database.")