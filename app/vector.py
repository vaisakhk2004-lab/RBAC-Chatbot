from functools import lru_cache
import logging

from pinecone import Pinecone, SchemaBuilder
from pinecone.errors.exceptions import NotFoundError

from app.config import settings
from app.observability import trace

log = logging.getLogger(__name__)
VECTOR_FIELD = "embedding"
def search_id(emp_id, user, groups, limit: int = 5):
    return index().documents.search(
        namespace=name(user=user),
        top_k=limit,
        score_by=[{"type": "text", "field": "chunk_text", "query": emp_id}],
        filter={"allowed_groups": {"$in": list(groups)}},
        include_fields=["title", "chunk_text"])
@lru_cache
def index():
    s = settings()
    if not s.PINECONE_API_KEY:
        raise RuntimeError("PINECONE API key not set")
    if not s.PINECONE_HOST_INDEX:
        raise RuntimeError("PINECONE host index not set")
    pc = Pinecone(api_key=s.PINECONE_API_KEY)
    index_name = s.PINECONE_HOST_INDEX

    try:
        info = pc.indexes.describe(index_name)
    except NotFoundError:
        log.info("Creating Pinecone index %s (field=%s, dimension=%d, metric=cosine)",
                 index_name, VECTOR_FIELD, s.EMBEDDING_DIM)
        schema = (
            SchemaBuilder()
            .add_dense_vector_field(VECTOR_FIELD, dimension=s.EMBEDDING_DIM, metric="cosine")
            .add_string_field("title", full_text_search=True)
            .add_string_field("chunk_text", full_text_search=True)
            .build()
        )
        pc.indexes.create(
            name=index_name,
            schema=schema,
            deployment={"deployment_type": "managed",
                        "cloud": s.PINECONE_CLOUD, "region": s.PINECONE_REGION},
        )
        info = pc.indexes.describe(index_name)

    if VECTOR_FIELD not in info.schema.fields:
        raise RuntimeError(
            f"Index {index_name} has no '{VECTOR_FIELD}' field "
            f"(fields: {list(info.schema.fields)}). Delete it and let this function recreate it."
        )

    log.info("Pinecone index %s is ready", index_name)
    return pc.index(name=index_name)

def name(user):
    return "Tenant_" + user

@trace("upsert")
def upsert(vectors, user):
    docs = []
    for v in vectors:
        meta = dict(v.get("metadata") or {})
        docs.append({"_id": v["id"], VECTOR_FIELD: list(v["values"]), **meta})
    return index().documents.upsert(namespace=name(user=user), documents=docs)

@trace("search")
def search(vector, user, groups, limit: int = 5):
    acl = {"$or": [
        {"allowed_groups": {"$in": list(groups)}},
        {"user": {"$eq": user}},
    ]}
    return index().documents.search(
        namespace=name(user=user),
        top_k=limit,
        score_by=[{"type": "dense_vector", "field": VECTOR_FIELD, "values": list(vector)}],
        filter=acl,
        include_fields=["title", "chunk_text"],)

@trace("delete_document")
def delete_document(tenant, ids):
    if ids:
        index().documents.delete(namespace=name(tenant), ids=ids)