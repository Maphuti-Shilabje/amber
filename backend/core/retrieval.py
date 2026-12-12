import time
from typing import Dict, Any, Optional, List

from backend.config import DEFAULT_SEARCH_LIMIT
from backend.search import hybrid_search, hybrid_search_processes


def search_vault(
    query: str,
    scope: str = "knowledge",
    item_type: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = DEFAULT_SEARCH_LIMIT,
    mode: str = "hybrid",
) -> Dict[str, Any]:
    """
    Unified retrieval across Amber Knowledge (items) and Processes.

    scope:
      - "knowledge": search V1/V2 items only (default for backwards-compatible /api/search)
      - "processes": search structured processes only
      - "all": search both knowledge items and processes, merged by score
    mode:
      - "hybrid": BM25 + dense vector RRF
      - "lexical": zero-overhead SQLite FTS5 BM25 only
    """
    start = time.time()
    results: List[Dict[str, Any]] = []

    if scope in ("knowledge", "all"):
        item_hits = hybrid_search(
            query=query,
            item_type=item_type,
            limit=limit,
            mode=mode,
        )
        for hit in item_hits:
            hit.setdefault("record_kind", "knowledge")
            results.append(hit)

    if scope in ("processes", "all"):
        proc_hits = hybrid_search_processes(
            query=query,
            category=category,
            limit=limit,
            mode=mode,
        )
        for hit in proc_hits:
            hit.setdefault("record_kind", "process")
            results.append(hit)

    if scope == "all":
        results.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        results = results[:limit]

    elapsed_ms = round((time.time() - start) * 1000, 2)
    return {
        "query": query,
        "scope": scope,
        "total_hits": len(results),
        "elapsed_ms": elapsed_ms,
        "results": results,
    }
