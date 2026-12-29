import os
from pathlib import Path
import sys
import psycopg
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
SCHEMA=ROOT/"infra"/ "schema.sql"
load_dotenv(ROOT/".env")
REQUIRED = ('documents', 'feedback', 'audit_events', 'approvals', 'chat_messages')
def main():
    database_url = os.getenv("DATABASE_URL","").strip()
    if not database_url:
        print("DATABASE_URL not set")
        return 1
    if not SCHEMA.is_file():
        print(f"Schema file not found at {SCHEMA}")
        return 1
    print('connecting to  RENDER database..')
    try:
        with psycopg.connect(database_url,connect_timeout=15) as conn:
            with conn.transaction():
                conn.execute(SCHEMA.read_text(encoding="utf-8"))
            with conn.cursor() as cur:
                cur.execute('SELECT current_database()')
                db=cur.fetchone()[0]
                print(db)
                for table in REQUIRED:
                    cur.execute('SELECT to_regclass(%s)',(f'public.{table}',))
                    if cur.fetchone()[0] is None:
                        raise RuntimeError(f'Missing table: {table}')
                print(f'SUCCESS: Database {db!r} initialized; verified {len(REQUIRED)} tables.')
                print('You can safely rerun this script. Existing rows are preserved.')
                return 0
    except  Exception as e:
        print(f'ERROR: Database initialization failed: {type(e).__name__}: {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())


