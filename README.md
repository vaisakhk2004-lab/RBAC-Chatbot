# Techno Hub RBAC Assistant

> A department-aware company knowledge assistant that answers employee questions from internal documents, without exposing one department's data to another.

## Overview and key features

Employees sign in and ask questions in a web chat. Retrieval is filtered by department before anything reaches the language model.

- **Login:** bcrypt password hashes (`pgcrypto`) and JWT sessions (30 minutes)
- **Access control:** `hr`, `finance`, `engineering`, `marketing`, plus `general` for everyone
- **dataset:** used dataset from CODEBASICS resume challenge 2026
- **Retrieval:** dense vector search in Pinecone, with text search for record IDs such as employee IDs
- **Reranking:** FlashRank reorders retrieved chunks and keeps the best 3
- **Guardrails:** NeMo Guardrails (regex, PII, off-topic, small talk) and Amazon Bedrock Guardrails
- **Ingestion:** PDF, DOCX, TXT, MD and CSV files from Amazon S3
- **Chat history:** stored in PostgreSQL for follow-up questions
- **Tracing:** GlassFlow Rius (optional)
- **Deployment:** Docker Compose on Amazon EC2, using an IAM role instead of stored AWS keys

**Stack:** Python, FastAPI, LangGraph, Amazon Bedrock (Nova Lite, Cohere Embed v4), FlashRank, Pinecone, Aurora PostgreSQL, Amazon S3, Docker, Amazon EC2.

## Architecture

### Deployment

```mermaid
flowchart LR
    U[Browser] -->|port 8000| C
    subgraph EC2[Amazon EC2]
        C[Docker container: FastAPI]
    end
    R[IAM role] -.temporary credentials.-> C
    C --> DB[(Aurora PostgreSQL: 2 databases)]
    C --> P[(Pinecone)]
    C --> B[Amazon Bedrock]
    C --> S[(Amazon S3)]
    C --> T[GlassFlow Rius]
```

### Question flow

```mermaid
flowchart LR
    Q[Question] --> I[Input guardrails]
    I --> R[Retrieve from Pinecone]
    R --> K[Rerank with FlashRank]
    K -->|no match| N[No evidence reply]
    K --> G[Generate with Bedrock]
    G --> O[Output guardrails]
    O --> A[Answer and sources]
```

Semantic questions fetch 10 candidates, drop those below `MIN_SCORE`, then rerank them and pass the top 3 to the model. Record ID lookups skip reranking.

```
app/
  main.py          # API routes
  auth.py          # login and JWT
  principal.py     # signed-in user
  graph.py         # LangGraph workflow
  vector.py        # Pinecone access
  <RERANKER_FILE>  # FlashRank reranking
  aws.py           # Bedrock and S3 clients
  db.py            # database connections
  sync.py          # registers S3 files and ingests them
  guardrails/      # config.yml, flows, actions
  static/          # web page
worker/
  ingest.py        # parse, chunk, embed, upsert
Dockerfile
docker-compose.yml
.dockerignore
requirements.txt
pyproject.toml
```

### Databases

Credentials are kept apart from application data in two PostgreSQL databases.

| Database | Setting | Tables |
|---|---|---|
| Employee credentials | `EMPLOYEE_DATABASE_URL` | `employees` (`user_id`, `password`, `category`) |
| Documents | `DATABASE_URL` | `documents`, `audit_events`, `chat_messages` |

## Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- AWS account with Aurora PostgreSQL, S3, Bedrock model access and a Bedrock Guardrail
- AWS credentials allowing Bedrock, S3 and `rds-db:connect`
- Pinecone API key
- GlassFlow Rius API key (optional)

## Installation

```bash
git clone https://github.com/vaisakhk2004-lab/RBAC-Chatbot.git
cd RBAC-Chatbot
uv sync
```

The first reranking request downloads the FlashRank model, so it needs internet access and is slower.

Create a `.env` file (see [Configuration](#configuration)), then enable `pgcrypto` in the employee database:

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;
```

Add an employee:

```sql
INSERT INTO employees (user_id, password, category)
VALUES ('<USER_ID>', crypt('<STRONG_PASSWORD>', gen_salt('bf', 12)), 'hr');
```

The `documents`, `audit_events` and `chat_messages` tables must already exist. Schema script: `<PATH_TO_SCHEMA_SQL>`.

## Configuration

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | empty | Documents database |
| `EMPLOYEE_DATABASE_URL` | Yes | empty | Employee database |
| `JWT_SECRET` | Yes | empty | Random string, 32+ characters |
| `PINECONE_API_KEY` | Yes | empty | Pinecone key |
| `PINECONE_HOST_INDEX` | Yes | `enterprise - rag` | Index **name** |
| `BUCKET_NAME` | Yes | `<YOUR_BUCKET>` | S3 bucket |
| `AWS_GUARDRAIL_ID` | Yes | `<YOUR_GUARDRAIL_ID>` | Bedrock Guardrail ID |
| `AWS_GUARDRAIL_VERSION` | Yes | `1` | Published guardrail version |
| `AWS_LOCATION` | No | `ap-southeast-2` | AWS region |
| `MODEL` | No | `amazon.nova-lite-v1:0` | Answer model. In Sydney use `apac.amazon.nova-lite-v1:0` |
| `EMBEDDING_MODEL` | No | `global.cohere.embed-v4:0` | Embedding model |
| `EMBEDDING_DIM` | No | `1024` | Vector size |
| `PINECONE_CLOUD` | No | `aws` | Cloud for a new index |
| `PINECONE_REGION` | No | `us-east-1` | Region for a new index |
| `MIN_SCORE` | No | `0.3` | Minimum similarity score |
| `BATCH_SIZE` | No | `2` | Texts per embedding call (`50` is faster) |
| `MAX_UPLOAD_BYTES` | No | `10485760` | Largest file to ingest |
| `AWS_ACCESS_KEY_ID` | No | empty | Set both keys, or neither |
| `AWS_SECRET_ACCESS_KEY` | No | empty | Leave empty to use an IAM role |
| `RIUS_API_KEY` | No | empty | Enables tracing |
| `RIUS_DISABLED` | No | `false` | Turns tracing off |

The guardrail model is set separately in `app/guardrails/config.yml`.

## Usage

### Add documents

The folder decides who can read a file.

```bash
aws s3 cp <FILE> s3://<YOUR_BUCKET>/documents/finance/
uv run python -m app.sync
```

### Run the app

```bash
uv run uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`. Interactive API docs are at `/docs`.

### API

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | None | Web chat |
| `POST` | `/login` | None | Returns a token |
| `POST` | `/ask` | Bearer | Answers a question |

```bash
curl -X POST http://127.0.0.1:8000/login \
  -H "Content-Type: application/json" \
  -d '{"user_id": "<USER_ID>", "password": "<PASSWORD>"}'
```

```json
{ "token": "<JWT>" }
```

```bash
curl -X POST http://127.0.0.1:8000/ask \
  -H "Authorization: Bearer <JWT>" \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the leave policy?"}'
```

```json
{
  "answer": "<ANSWER_WITH_CITATIONS>",
  "status": "ok",
  "sources": [{ "index": 1, "title": "<TITLE>", "text": "<EXCERPT>" }]
}
```

### Limitations

- Deleting a file from S3 does not delete its chunks from Pinecone.
- Scanned PDFs need OCR, which is not included.
- Users cannot upload files yet.

## Docker

```bash
docker compose up -d --build
docker compose logs -f
```

Regenerate `requirements.txt` after changing dependencies:

```bash
uv export --format requirements-txt --no-hashes --no-dev --no-emit-project -o requirements.txt
```

## Deploy to AWS EC2

1. **IAM role:** create an EC2 role allowing `bedrock:InvokeModel`, `bedrock:ApplyGuardrail`, `s3:GetObject`, `s3:PutObject`, `s3:ListBucket` and `rds-db:connect`. Scope it to your own resources.
2. **Instance:** launch Ubuntu 24.04 (for example `t3.medium`) and attach the role.
3. **Metadata:** set the hop limit to `2`, so the container can use the role.

```bash
aws ec2 modify-instance-metadata-options --instance-id <INSTANCE_ID> \
  --http-put-response-hop-limit 2 --http-endpoint enabled
```

4. **Security group:** allow ports `22` and `8000` from your IP only.
5. **Install Docker** on the server, then reconnect:

```bash
sudo apt update
sudo apt install -y git docker.io docker-compose-v2
sudo usermod -aG docker ubuntu
```

6. **Start the app:** clone the repository, add a `.env` without AWS access keys, then run:

```bash
docker compose -p technohub up -d --build
```

7. **Verify:**

```bash
curl -I http://localhost:8000/docs
docker compose -p technohub exec app python -c "from app.aws import client; print(client('sts').get_caller_identity()['Arn'])"
```

To update a running server:

```bash
git pull
docker compose -p technohub up -d --build
```

### Troubleshooting

| Symptom | Check |
|---|---|
| `Unable to locate credentials` | Role attached and hop limit is `2` |
| Page does not load | Security group allows port `8000` |
| Database timeout | Aurora network settings allow the server |
| `.env` changes ignored | Run `docker compose -p technohub up -d` |

> **Note:** this setup serves plain HTTP. Add HTTPS before real users sign in.

## Contributing and license

1. Fork the repository and create a branch.
2. Keep changes focused and describe how you tested them.
3. Never commit `.env`, keys or real employee data.
4. Open a pull request.

