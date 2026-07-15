import os
import psycopg2
from dotenv import load_dotenv

def main():
    # Load environment variables from .env
    load_dotenv()

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("Error: DATABASE_URL environment variable is not set in .env")
        return

    # Locate schema.sql in the same directory as this script
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    if not os.path.exists(schema_path):
        print(f"Error: schema.sql not found at {schema_path}")
        return

    try:
        # Read the contents of schema.sql
        with open(schema_path, "r", encoding="utf-8") as f:
            sql_script = f.read()
    except Exception as e:
        print(f"Error: Failed to read schema.sql: {e}")
        return

    print("Connecting to database...")
    try:
        # Connect to the database using psycopg2
        conn = psycopg2.connect(database_url)
        try:
            with conn.cursor() as cur:
                print("Executing database reset (dropping and recreating tables)...")
                cur.execute(sql_script)
            conn.commit()
            print("Database reset successfully!")
        except Exception as db_err:
            conn.rollback()
            print(f"Error: Failed to execute SQL: {db_err}")
        finally:
            conn.close()
    except Exception as conn_err:
        print(f"Error: Failed to connect to the database: {conn_err}")

if __name__ == "__main__":
    main()
