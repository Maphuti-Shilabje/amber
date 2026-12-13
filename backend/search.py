import logging
import math
import re
import time
import threading
import gc
from typing import List, Dict, Any, Optional, Tuple
import numpy as np

from backend.config import (
    EMBEDDING_MODEL,
    EMBEDDING_CACHE_DIR,
    MODEL_IDLE_TIMEOUT_SEC,
    MIN_VECTOR_SIMILARITY,
    RRF_K,
    VECTOR_SCORE_EXPONENT,
    EXACT_MATCH_BONUS,
    SUBSTRING_MATCH_BONUS,
    USAGE_BOOST_MULTIPLIER,
    BM25_WEIGHT_TITLE,
    BM25_WEIGHT_PAYLOAD,
    BM25_WEIGHT_TAGS,
    BM25_WEIGHT_NOTES,
    BM25_WEIGHT_RAW,
    FTS_CANDIDATE_LIMIT,
    VECTOR_CANDIDATE_LIMIT,
    FTS_SNIPPET_WORDS_TITLE,
    FTS_SNIPPET_WORDS_PAYLOAD,
    DEFAULT_SEARCH_LIMIT,
)
from backend.db import (
    get_db,
    get_all_embeddings,
    get_all_process_embeddings,
    get_all_chunk_embeddings,
    get_item,
)

logger = logging.getLogger("amber.search")

_embedding_model: Any = None
_model_lock = threading.Lock()
_last_used_timestamp: float = 0.0
_cleaner_thread_started: bool = False


def _schedule_idle_cleanup():
    global _cleaner_thread_started
    if _cleaner_thread_started or MODEL_IDLE_TIMEOUT_SEC <= 0:
        return
    _cleaner_thread_started = True

    def _idle_worker():
        global _embedding_model
        while True:
            time.sleep(15)
            with _model_lock:
                if _embedding_model is not None:
                    idle_sec = time.time() - _last_used_timestamp
                    if idle_sec >= MODEL_IDLE_TIMEOUT_SEC:
                        logger.info(f"Unloading idle embedding model from RAM (idle for {int(idle_sec)}s)")
                        _embedding_model = None
                        gc.collect()

    t = threading.Thread(target=_idle_worker, daemon=True, name="amber-model-idle-sweeper")
    t.start()


def get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from fastembed import TextEmbedding
        EMBEDDING_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        logger.info(f"Loading embedding model: {EMBEDDING_MODEL} (cache: {EMBEDDING_CACHE_DIR})")
        _embedding_model = TextEmbedding(model_name=EMBEDDING_MODEL, cache_dir=str(EMBEDDING_CACHE_DIR))
    return _embedding_model


def unload_embedding_model():
    """Explicitly releases the ONNX embedding model weights from system RAM."""
    global _embedding_model
    with _model_lock:
        if _embedding_model is not None:
            logger.info("Unloading embedding model from memory")
            _embedding_model = None
            gc.collect()


def embed_text(text: str) -> np.ndarray:
    global _last_used_timestamp, _embedding_model
    with _model_lock:
        _last_used_timestamp = time.time()
        model = get_embedding_model()
        embeddings = list(model.embed([text]))
        vec = np.array(embeddings[0], dtype=np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm

        if MODEL_IDLE_TIMEOUT_SEC == 0:
            logger.info("Immediate detach: Unloading embedding model from memory (AMBER_MODEL_IDLE_TIMEOUT_SEC=0)")
            _embedding_model = None
            gc.collect()
        elif MODEL_IDLE_TIMEOUT_SEC > 0:
            _schedule_idle_cleanup()

        return vec


def sanitize_fts_query(query: str) -> str:
    """
    Sanitizes user input for SQLite FTS5 MATCH syntax.
    Replaces special FTS operators and tokenizes words into prefix queries.
    """
    tokens = re.findall(r"[A-Za-z0-9_\-\.\:\/]+", query)
    if not tokens:
        return ""
    # Use prefix matching on each token for responsive instant search
    fts_tokens = [f'"{token}"*' for token in tokens]
    return " ".join(fts_tokens)


def search_fts(
    query: str,
    limit: int = FTS_CANDIDATE_LIMIT
) -> List[Tuple[str, float, str]]:
    """
    Executes BM25 search over SQLite FTS5 table with configurable weights.
    Returns: list of (item_id, bm25_rank, highlight_snippet)
    """
    fts_query = sanitize_fts_query(query)
    if not fts_query:
        return []

    results = []
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(f"""
            SELECT 
                id,
                bm25(items_fts, {BM25_WEIGHT_TITLE}, {BM25_WEIGHT_PAYLOAD}, {BM25_WEIGHT_TAGS}, {BM25_WEIGHT_NOTES}, {BM25_WEIGHT_RAW}) as rank,
                snippet(items_fts, 1, '<mark>', '</mark>', '...', {FTS_SNIPPET_WORDS_TITLE}) as title_snippet,
                snippet(items_fts, 2, '<mark>', '</mark>', '...', {FTS_SNIPPET_WORDS_PAYLOAD}) as payload_snippet
            FROM items_fts
            WHERE items_fts MATCH ?
            ORDER BY rank
            LIMIT ?;
            """, (fts_query, limit))
            
            for row in cursor.fetchall():
                snippet = row["payload_snippet"] or row["title_snippet"] or ""
                results.append((row["id"], float(row["rank"]), snippet))
        except Exception as e:
            logger.warning(f"FTS5 query failed for '{fts_query}': {e}")
            
    return results


def search_vectors(
    query_vec: np.ndarray,
    min_similarity: float = MIN_VECTOR_SIMILARITY,
    limit: int = VECTOR_CANDIDATE_LIMIT
) -> List[Tuple[str, float]]:
    """
    Computes cosine similarity between query vector and all stored embeddings in SQLite.
    Filters out results below the confidence threshold.
    Returns: list of (item_id, cosine_similarity_score)
    """
    stored_embeddings = get_all_embeddings(EMBEDDING_MODEL)
    if not stored_embeddings:
        return []

    item_ids = []
    matrix_rows = []

    for item_id, blob in stored_embeddings:
        vec = np.frombuffer(blob, dtype=np.float32)
        item_ids.append(item_id)
        matrix_rows.append(vec)

    if not matrix_rows:
        return []

    matrix = np.vstack(matrix_rows)
    # Cosine similarity is dot product when vectors are normalized
    scores = np.dot(matrix, query_vec)

    # Sort descending
    top_indices = np.argsort(scores)[::-1][:limit]
    # Filter out weak cosine scores
    results = [(item_ids[idx], float(scores[idx])) for idx in top_indices if scores[idx] >= min_similarity]
    return results


def search_chunks_fts(
    query: str,
    limit: int = FTS_CANDIDATE_LIMIT,
) -> List[Tuple[str, float, str, Optional[str], Optional[int]]]:
    """
    Executes BM25 search over knowledge_chunks_fts.
    Returns: list of (item_id, bm25_rank, highlight_snippet, heading, page_number)
    deduplicated to the best matching chunk per parent item_id.
    """
    fts_query = sanitize_fts_query(query)
    if not fts_query:
        return []

    best_by_item: Dict[str, Tuple[str, float, str, Optional[str], Optional[int]]] = {}
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                f"""
                SELECT
                    kc.item_id,
                    kc.heading,
                    kc.page_number,
                    bm25(knowledge_chunks_fts, 4.0, 2.0) as rank,
                    snippet(knowledge_chunks_fts, 3, '<mark>', '</mark>', '...', {FTS_SNIPPET_WORDS_PAYLOAD}) as content_snippet
                FROM knowledge_chunks_fts
                JOIN knowledge_chunks kc ON kc.id = knowledge_chunks_fts.id
                WHERE knowledge_chunks_fts MATCH ?
                ORDER BY rank
                LIMIT ?;
                """,
                (fts_query, limit),
            )
            for row in cursor.fetchall():
                iid = row["item_id"]
                if iid not in best_by_item:
                    best_by_item[iid] = (
                        iid,
                        float(row["rank"]),
                        row["content_snippet"] or "",
                        row["heading"],
                        row["page_number"],
                    )
        except Exception as e:
            logger.warning(f"Chunk FTS5 query failed for '{fts_query}': {e}")

    return list(best_by_item.values())


def search_chunk_vectors(
    query_vec: np.ndarray,
    min_similarity: float = MIN_VECTOR_SIMILARITY,
    limit: int = VECTOR_CANDIDATE_LIMIT,
) -> List[Tuple[str, float, Optional[str], Optional[int]]]:
    """
    Computes cosine similarity against document chunk embeddings, keeping the
    highest-scoring chunk per parent document item_id.
    """
    stored = get_all_chunk_embeddings(EMBEDDING_MODEL)
    if not stored:
        return []

    meta: List[Tuple[str, Optional[str], Optional[int]]] = []
    matrix_rows: List[np.ndarray] = []
    for _chunk_id, item_id, heading, page_number, blob in stored:
        meta.append((item_id, heading, page_number))
        matrix_rows.append(np.frombuffer(blob, dtype=np.float32))

    if not matrix_rows:
        return []

    matrix = np.vstack(matrix_rows)
    scores = np.dot(matrix, query_vec)
    top_indices = np.argsort(scores)[::-1]

    best_by_item: Dict[str, Tuple[str, float, Optional[str], Optional[int]]] = {}
    for idx in top_indices:
        sim = float(scores[idx])
        if sim < min_similarity:
            break
        iid, heading, page_num = meta[idx]
        if iid not in best_by_item:
            best_by_item[iid] = (iid, sim, heading, page_num)
            if len(best_by_item) >= limit:
                break

    return list(best_by_item.values())


def hybrid_search(
    query: str,
    item_type: Optional[str] = None,
    limit: int = DEFAULT_SEARCH_LIMIT,
    k: int = RRF_K,
    mode: str = "hybrid",
) -> List[Dict[str, Any]]:
    """
    Performs hybrid search combining BM25 keyword matching and vector semantic similarity
    using Reciprocal Rank Fusion (RRF), including chunk-level matches for long documents.
    Set mode="lexical" for zero-overhead FTS5-only search.
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    # 1. BM25 Search (items + document chunks)
    fts_results = search_fts(cleaned_query, limit=FTS_CANDIDATE_LIMIT)
    chunk_fts_results = search_chunks_fts(cleaned_query, limit=FTS_CANDIDATE_LIMIT)

    # 2. Vector Search (items + document chunks)
    vector_results: List[Tuple[str, float]] = []
    chunk_vector_results: List[Tuple[str, float, Optional[str], Optional[int]]] = []
    if mode != "lexical":
        try:
            query_vec = embed_text(cleaned_query)
            vector_results = search_vectors(query_vec, min_similarity=MIN_VECTOR_SIMILARITY, limit=VECTOR_CANDIDATE_LIMIT)
            chunk_vector_results = search_chunk_vectors(query_vec, min_similarity=MIN_VECTOR_SIMILARITY, limit=VECTOR_CANDIDATE_LIMIT)
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            vector_results = []
            chunk_vector_results = []

    # 3. Reciprocal Rank Fusion
    rrf_scores: Dict[str, float] = {}
    snippets: Dict[str, str] = {}
    chunk_meta: Dict[str, Tuple[Optional[str], Optional[int]]] = {}

    # BM25 RRF component (items)
    for rank, (item_id, _, snippet) in enumerate(fts_results, start=1):
        rrf_scores[item_id] = rrf_scores.get(item_id, 0.0) + (1.0 / (k + rank))
        if snippet:
            snippets[item_id] = snippet

    # BM25 RRF component (document chunks)
    for rank, (item_id, _, snippet, heading, page_num) in enumerate(chunk_fts_results, start=1):
        rrf_scores[item_id] = rrf_scores.get(item_id, 0.0) + (1.0 / (k + rank))
        if snippet:
            snippets[item_id] = snippet
        chunk_meta[item_id] = (heading, page_num)

    # Vector RRF component (items)
    for rank, (item_id, cos_score) in enumerate(vector_results, start=1):
        weight = float(cos_score) ** VECTOR_SCORE_EXPONENT
        rrf_scores[item_id] = rrf_scores.get(item_id, 0.0) + (weight / (k + rank))

    # Vector RRF component (document chunks)
    for rank, (item_id, cos_score, heading, page_num) in enumerate(chunk_vector_results, start=1):
        weight = float(cos_score) ** VECTOR_SCORE_EXPONENT
        rrf_scores[item_id] = rrf_scores.get(item_id, 0.0) + (weight / (k + rank))
        if item_id not in chunk_meta:
            chunk_meta[item_id] = (heading, page_num)

    if not rrf_scores:
        return []

    # 4. Fetch item details and apply domain boosts
    final_items = []
    q_lower = cleaned_query.lower()

    for item_id, base_score in rrf_scores.items():
        item = get_item(item_id)
        if not item:
            continue

        if item_type and item["type"] != item_type:
            continue

        score = base_score

        # Exact and substring match bonuses
        title_lower = (item["title"] or "").lower()
        payload_lower = (item["payload"] or "").lower()
        if q_lower in title_lower or q_lower in payload_lower:
            score += SUBSTRING_MATCH_BONUS
        if title_lower == q_lower or payload_lower == q_lower:
            score += EXACT_MATCH_BONUS

        # Usage frequency bonus: score += USAGE_BOOST * ln(1 + use_count)
        use_count = item.get("use_count", 0) or 0
        if use_count > 0:
            score += USAGE_BOOST_MULTIPLIER * math.log(1 + use_count)

        item_dict = dict(item)
        item_dict["score"] = round(score, 5)
        item_dict["highlight"] = snippets.get(item_id, "")
        if item_id in chunk_meta:
            item_dict["matched_heading"] = chunk_meta[item_id][0]
            item_dict["matched_page"] = chunk_meta[item_id][1]
        final_items.append(item_dict)

    # Sort descending by final score
    final_items.sort(key=lambda x: x["score"], reverse=True)
    return final_items[:limit]


# -----------------------------------------------------------------------------
# V2 Process Search (FTS5 + Vector RRF)
# -----------------------------------------------------------------------------

def search_processes_fts(
    query: str,
    limit: int = FTS_CANDIDATE_LIMIT,
) -> List[Tuple[str, float, str]]:
    """Executes BM25 search over processes_fts."""
    fts_query = sanitize_fts_query(query)
    if not fts_query:
        return []

    results: List[Tuple[str, float, str]] = []
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                f"""
                SELECT
                    id,
                    bm25(processes_fts, 6.0, 5.0, 2.0, 4.0, 2.0, 3.0) as rank,
                    snippet(processes_fts, 1, '<mark>', '</mark>', '...', {FTS_SNIPPET_WORDS_TITLE}) as title_snippet,
                    snippet(processes_fts, 4, '<mark>', '</mark>', '...', {FTS_SNIPPET_WORDS_PAYLOAD}) as steps_snippet
                FROM processes_fts
                WHERE processes_fts MATCH ?
                ORDER BY rank
                LIMIT ?;
                """,
                (fts_query, limit),
            )
            for row in cursor.fetchall():
                snippet = row["steps_snippet"] or row["title_snippet"] or ""
                results.append((row["id"], float(row["rank"]), snippet))
        except Exception as e:
            logger.warning(f"Process FTS5 query failed for '{fts_query}': {e}")

    return results


def search_process_vectors(
    query_vec: np.ndarray,
    min_similarity: float = MIN_VECTOR_SIMILARITY,
    limit: int = VECTOR_CANDIDATE_LIMIT,
) -> List[Tuple[str, float]]:
    stored = get_all_process_embeddings(EMBEDDING_MODEL)
    if not stored:
        return []

    proc_ids: List[str] = []
    matrix_rows: List[np.ndarray] = []
    for pid, blob in stored:
        proc_ids.append(pid)
        matrix_rows.append(np.frombuffer(blob, dtype=np.float32))

    if not matrix_rows:
        return []

    matrix = np.vstack(matrix_rows)
    scores = np.dot(matrix, query_vec)
    top_indices = np.argsort(scores)[::-1][:limit]
    return [(proc_ids[idx], float(scores[idx])) for idx in top_indices if scores[idx] >= min_similarity]


def hybrid_search_processes(
    query: str,
    category: Optional[str] = None,
    limit: int = DEFAULT_SEARCH_LIMIT,
    k: int = RRF_K,
    mode: str = "hybrid",
) -> List[Dict[str, Any]]:
    """Performs BM25 + dense vector RRF search across V2 processes."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    fts_results = search_processes_fts(cleaned_query, limit=FTS_CANDIDATE_LIMIT)

    vector_results: List[Tuple[str, float]] = []
    if mode != "lexical":
        try:
            query_vec = embed_text(cleaned_query)
            vector_results = search_process_vectors(
                query_vec,
                min_similarity=MIN_VECTOR_SIMILARITY,
                limit=VECTOR_CANDIDATE_LIMIT,
            )
        except Exception as e:
            logger.error(f"Process vector search failed: {e}")
            vector_results = []

    rrf_scores: Dict[str, float] = {}
    snippets: Dict[str, str] = {}

    for rank, (pid, _, snippet) in enumerate(fts_results, start=1):
        rrf_scores[pid] = rrf_scores.get(pid, 0.0) + (1.0 / (k + rank))
        if snippet:
            snippets[pid] = snippet

    for rank, (pid, cos_score) in enumerate(vector_results, start=1):
        weight = float(cos_score) ** VECTOR_SCORE_EXPONENT
        rrf_scores[pid] = rrf_scores.get(pid, 0.0) + (weight / (k + rank))

    if not rrf_scores:
        return []

    # Lazy import avoids circular dependency with backend.core.processes
    from backend.core.processes import get_process

    final_procs: List[Dict[str, Any]] = []
    q_lower = cleaned_query.lower()

    for pid, base_score in rrf_scores.items():
        proc = get_process(pid, include_sources=False)
        if not proc:
            continue
        if category and proc.get("category") != category:
            continue

        score = base_score
        title_lower = (proc.get("title") or "").lower()
        obj_lower = (proc.get("objective") or "").lower()
        if q_lower in title_lower or q_lower in obj_lower:
            score += SUBSTRING_MATCH_BONUS
        if title_lower == q_lower or obj_lower == q_lower:
            score += EXACT_MATCH_BONUS

        use_count = proc.get("use_count", 0) or 0
        if use_count > 0:
            score += USAGE_BOOST_MULTIPLIER * math.log(1 + use_count)

        proc["record_kind"] = "process"
        proc["type"] = "process"
        proc["score"] = round(score, 5)
        proc["highlight"] = snippets.get(pid, "")
        final_procs.append(proc)

    final_procs.sort(key=lambda x: x["score"], reverse=True)
    return final_procs[:limit]
