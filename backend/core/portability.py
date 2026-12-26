import time
from typing import Dict, Any, List, Tuple

from backend.db import get_all_items
from backend.core.models import ImportRequest
from backend.core.knowledge import save_knowledge
from backend.core.documents import rebuild_document_chunks
from backend.core.processes import (
    create_process,
    get_all_processes_for_export,
    restore_imported_revisions,
)


def export_vault_data(version: int = 2) -> Dict[str, Any]:
    """Exports all knowledge items (and processes in v2) into a portable JSON structure."""
    items = get_all_items()
    payload: Dict[str, Any] = {
        "version": version,
        "exported_at": int(time.time() * 1000),
        "total_items": len(items),
        "items": items,
    }
    if version >= 2:
        processes = get_all_processes_for_export()
        payload["total_processes"] = len(processes)
        payload["processes"] = processes
    return payload


def import_vault_data(req: ImportRequest) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Imports knowledge items and processes (accepting both v1 and v2 backup payloads).
    Returns (imported_items_meta, imported_process_ids) so callers can optionally schedule
    background re-indexing.
    """
    imported_items: List[Dict[str, Any]] = []
    for it in req.items:
        saved = save_knowledge(
            item_id=it.id,
            item_type=it.type,
            title=it.title,
            payload=it.payload,
            context=it.context,
            source_url=it.source_url,
            notes=it.notes,
            tags=it.tags,
            raw_content=it.raw_content,
            created_at=it.created_at,
            use_count=it.use_count,
            last_used_at=it.last_used_at,
        )
        saved["payload"] = it.payload
        if saved["type"] == "document" and it.raw_content:
            rebuild_document_chunks(saved["id"], it.raw_content, fmt_hint=it.context)
        imported_items.append(saved)

    imported_process_ids: List[str] = []
    for proc in req.processes:
        if not proc.steps:
            continue
        created = create_process(
            process_id=proc.id,
            title=proc.title,
            objective=proc.objective,
            description=proc.description,
            prerequisites=proc.prerequisites,
            environment=proc.environment,
            warnings=proc.warnings,
            tags=proc.tags,
            category=proc.category,
            version=proc.version,
            use_count=proc.use_count,
            created_at=proc.created_at,
            updated_at=proc.updated_at,
            last_used_at=proc.last_used_at,
            steps=proc.steps,
            sources=proc.sources,
        )
        if created:
            if proc.revisions:
                restore_imported_revisions(created["id"], proc.revisions)
            imported_process_ids.append(created["id"])

    return imported_items, imported_process_ids
