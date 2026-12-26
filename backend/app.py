import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import (
    STATIC_DIR,
    EMBEDDING_MODEL,
    DEFAULT_SEARCH_LIMIT,
    MAX_SEARCH_LIMIT,
    DEFAULT_ITEMS_LIMIT,
    MAX_ITEMS_LIMIT,
)
from backend.db import init_db, get_db, get_schema_version, get_item_chunks
from backend.core.models import (
    KnowledgeInput as IngestRequest,
    ProcessCreateInput,
    ProcessUpdateInput,
    ImportRequest,
    DocumentImportInput,
)
from backend.core.documents import ingest_document, index_document_chunks
from backend.core.knowledge import (
    infer_item_type,
    auto_derive_title,
    save_knowledge,
    process_and_index_item,
    get_knowledge,
    list_knowledge,
    delete_knowledge,
    touch_knowledge,
)
from backend.core.processes import (
    create_process,
    update_process,
    get_process,
    list_processes,
    remove_process,
    record_process_use,
    index_process_embedding,
    list_process_revisions,
    restore_process_revision,
)
from backend.core.retrieval import search_vault
from backend.core.portability import export_vault_data, import_vault_data

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("amber.app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing database schema...")
    init_db()
    logger.info("Database initialized successfully.")
    yield


app = FastAPI(
    title="Amber",
    description="Personal local-first knowledge vault and process memory system",
    version="0.2.0",
    lifespan=lifespan,
)

# Enable CORS for browser extensions and local tools
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TouchResponse(BaseModel):
    success: bool
    id: str


# -----------------------------------------------------------------------------
# Knowledge (Items) Endpoints
# -----------------------------------------------------------------------------

@app.post("/api/ingest")
async def ingest_item(req: IngestRequest, background_tasks: BackgroundTasks):
    try:
        saved = save_knowledge(
            item_id=req.id,
            item_type=req.type,
            title=req.title,
            payload=req.payload,
            context=req.context,
            source_url=req.source_url,
            notes=req.notes,
            tags=req.tags,
            raw_content=req.raw_content,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    background_tasks.add_task(
        process_and_index_item,
        item_id=saved["id"],
        payload_text=req.payload,
        auto_scrape=req.auto_scrape if req.auto_scrape is not None else True,
        source_url=saved["source_url"],
    )

    return {
        "status": "ok",
        "id": saved["id"],
        "type": saved["type"],
        "title": saved["title"],
        "message": "Item ingested and queued for indexing",
    }


@app.get("/api/search")
async def search_items(
    q: str = Query(..., min_length=1, description="Search query string"),
    type: Optional[str] = Query(None, description="Filter knowledge by item type"),
    scope: str = Query("knowledge", description="Search scope: knowledge | processes | all"),
    category: Optional[str] = Query(None, description="Filter processes by category"),
    mode: str = Query("hybrid", description="Search mode: hybrid | lexical"),
    limit: int = Query(DEFAULT_SEARCH_LIMIT, ge=1, le=MAX_SEARCH_LIMIT),
):
    if scope not in ("knowledge", "processes", "all"):
        raise HTTPException(status_code=400, detail="scope must be one of: knowledge, processes, all")
    if mode not in ("hybrid", "lexical"):
        raise HTTPException(status_code=400, detail="mode must be one of: hybrid, lexical")

    return search_vault(
        query=q,
        scope=scope,
        item_type=type,
        category=category,
        limit=limit,
        mode=mode,
    )


@app.get("/api/items")
async def get_items(
    limit: int = Query(DEFAULT_ITEMS_LIMIT, ge=1, le=MAX_ITEMS_LIMIT),
    offset: int = Query(0, ge=0),
    type: Optional[str] = Query(None),
):
    items = list_knowledge(limit=limit, offset=offset, item_type=type)
    return {"items": items, "count": len(items)}


@app.get("/api/items/{item_id}")
async def get_item_by_id(item_id: str):
    item = get_knowledge(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


@app.delete("/api/items/{item_id}")
async def delete_item_by_id(item_id: str):
    success = delete_knowledge(item_id)
    if not success:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"status": "ok", "id": item_id}


@app.post("/api/items/{item_id}/touch")
async def touch_item_by_id(item_id: str):
    success = touch_knowledge(item_id)
    if not success:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"success": True, "id": item_id}


@app.post("/api/items/{item_id}/scrape")
async def trigger_scrape_item(item_id: str, background_tasks: BackgroundTasks):
    item = get_knowledge(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    source_url = item.get("source_url")
    if not source_url and item.get("payload", "").startswith(("http://", "https://")):
        source_url = item["payload"].strip()

    if not source_url:
        raise HTTPException(status_code=400, detail="Item has no valid source URL to scrape")

    background_tasks.add_task(
        process_and_index_item,
        item_id=item_id,
        payload_text=item["payload"],
        auto_scrape=True,
        source_url=source_url,
    )
    return {"status": "ok", "id": item_id, "message": "Scrape task enqueued"}


# -----------------------------------------------------------------------------
# V2 Phase 4: Document Ingestion & Chunks Endpoints
# -----------------------------------------------------------------------------

@app.post("/api/documents/import")
async def import_document_endpoint(req: DocumentImportInput, background_tasks: BackgroundTasks):
    try:
        doc = ingest_document(
            file_path=req.file_path,
            filename=req.filename,
            content_text=req.content_text,
            content_base64=req.content_base64,
            title=req.title,
            tags=req.tags,
            notes=req.notes,
            max_chunk_chars=req.max_chunk_chars,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    background_tasks.add_task(index_document_chunks, doc["id"])
    return {"status": "ok", **doc}


@app.get("/api/items/{item_id}/chunks")
async def get_item_chunks_endpoint(item_id: str):
    item = get_knowledge(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    chunks = get_item_chunks(item_id)
    return {"item_id": item_id, "count": len(chunks), "chunks": chunks}


# -----------------------------------------------------------------------------
# V2 Process Endpoints
# -----------------------------------------------------------------------------

@app.post("/api/processes")
async def create_process_endpoint(req: ProcessCreateInput, background_tasks: BackgroundTasks):
    try:
        proc = create_process(
            process_id=req.id,
            title=req.title,
            objective=req.objective,
            steps=req.steps,
            description=req.description,
            prerequisites=req.prerequisites,
            environment=req.environment,
            warnings=req.warnings,
            tags=req.tags,
            category=req.category,
            source_item_ids=req.source_item_ids,
            sources=req.sources,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    background_tasks.add_task(index_process_embedding, proc["id"])
    return proc


@app.get("/api/processes")
async def list_processes_endpoint(
    limit: int = Query(DEFAULT_ITEMS_LIMIT, ge=1, le=MAX_ITEMS_LIMIT),
    offset: int = Query(0, ge=0),
    category: Optional[str] = Query(None),
):
    procs = list_processes(limit=limit, offset=offset, category=category)
    return {"processes": procs, "count": len(procs)}


@app.get("/api/processes/{process_id}")
async def get_process_endpoint(process_id: str, include_sources: bool = Query(True)):
    proc = get_process(process_id, include_sources=include_sources)
    if not proc:
        raise HTTPException(status_code=404, detail="Process not found")
    return proc


@app.patch("/api/processes/{process_id}")
async def update_process_endpoint(
    process_id: str,
    req: ProcessUpdateInput,
    background_tasks: BackgroundTasks,
):
    try:
        proc = update_process(
            process_id=process_id,
            title=req.title,
            objective=req.objective,
            description=req.description,
            prerequisites=req.prerequisites,
            environment=req.environment,
            warnings=req.warnings,
            tags=req.tags,
            category=req.category,
            steps=req.steps,
            replace_steps=req.replace_steps,
            source_item_ids=req.source_item_ids,
            sources=req.sources,
            change_note=req.change_note,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not proc:
        raise HTTPException(status_code=404, detail="Process not found")

    background_tasks.add_task(index_process_embedding, proc["id"])
    return proc


@app.delete("/api/processes/{process_id}")
async def delete_process_endpoint(process_id: str):
    success = remove_process(process_id)
    if not success:
        raise HTTPException(status_code=404, detail="Process not found")
    return {"status": "ok", "id": process_id}


@app.post("/api/processes/{process_id}/touch")
async def touch_process_endpoint(process_id: str):
    success = record_process_use(process_id)
    if not success:
        raise HTTPException(status_code=404, detail="Process not found")
    return {"success": True, "id": process_id}


@app.get("/api/processes/{process_id}/revisions")
async def list_process_revisions_endpoint(process_id: str):
    proc = get_process(process_id, include_sources=False)
    if not proc:
        raise HTTPException(status_code=404, detail="Process not found")
    revs = list_process_revisions(process_id)
    return {"process_id": process_id, "count": len(revs), "revisions": revs}


@app.post("/api/processes/{process_id}/revisions/{version}/restore")
async def restore_process_revision_endpoint(
    process_id: str,
    version: int,
    background_tasks: BackgroundTasks,
):
    proc = get_process(process_id, include_sources=False)
    if not proc:
        raise HTTPException(status_code=404, detail="Process not found")
    restored = restore_process_revision(process_id, version)
    if not restored:
        raise HTTPException(status_code=404, detail=f"Revision v{version} not found")
    background_tasks.add_task(index_process_embedding, restored["id"])
    return restored


# -----------------------------------------------------------------------------
# Stats, Export & Import
# -----------------------------------------------------------------------------

@app.get("/api/stats")
async def get_stats():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as total FROM items;")
        total = cursor.fetchone()["total"]

        cursor.execute("SELECT type, COUNT(*) as count FROM items GROUP BY type;")
        type_counts = {row["type"]: row["count"] for row in cursor.fetchall()}

        cursor.execute("SELECT COUNT(*) as total_embeddings FROM embeddings;")
        total_embeddings = cursor.fetchone()["total_embeddings"]

        cursor.execute("SELECT COUNT(*) as total_processes FROM processes;")
        total_processes = cursor.fetchone()["total_processes"]

        cursor.execute("SELECT COUNT(*) as total_chunks FROM knowledge_chunks;")
        total_chunks = cursor.fetchone()["total_chunks"]

    return {
        "schema_version": get_schema_version(),
        "total_items": total,
        "total_processes": total_processes,
        "total_chunks": total_chunks,
        "type_counts": type_counts,
        "total_embeddings": total_embeddings,
        "model": EMBEDDING_MODEL,
    }


@app.get("/api/export")
async def export_vault(version: int = Query(2, ge=1, le=2)):
    return export_vault_data(version=version)


@app.post("/api/import")
async def import_vault(req: ImportRequest, background_tasks: BackgroundTasks):
    try:
        imported_items, imported_process_ids = import_vault_data(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    for saved in imported_items:
        if saved["type"] == "document":
            background_tasks.add_task(index_document_chunks, saved["id"])
        else:
            background_tasks.add_task(
                process_and_index_item,
                item_id=saved["id"],
                payload_text=saved["payload"],
                auto_scrape=False,
                source_url=saved["source_url"],
            )

    for pid in imported_process_ids:
        background_tasks.add_task(index_process_embedding, pid)

    return {
        "status": "ok",
        "imported": len(imported_items),
        "imported_processes": len(imported_process_ids),
        "message": f"Successfully imported {len(imported_items)} items and {len(imported_process_ids)} processes into vault.",
    }


# Static web UI routing
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.api_route("/favicon.ico", methods=["GET", "HEAD"])
    async def serve_favicon():
        ico_file = STATIC_DIR / "favicon.ico"
        if ico_file.exists():
            return FileResponse(str(ico_file), media_type="image/x-icon")
        svg_file = STATIC_DIR / "favicon.svg"
        if svg_file.exists():
            return FileResponse(str(svg_file), media_type="image/svg+xml")
        raise HTTPException(status_code=404)

    @app.get("/")
    async def serve_index():
        index_file = STATIC_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"status": "ok", "message": "Amber daemon running. Web UI not found in static dir."}


def main():
    import uvicorn
    from backend.config import HOST, PORT
    uvicorn.run("backend.app:app", host=HOST, port=PORT, reload=False)


if __name__ == "__main__":
    main()
