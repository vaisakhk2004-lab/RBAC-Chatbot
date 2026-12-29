from datetime import datetime, timedelta, timezone
import jwt
from app.config import settings
from app.db import connection_employee
from app.principal import Principal
COMPANY = "technohub"
def login(user_id, password):
    with connection_employee() as conn:
        creds = conn.execute(
            "SELECT * FROM employees WHERE user_id=%s AND password=crypt(%s, password)",
            (user_id, password)).fetchone()
    if not creds:
        return None
    return Principal(sub=creds["user_id"], tenant=COMPANY,
                     groups=list({creds["category"].lower(), "general"}))

def create_token(p):
    return jwt.encode({"sub": p.sub, "tenant": p.tenant, "groups": p.groups,
                       "exp": datetime.now(timezone.utc) + timedelta(minutes=30)},
                      settings().JWT_SECRET, algorithm="HS256")
def read_token(token):
    c = jwt.decode(token, settings().JWT_SECRET, algorithms=["HS256"],
                   options={"require": ["sub", "tenant", "groups", "exp"]})
    return Principal(sub=c["sub"], tenant=c["tenant"], groups=c["groups"])