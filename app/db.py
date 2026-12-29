import json
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from psycopg.conninfo import conninfo_to_dict
from app.aws import client
from app.config import settings
import uuid
@contextmanager
def connection_docs():
    url = settings().DATABASE_URL
    if not url:
        raise RuntimeError("DATABASE_URL is missing from .env")
    with psycopg.connect(url, row_factory=dict_row, connect_timeout=10) as connection:
        yield connection

def audit(conn, actor, tenant, action, detail):
    conn.execute('INSERT INTO audit_events (actor,user_id,action,details) VALUES (%s,%s,%s,%s)',
                 (actor, tenant, action, json.dumps(detail)))
@contextmanager
def connection_employee():
    url = settings().EMPLOYEE_DATABASE_URL
    if not url:
        raise RuntimeError("DATABASE_URL is missing from .env")
    p = conninfo_to_dict(url)
    token = client("rds").generate_db_auth_token(
        DBHostname=p["host"], Port=int(p["port"]), DBUsername=p["user"])
    with psycopg.connect(url, password=token, row_factory=dict_row, connect_timeout=10) as conn:
        yield conn

def load_history(user_id, limit=5):
    with connection_docs() as conn:
        rows = conn.execute(
            "SELECT role, content FROM chat_messages WHERE user_id=%s "
            "ORDER BY id DESC LIMIT %s", (user_id, limit)).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

def save_turn(user_id, question, answer):
    conversation_id = uuid.uuid5(uuid.NAMESPACE_DNS, user_id)
    with connection_docs() as conn:
        for role, content in (("user", question), ("assistant", answer)):
            conn.execute(
                "INSERT INTO chat_messages (user_id, role,content,conversation_id) VALUES (%s,%s,%s,%s)",
                (user_id, role, content,conversation_id))

