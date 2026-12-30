import logging
from pathlib import Path
from functools import lru_cache
from flashrank import Ranker, RerankRequest
log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "flashrank"
@lru_cache(maxsize=1)
def get_ranker():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return Ranker(cache_dir=str(CACHE_DIR))

def re_rank(query: str, docs: list, top_n: int = 3) -> list:
    if not docs:
        return []
    try:
        passages = [{"id": i, "text": d.chunk_text} for i, d in enumerate(docs)]
        results = get_ranker().rerank(RerankRequest(query=query, passages=passages))

        log.info(f"reranking {len(results)} passages")
        return [docs[r["id"]] for r in results[:top_n]]
    except Exception:
        log.exception("Reranking failed; keeping search order")
        return docs[:top_n]


