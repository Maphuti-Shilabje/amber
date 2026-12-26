import logging
import uuid
from typing import Optional, Dict, Any, List
from urllib.parse import urlparse

from backend.config import DATA_DIR, EMBEDDING_MODEL, EMBED_TEXT_TRUNCATE_CHARS
from backend.db import (
    get_db,
    upsert_item,
    get_item,
    list_items,
    delete_item,
    touch_item,
    save_embedding,
)
from backend.scraper import extract_url_content
from backend.search import embed_text

logger = logging.getLogger("amber.core.knowledge")

COMMAND_PREFIXES = {
    "docker", "git", "sudo", "python", "python3", "pip", "pipx", "npm", "npx",
    "cargo", "curl", "wget", "tar", "cat", "echo", "systemctl", "ssh", "grep",
    "apt", "apt-get", "service", "journalctl", "chmod", "chown", "pkill", "kill",
    "amber", "amber-server", "ls", "cd", "mkdir", "rm", "cp", "mv", "touch",
    "uv", "pytest", "kubectl", "helm", "terraform", "rsync", "scp", "find",
    "pg_dump", "pg_restore", "psql", "mysql", "sqlite3", "ufw", "ss", "df",
    "du", "lsof", "nginx", "certbot",
}


def infer_item_type(payload: str) -> str:
    trimmed = payload.strip()
    if trimmed.startswith(("http://", "https://")):
        return "bookmark"
    first_word = trimmed.split()[0].lower() if trimmed.split() else ""
    if (
        first_word in COMMAND_PREFIXES
        or " | " in trimmed
        or " && " in trimmed
        or " > " in trimmed
        or " >> " in trimmed
        or trimmed.startswith(("./", "$", "~/"))
    ):
        return "command"
    if "\n" in trimmed and any(
        kw in trimmed
        for kw in ("def ", "import ", "const ", "let ", "function", "class ", "SELECT ", "CREATE ")
    ):
        return "snippet"
    if (trimmed.startswith('"') and trimmed.endswith('"')) or (
        trimmed.startswith("\u201c") and trimmed.endswith("\u201d")
    ):
        return "highlight"
    return "note"


def auto_derive_title(payload: str, item_type: str) -> str:
    trimmed = payload.strip()
    if item_type == "bookmark":
        try:
            parsed = urlparse(trimmed)
            domain = parsed.netloc or parsed.path
            path_part = parsed.path.strip("/").split("/")[-1] if parsed.path.strip("/") else ""
            if path_part:
                return f"{domain}: {path_part}"
            return domain or "Web Bookmark"
        except Exception:
            return trimmed[:50]
    first_line = trimmed.splitlines()[0][:60] if trimmed.splitlines() else ""
    return first_line or "Untitled"


def save_knowledge(
    payload: str,
    title: Optional[str] = None,
    item_type: Optional[str] = None,
    source_url: Optional[str] = None,
    context: Optional[str] = None,
    notes: Optional[str] = None,
    tags: Optional[str] = None,
    raw_content: Optional[str] = None,
    item_id: Optional[str] = None,
    created_at: Optional[int] = None,
    use_count: Optional[int] = None,
    last_used_at: Optional[int] = None,
) -> Dict[str, Any]:
    """Validates, infers defaults, and persists a knowledge record to SQLite."""
    if not payload or not payload.strip():
        raise ValueError("payload must not be empty")

    resolved_id = item_id or str(uuid.uuid4())
    resolved_type = item_type or infer_item_type(payload)
    resolved_title = (title.strip() if title else "") or auto_derive_title(payload, resolved_type)
    resolved_url = source_url
    if not resolved_url and resolved_type == "bookmark" and payload.strip().startswith(("http://", "https://")):
        resolved_url = payload.strip()

    upsert_item(
        item_id=resolved_id,
        item_type=resolved_type,
        title=resolved_title,
        payload=payload,
        context=context,
        source_url=resolved_url,
        notes=notes,
        tags=tags,
        raw_content=raw_content,
        created_at=created_at,
        use_count=use_count,
        last_used_at=last_used_at,
    )

    return {
        "id": resolved_id,
        "type": resolved_type,
        "title": resolved_title,
        "source_url": resolved_url,
    }


def process_and_index_item(
    item_id: str,
    payload_text: str,
    auto_scrape: bool,
    source_url: Optional[str],
) -> None:
    """Scrapes optional URL content and computes the dense vector embedding for a knowledge item."""
    try:
        raw_text = ""
        if auto_scrape and source_url:
            scraped = extract_url_content(source_url)
            if scraped and scraped.get("content"):
                raw_text = scraped["content"]
                with get_db() as conn:
                    cursor = conn.cursor()
                    cursor.execute("UPDATE items SET raw_content = ? WHERE id = ?;", (raw_text, item_id))

        item = get_item(item_id)
        if item:
            embed_source = (
                f"{item['title']}\n{item['payload']}\n"
                f"{item.get('notes') or ''}\n{item.get('tags') or ''}"
            )
            effective_raw = raw_text or item.get("raw_content") or ""
            if effective_raw:
                embed_source += f"\n{effective_raw[:EMBED_TEXT_TRUNCATE_CHARS]}"
            vec = embed_text(embed_source)
            save_embedding(item_id, EMBEDDING_MODEL, vec.tobytes())
            logger.info(f"Vector embedding saved for item {item_id}")
    except Exception as e:
        logger.error(f"Error processing background index for {item_id}: {e}")


def get_knowledge(item_id: str) -> Optional[Dict[str, Any]]:
    return get_item(item_id)


def list_knowledge(
    limit: int = 50,
    offset: int = 0,
    item_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return list_items(limit=limit, offset=offset, item_type=item_type)


def delete_knowledge(item_id: str) -> bool:
    deleted = delete_item(item_id)
    if deleted:
        docs_dir = DATA_DIR / "documents"
        if docs_dir.exists():
            for stored in docs_dir.glob(f"{item_id}.*"):
                try:
                    stored.unlink(missing_ok=True)
                except OSError:
                    pass
    return deleted


def touch_knowledge(item_id: str) -> bool:
    return touch_item(item_id)
