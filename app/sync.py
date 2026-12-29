from pathlib import PurePosixPath
from app.aws import client
from app.config import settings
from app.db import connection_docs
from worker.ingest import process_s3_key

DEPARTMENTS = {"hr", "finance", "engineering", "general", "marketing"}
pages = client("s3").get_paginator("list_objects_v2").paginate(Bucket=settings().BUCKET_NAME, Prefix="documents/")
for page in pages:
    for obj in page.get("Contents", []):
        key = obj["Key"]
        print("Found:", key)
        path = PurePosixPath(key)
        group = path.parent.name.lower()
        if group not in DEPARTMENTS or path.suffix.lower() not in {".pdf", ".docx", ".txt", ".md",".csv"}:
            continue
        with connection_docs() as conn:
            conn.execute(
                "INSERT INTO documents (s3_key, title, user_id, owner_sub, allowed_groups) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (s3_key) DO NOTHING",
                (key, path.stem, "technohub", "admin", [group]))
        try:
            process_s3_key(key)
        except Exception as e:
            print("Failed:", key, e)

print("Sync finished")