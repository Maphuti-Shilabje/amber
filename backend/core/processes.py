import json
import logging
import time
import uuid
from typing import Optional, List, Dict, Any

from backend.config import EMBEDDING_MODEL, EMBED_TEXT_TRUNCATE_CHARS
from backend.db import (
    get_db,
    refresh_process_fts,
    delete_process as db_delete_process,
    touch_process as db_touch_process,
    save_process_embedding,
)
from backend.core.models import ProcessStepInput, ProcessSourceInput
from backend.search import embed_text

logger = logging.getLogger("amber.core.processes")


def _encode_json_list(values: Optional[List[str]]) -> Optional[str]:
    if values is None:
        return None
    cleaned = [v.strip() for v in values if isinstance(v, str) and v.strip()]
    return json.dumps(cleaned)


def _decode_json_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except Exception:
        pass
    return [raw]


def _normalize_sources(
    source_item_ids: Optional[List[str]] = None,
    sources: Optional[List[ProcessSourceInput]] = None,
) -> List[ProcessSourceInput]:
    merged: Dict[str, ProcessSourceInput] = {}
    if source_item_ids:
        for item_id in source_item_ids:
            if item_id and item_id.strip():
                merged[item_id.strip()] = ProcessSourceInput(item_id=item_id.strip())
    if sources:
        for src in sources:
            if isinstance(src, dict):
                src = ProcessSourceInput(**src)
            merged[src.item_id.strip()] = src
    return list(merged.values())


def _validate_source_ids(cursor, sources: List[ProcessSourceInput]) -> None:
    if not sources:
        return
    ids = [s.item_id for s in sources]
    placeholders = ",".join("?" for _ in ids)
    cursor.execute(f"SELECT id FROM items WHERE id IN ({placeholders});", ids)
    found = {row["id"] for row in cursor.fetchall()}
    missing = [i for i in ids if i not in found]
    if missing:
        raise ValueError(f"Unknown source knowledge item_id(s): {', '.join(missing)}")


def _serialize_process_row(row: Any) -> Dict[str, Any]:
    data = dict(row)
    data["prerequisites"] = _decode_json_list(data.get("prerequisites"))
    data["warnings"] = _decode_json_list(data.get("warnings"))
    return data


def create_process(
    title: str,
    objective: str,
    steps: List[ProcessStepInput],
    description: Optional[str] = None,
    prerequisites: Optional[List[str]] = None,
    environment: Optional[str] = None,
    warnings: Optional[List[str]] = None,
    tags: Optional[str] = None,
    category: Optional[str] = None,
    source_item_ids: Optional[List[str]] = None,
    sources: Optional[List[ProcessSourceInput]] = None,
    process_id: Optional[str] = None,
    version: Optional[int] = None,
    use_count: Optional[int] = None,
    created_at: Optional[int] = None,
    updated_at: Optional[int] = None,
    last_used_at: Optional[int] = None,
) -> Dict[str, Any]:
    """Creates a new structured Process with ordered steps and optional source links."""
    if not title or not title.strip():
        raise ValueError("title must not be empty")
    if not objective or not objective.strip():
        raise ValueError("objective must not be empty")
    if not steps:
        raise ValueError("process must contain at least one step")

    normalized_steps = [
        s if isinstance(s, ProcessStepInput) else ProcessStepInput(**s) for s in steps
    ]
    normalized_sources = _normalize_sources(source_item_ids=source_item_ids, sources=sources)

    now = int(time.time() * 1000)
    pid = process_id or str(uuid.uuid4())
    c_at = created_at if created_at is not None else now
    u_at = updated_at if updated_at is not None else now
    l_used = last_used_at if last_used_at is not None else c_at
    ver = version if version is not None else 1
    u_count = use_count if use_count is not None else 0

    with get_db() as conn:
        cursor = conn.cursor()
        _validate_source_ids(cursor, normalized_sources)

        cursor.execute(
            """
            INSERT INTO processes (
                id, title, objective, description, prerequisites, environment,
                warnings, tags, category, version, use_count, created_at, updated_at, last_used_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                objective = excluded.objective,
                description = excluded.description,
                prerequisites = excluded.prerequisites,
                environment = excluded.environment,
                warnings = excluded.warnings,
                tags = excluded.tags,
                category = excluded.category,
                version = MAX(processes.version, excluded.version),
                use_count = MAX(processes.use_count, excluded.use_count),
                updated_at = excluded.updated_at,
                last_used_at = MAX(COALESCE(processes.last_used_at, 0), excluded.last_used_at);
            """,
            (
                pid,
                title.strip(),
                objective.strip(),
                description,
                _encode_json_list(prerequisites),
                environment,
                _encode_json_list(warnings),
                tags,
                category,
                ver,
                u_count,
                c_at,
                u_at,
                l_used,
            ),
        )

        # Replace steps cleanly on upsert
        cursor.execute("DELETE FROM process_steps WHERE process_id = ?;", (pid,))
        for order_idx, step in enumerate(normalized_steps, start=1):
            step_id = step.id or str(uuid.uuid4())
            cursor.execute(
                """
                INSERT INTO process_steps (
                    id, process_id, step_order, title, instruction, command,
                    expected_result, warning, validation, recovery
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    step_id,
                    pid,
                    order_idx,
                    step.title,
                    step.instruction,
                    step.command,
                    step.expected_result,
                    step.warning,
                    step.validation,
                    step.recovery,
                ),
            )

        for src in normalized_sources:
            cursor.execute(
                """
                INSERT INTO process_sources (process_id, item_id, relationship, excerpt, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(process_id, item_id) DO UPDATE SET
                    relationship = excluded.relationship,
                    excerpt = COALESCE(excluded.excerpt, process_sources.excerpt);
                """,
                (pid, src.item_id, src.relationship, src.excerpt, now),
            )

        refresh_process_fts(conn, pid)

    return get_process(pid, include_sources=True)


def append_to_process(
    process_id: str,
    steps: Optional[List[ProcessStepInput]] = None,
    warnings: Optional[List[str]] = None,
    source_item_ids: Optional[List[str]] = None,
    sources: Optional[List[ProcessSourceInput]] = None,
) -> Optional[Dict[str, Any]]:
    """Appends steps, warnings, and/or source links to an existing process and increments version."""
    return update_process(
        process_id=process_id,
        steps=steps,
        replace_steps=False,
        warnings=warnings,
        append_warnings=True,
        source_item_ids=source_item_ids,
        sources=sources,
    )


def update_process(
    process_id: str,
    title: Optional[str] = None,
    objective: Optional[str] = None,
    description: Optional[str] = None,
    prerequisites: Optional[List[str]] = None,
    environment: Optional[str] = None,
    warnings: Optional[List[str]] = None,
    append_warnings: bool = False,
    tags: Optional[str] = None,
    category: Optional[str] = None,
    steps: Optional[List[ProcessStepInput]] = None,
    replace_steps: bool = False,
    source_item_ids: Optional[List[str]] = None,
    sources: Optional[List[ProcessSourceInput]] = None,
) -> Optional[Dict[str, Any]]:
    """Updates process metadata, replaces or appends steps, and links additional sources."""
    now = int(time.time() * 1000)
    normalized_sources = _normalize_sources(source_item_ids=source_item_ids, sources=sources)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM processes WHERE id = ?;", (process_id,))
        existing = cursor.fetchone()
        if not existing:
            return None

        _validate_source_ids(cursor, normalized_sources)

        new_title = title.strip() if title and title.strip() else existing["title"]
        new_objective = objective.strip() if objective and objective.strip() else existing["objective"]
        new_description = description if description is not None else existing["description"]
        new_prereqs = (
            _encode_json_list(prerequisites) if prerequisites is not None else existing["prerequisites"]
        )
        new_env = environment if environment is not None else existing["environment"]

        if warnings is not None:
            if append_warnings:
                combined = _decode_json_list(existing["warnings"])
                for w in warnings:
                    if w and w.strip() and w.strip() not in combined:
                        combined.append(w.strip())
                new_warnings = json.dumps(combined)
            else:
                new_warnings = _encode_json_list(warnings)
        else:
            new_warnings = existing["warnings"]

        new_tags = tags if tags is not None else existing["tags"]
        new_category = category if category is not None else existing["category"]
        new_version = (existing["version"] or 1) + 1

        cursor.execute(
            """
            UPDATE processes
            SET title = ?, objective = ?, description = ?, prerequisites = ?,
                environment = ?, warnings = ?, tags = ?, category = ?,
                version = ?, updated_at = ?
            WHERE id = ?;
            """,
            (
                new_title,
                new_objective,
                new_description,
                new_prereqs,
                new_env,
                new_warnings,
                new_tags,
                new_category,
                new_version,
                now,
                process_id,
            ),
        )

        if steps:
            normalized_steps = [
                s if isinstance(s, ProcessStepInput) else ProcessStepInput(**s) for s in steps
            ]
            if replace_steps:
                cursor.execute("DELETE FROM process_steps WHERE process_id = ?;", (process_id,))
                start_order = 1
            else:
                cursor.execute(
                    "SELECT COALESCE(MAX(step_order), 0) AS max_order FROM process_steps WHERE process_id = ?;",
                    (process_id,),
                )
                start_order = (cursor.fetchone()["max_order"] or 0) + 1

            for idx, step in enumerate(normalized_steps):
                step_id = step.id or str(uuid.uuid4())
                cursor.execute(
                    """
                    INSERT INTO process_steps (
                        id, process_id, step_order, title, instruction, command,
                        expected_result, warning, validation, recovery
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        step_id,
                        process_id,
                        start_order + idx,
                        step.title,
                        step.instruction,
                        step.command,
                        step.expected_result,
                        step.warning,
                        step.validation,
                        step.recovery,
                    ),
                )

        for src in normalized_sources:
            cursor.execute(
                """
                INSERT INTO process_sources (process_id, item_id, relationship, excerpt, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(process_id, item_id) DO UPDATE SET
                    relationship = excluded.relationship,
                    excerpt = COALESCE(excluded.excerpt, process_sources.excerpt);
                """,
                (process_id, src.item_id, src.relationship, src.excerpt, now),
            )

        refresh_process_fts(conn, process_id)

    return get_process(process_id, include_sources=True)


def link_process_source(
    process_id: str,
    item_id: str,
    relationship: str = "derived_from",
    excerpt: Optional[str] = None,
) -> bool:
    now = int(time.time() * 1000)
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM processes WHERE id = ?;", (process_id,))
        if not cursor.fetchone():
            return False
        _validate_source_ids(cursor, [ProcessSourceInput(item_id=item_id, relationship=relationship, excerpt=excerpt)])
        cursor.execute(
            """
            INSERT INTO process_sources (process_id, item_id, relationship, excerpt, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(process_id, item_id) DO UPDATE SET
                relationship = excluded.relationship,
                excerpt = COALESCE(excluded.excerpt, process_sources.excerpt);
            """,
            (process_id, item_id, relationship, excerpt, now),
        )
        return True


def get_process(process_id: str, include_sources: bool = True) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM processes WHERE id = ?;", (process_id,))
        row = cursor.fetchone()
        if not row:
            return None

        proc = _serialize_process_row(row)

        cursor.execute(
            "SELECT * FROM process_steps WHERE process_id = ? ORDER BY step_order ASC;",
            (process_id,),
        )
        proc["steps"] = [dict(s) for s in cursor.fetchall()]

        if include_sources:
            cursor.execute(
                """
                SELECT ps.item_id, ps.relationship, ps.excerpt, ps.created_at AS linked_at,
                       i.type, i.title, i.source_url
                FROM process_sources ps
                JOIN items i ON i.id = ps.item_id
                WHERE ps.process_id = ?
                ORDER BY ps.created_at ASC;
                """,
                (process_id,),
            )
            proc["sources"] = [dict(s) for s in cursor.fetchall()]

        return proc


def list_processes(
    limit: int = 50,
    offset: int = 0,
    category: Optional[str] = None,
) -> List[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        if category:
            cursor.execute(
                """
                SELECT p.*,
                       (SELECT COUNT(*) FROM process_steps ps WHERE ps.process_id = p.id) AS step_count,
                       (SELECT COUNT(*) FROM process_sources src WHERE src.process_id = p.id) AS source_count
                FROM processes p
                WHERE p.category = ?
                ORDER BY p.updated_at DESC
                LIMIT ? OFFSET ?;
                """,
                (category, limit, offset),
            )
        else:
            cursor.execute(
                """
                SELECT p.*,
                       (SELECT COUNT(*) FROM process_steps ps WHERE ps.process_id = p.id) AS step_count,
                       (SELECT COUNT(*) FROM process_sources src WHERE src.process_id = p.id) AS source_count
                FROM processes p
                ORDER BY p.updated_at DESC
                LIMIT ? OFFSET ?;
                """,
                (limit, offset),
            )
        return [_serialize_process_row(r) for r in cursor.fetchall()]


def get_all_processes_for_export() -> List[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM processes ORDER BY created_at ASC;")
        ids = [r["id"] for r in cursor.fetchall()]
    exported: List[Dict[str, Any]] = []
    for pid in ids:
        proc = get_process(pid, include_sources=True)
        if proc:
            exported.append(proc)
    return exported


def remove_process(process_id: str) -> bool:
    return db_delete_process(process_id)


def record_process_use(process_id: str) -> bool:
    return db_touch_process(process_id)


def index_process_embedding(process_id: str) -> None:
    """Computes and stores the dense vector embedding for a process."""
    try:
        proc = get_process(process_id, include_sources=False)
        if not proc:
            return
        parts = [
            proc.get("title") or "",
            proc.get("objective") or "",
            proc.get("description") or "",
            proc.get("environment") or "",
            proc.get("tags") or "",
        ]
        for step in proc.get("steps", []):
            if step.get("title"):
                parts.append(step["title"])
            if step.get("instruction"):
                parts.append(step["instruction"])
            if step.get("command"):
                parts.append(step["command"])
        embed_source = "\n".join(p for p in parts if p)[:EMBED_TEXT_TRUNCATE_CHARS]
        if not embed_source.strip():
            return
        vec = embed_text(embed_source)
        save_process_embedding(process_id, EMBEDDING_MODEL, vec.tobytes())
        logger.info(f"Vector embedding saved for process {process_id}")
    except Exception as e:
        logger.error(f"Error computing embedding for process {process_id}: {e}")
