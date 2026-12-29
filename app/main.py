import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from app.auth import login, create_token, read_token
from app.graph import make_graph
from pathlib import Path
from fastapi.responses import FileResponse
from app.observability import  initialize,trace
import logging
from app.db import save_turn,load_history
logging.basicConfig(level=logging.INFO)
for noisy in ("nemoguardrails", "pinecone", "httpx"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
initialize()
bearer = HTTPBearer()
app = FastAPI(title='Techno hub RBAC chatbot')
graph=make_graph()

class Login(BaseModel):
    user_id: str
    password: str

class Question(BaseModel):
    question: str
@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
@app.post("/login")
@trace("login")
def do_login(body: Login):
    p=login(body.user_id,body.password)
    if not p:
        raise HTTPException(401,'invalid user ID or password')
    return {"token": create_token(p)}
def current_user(cred=Depends(bearer)):
    try:
        return read_token(cred.credentials)
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid or expired token")
@app.post("/ask")
async def ask(body: Question,p=Depends(current_user)):
     out = await graph.ainvoke({'question':body.question,'principal':p,'history':load_history(user_id=p.sub)})
     if out.get('status')=='ok':
         save_turn(user_id=p.sub,question=body.question,answer=out.get('answer',""))
     return {"answer": out.get("answer"), "status": out.get("status"),
            "sources": out.get("sources", [])}
