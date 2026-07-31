import psycopg2
import os
from dotenv import load_dotenv

load_dotenv()
conn = psycopg2.connect(os.environ.get('DATABASE_URL'))
cur = conn.cursor()
cur.execute("UPDATE pending_actions SET status = 'pending';")
conn.commit()
print("Action status reset to pending!")