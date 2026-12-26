import sqlite3
import time
import json
import logging
from typing import Optional, List, Dict, Any, Tuple
from contextlib import contextmanager
from backend.config import DB_PATH, DB_CONNECT_TIMEOUT_SEC, DB_BUSY_TIMEOUT_MS

logger = logging.getLogger("amber.db")


@contextmanager
def get_db():
    conn = sqlite3.connect(str(DB_PATH), timeout=DB_CONNECT_TIMEOUT_SEC)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute(f"PRAGMA busy_timeout={DB_BUSY_TIMEOUT_MS};")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        cursor = conn.cursor()
        
        # 1. Primary items table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            title TEXT NOT NULL,
            payload TEXT NOT NULL,
            context TEXT,
            source_url TEXT,
            notes TEXT,
            tags TEXT,
            raw_content TEXT,
            use_count INTEGER DEFAULT 0,
            created_at INTEGER NOT NULL,
            last_used_at INTEGER
        );
        """)

        # 2. FTS5 Virtual Table for full-text search
        cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
            id UNINDEXED,
            title,
            payload,
            tags,
            notes,
            raw_content,
            tokenize = 'porter unicode61'
        );
        """)

        # 3. Vector Embeddings table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS embeddings (
            item_id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
            model TEXT NOT NULL,
            embedding BLOB NOT NULL
        );
        """)

        # 4. Triggers to keep items_fts in sync with items table
        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
            INSERT INTO items_fts(id, title, payload, tags, notes, raw_content)
            VALUES (new.id, new.title, new.payload, new.tags, new.notes, new.raw_content);
        END;
        """)

        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
            DELETE FROM items_fts WHERE id = old.id;
        END;
        """)

        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
            DELETE FROM items_fts WHERE id = old.id;
            INSERT INTO items_fts(id, title, payload, tags, notes, raw_content)
            VALUES (new.id, new.title, new.payload, new.tags, new.notes, new.raw_content);
        END;
        """)

        # Indexes for fast filtering
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_items_type ON items(type);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_items_created_at ON items(created_at DESC);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_items_last_used ON items(last_used_at DESC);")

        # 5. V2 Schema Metadata
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)
        cursor.execute("""
        INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('schema_version', '2');
        """)

        # 6. V2 Processes & Ordered Steps
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS processes (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            objective TEXT NOT NULL,
            description TEXT,
            prerequisites TEXT,
            environment TEXT,
            warnings TEXT,
            tags TEXT,
            category TEXT,
            version INTEGER DEFAULT 1,
            use_count INTEGER DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            last_used_at INTEGER
        );
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS process_steps (
            id TEXT PRIMARY KEY,
            process_id TEXT NOT NULL REFERENCES processes(id) ON DELETE CASCADE,
            step_order INTEGER NOT NULL,
            title TEXT,
            instruction TEXT NOT NULL,
            command TEXT,
            expected_result TEXT,
            warning TEXT,
            validation TEXT,
            recovery TEXT,
            UNIQUE(process_id, step_order)
        );
        """)

        # 7. V2 Process FTS5 & Embeddings
        cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS processes_fts USING fts5(
            id UNINDEXED,
            title,
            objective,
            description,
            steps_text,
            environment,
            tags,
            tokenize = 'porter unicode61'
        );
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS process_embeddings (
            process_id TEXT PRIMARY KEY REFERENCES processes(id) ON DELETE CASCADE,
            model TEXT NOT NULL,
            embedding BLOB NOT NULL
        );
        """)

        # 8. V2 Source Attribution & Lineage (many-to-many between processes and knowledge items)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS process_sources (
            process_id TEXT NOT NULL REFERENCES processes(id) ON DELETE CASCADE,
            item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            relationship TEXT DEFAULT 'derived_from',
            excerpt TEXT,
            created_at INTEGER NOT NULL,
            PRIMARY KEY (process_id, item_id)
        );
        """)

        # V2 Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_process_steps_order ON process_steps(process_id, step_order ASC);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_processes_created_at ON processes(created_at DESC);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_processes_category ON processes(category);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_process_sources_item ON process_sources(item_id);")

        # 9. V2 Phase 4: Document Chunks & Chunk-Level Indexing
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS knowledge_chunks (
            id TEXT PRIMARY KEY,
            item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL,
            heading TEXT,
            page_number INTEGER,
            content TEXT NOT NULL,
            UNIQUE(item_id, chunk_index)
        );
        """)

        cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts USING fts5(
            id UNINDEXED,
            item_id UNINDEXED,
            heading,
            content,
            tokenize = 'porter unicode61'
        );
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chunk_embeddings (
            chunk_id TEXT PRIMARY KEY REFERENCES knowledge_chunks(id) ON DELETE CASCADE,
            model TEXT NOT NULL,
            embedding BLOB NOT NULL
        );
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_item ON knowledge_chunks(item_id, chunk_index ASC);")

        # 10. V2 Phase 5: Process Revision History
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS process_revisions (
            id TEXT PRIMARY KEY,
            process_id TEXT NOT NULL REFERENCES processes(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL,
            change_note TEXT,
            created_at INTEGER NOT NULL,
            UNIQUE(process_id, version)
        );
        """)

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_process_revisions_lookup "
            "ON process_revisions(process_id, version DESC);"
        )


def upsert_item(
    item_id: str,
    item_type: str,
    title: str,
    payload: str,
    context: Optional[str] = None,
    source_url: Optional[str] = None,
    notes: Optional[str] = None,
    tags: Optional[str] = None,
    raw_content: Optional[str] = None,
    created_at: Optional[int] = None,
    use_count: Optional[int] = None,
    last_used_at: Optional[int] = None,
) -> str:
    now = int(time.time() * 1000)
    c_at = created_at if created_at is not None else now
    l_used = last_used_at if last_used_at is not None else now
    u_count = use_count if use_count is not None else 0
    
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO items (
            id, type, title, payload, context, source_url, notes, tags, raw_content, created_at, last_used_at, use_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            type = excluded.type,
            title = excluded.title,
            payload = excluded.payload,
            context = excluded.context,
            source_url = excluded.source_url,
            notes = excluded.notes,
            tags = excluded.tags,
            raw_content = CASE 
                WHEN excluded.raw_content IS NOT NULL AND excluded.raw_content != '' 
                THEN excluded.raw_content 
                ELSE items.raw_content 
            END,
            use_count = MAX(items.use_count, excluded.use_count),
            last_used_at = MAX(COALESCE(items.last_used_at, 0), excluded.last_used_at);
        """, (item_id, item_type, title, payload, context, source_url, notes, tags, raw_content, c_at, l_used, u_count))
    return item_id


def get_all_items() -> List[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM items ORDER BY created_at ASC;")
        return [dict(r) for r in cursor.fetchall()]


def get_item(item_id: str) -> Optional[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM items WHERE id = ?;", (item_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return dict(row)


def delete_item(item_id: str) -> bool:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM knowledge_chunks_fts WHERE item_id = ?;", (item_id,))
        cursor.execute("DELETE FROM items WHERE id = ?;", (item_id,))
        return cursor.rowcount > 0


def touch_item(item_id: str) -> bool:
    now = int(time.time() * 1000)
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE items 
        SET use_count = use_count + 1, last_used_at = ?
        WHERE id = ?;
        """, (now, item_id))
        return cursor.rowcount > 0


def list_items(limit: int = 50, offset: int = 0, item_type: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        if item_type:
            cursor.execute("""
            SELECT * FROM items 
            WHERE type = ? 
            ORDER BY created_at DESC 
            LIMIT ? OFFSET ?;
            """, (item_type, limit, offset))
        else:
            cursor.execute("""
            SELECT * FROM items 
            ORDER BY created_at DESC 
            LIMIT ? OFFSET ?;
            """, (limit, offset))
        return [dict(r) for r in cursor.fetchall()]


def save_embedding(item_id: str, model: str, embedding_bytes: bytes):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO embeddings (item_id, model, embedding)
        VALUES (?, ?, ?)
        ON CONFLICT(item_id) DO UPDATE SET
            model = excluded.model,
            embedding = excluded.embedding;
        """, (item_id, model, embedding_bytes))


def get_all_embeddings(model: str) -> List[Tuple[str, bytes]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT item_id, embedding FROM embeddings WHERE model = ?;", (model,))
        return cursor.fetchall()


# -----------------------------------------------------------------------------
# V2 Process Storage Helpers
# -----------------------------------------------------------------------------

def get_schema_version() -> int:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM schema_meta WHERE key = 'schema_version';")
        row = cursor.fetchone()
        if not row:
            return 1
        try:
            return int(row["value"])
        except (TypeError, ValueError):
            return 1


def refresh_process_fts(conn: sqlite3.Connection, process_id: str) -> None:
    """Rebuilds the processes_fts entry for a single process inside an active transaction."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM processes_fts WHERE id = ?;", (process_id,))

    cursor.execute("SELECT * FROM processes WHERE id = ?;", (process_id,))
    proc = cursor.fetchone()
    if not proc:
        return

    cursor.execute(
        "SELECT title, instruction, command, expected_result, warning, validation, recovery "
        "FROM process_steps WHERE process_id = ? ORDER BY step_order ASC;",
        (process_id,),
    )
    step_parts: List[str] = []
    for s in cursor.fetchall():
        for col in ("title", "instruction", "command", "expected_result", "warning", "validation", "recovery"):
            val = s[col]
            if val:
                step_parts.append(str(val))
    steps_text = "\n".join(step_parts)

    cursor.execute(
        """
        INSERT INTO processes_fts (id, title, objective, description, steps_text, environment, tags)
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (
            proc["id"],
            proc["title"] or "",
            proc["objective"] or "",
            proc["description"] or "",
            steps_text,
            proc["environment"] or "",
            proc["tags"] or "",
        ),
    )


def delete_process(process_id: str) -> bool:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM processes_fts WHERE id = ?;", (process_id,))
        cursor.execute("DELETE FROM processes WHERE id = ?;", (process_id,))
        return cursor.rowcount > 0


def touch_process(process_id: str) -> bool:
    now = int(time.time() * 1000)
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE processes
            SET use_count = use_count + 1, last_used_at = ?
            WHERE id = ?;
            """,
            (now, process_id),
        )
        return cursor.rowcount > 0


def save_process_embedding(process_id: str, model: str, embedding_bytes: bytes) -> None:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO process_embeddings (process_id, model, embedding)
            VALUES (?, ?, ?)
            ON CONFLICT(process_id) DO UPDATE SET
                model = excluded.model,
                embedding = excluded.embedding;
            """,
            (process_id, model, embedding_bytes),
        )


def get_all_process_embeddings(model: str) -> List[Tuple[str, bytes]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT process_id, embedding FROM process_embeddings WHERE model = ?;", (model,))
        return cursor.fetchall()


# -----------------------------------------------------------------------------
# V2 Document Chunk Storage Helpers
# -----------------------------------------------------------------------------

def get_item_chunks(item_id: str) -> List[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM knowledge_chunks WHERE item_id = ? ORDER BY chunk_index ASC;",
            (item_id,),
        )
        return [dict(r) for r in cursor.fetchall()]


def save_chunk_embedding(chunk_id: str, model: str, embedding_bytes: bytes) -> None:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO chunk_embeddings (chunk_id, model, embedding)
            VALUES (?, ?, ?)
            ON CONFLICT(chunk_id) DO UPDATE SET
                model = excluded.model,
                embedding = excluded.embedding;
            """,
            (chunk_id, model, embedding_bytes),
        )


def get_all_chunk_embeddings(model: str) -> List[Tuple[str, str, Optional[str], Optional[int], bytes]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT ce.chunk_id, kc.item_id, kc.heading, kc.page_number, ce.embedding
            FROM chunk_embeddings ce
            JOIN knowledge_chunks kc ON kc.id = ce.chunk_id
            WHERE ce.model = ?;
            """,
            (model,),
        )
        return cursor.fetchall()
