import base64
import logging
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import DATA_DIR, EMBEDDING_MODEL, EMBED_TEXT_TRUNCATE_CHARS
from backend.db import (
    get_db,
    get_item,
    get_item_chunks,
    save_chunk_embedding,
    save_embedding,
)
from backend.core.knowledge import save_knowledge
from backend.search import embed_text

logger = logging.getLogger("amber.core.documents")

SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt", ".rst", ".log", ".pdf"}
DEFAULT_CHUNK_CHARS = 1200
DEFAULT_CHUNK_OVERLAP = 150


def _split_long_block(
    text: str,
    max_chars: int = DEFAULT_CHUNK_CHARS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """Splits a long text block on paragraph/line boundaries up to max_chars with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    chunks: List[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            # Hard-split very large single paragraph with overlap
            start = 0
            step = max(1, max_chars - overlap)
            while start < len(para):
                piece = para[start : start + max_chars].strip()
                if piece:
                    chunks.append(piece)
                start += step
            continue

        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
                tail = current[-overlap:].strip() if overlap > 0 and len(current) > overlap else ""
                current = f"{tail}\n\n{para}".strip() if tail and len(tail) + len(para) + 2 <= max_chars else para
            else:
                current = para

    if current:
        chunks.append(current)
    return chunks


def chunk_markdown(
    text: str,
    max_chars: int = DEFAULT_CHUNK_CHARS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[Dict[str, Any]]:
    """Heading-aware deterministic Markdown chunker."""
    heading_re = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
    sections: List[Tuple[Optional[str], List[str]]] = []
    current_heading: Optional[str] = None
    current_lines: List[str] = []

    for line in text.splitlines():
        m = heading_re.match(line)
        if m:
            if current_lines or current_heading is not None:
                sections.append((current_heading, current_lines))
            current_heading = m.group(2).strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines or current_heading is not None:
        sections.append((current_heading, current_lines))

    chunks: List[Dict[str, Any]] = []
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body and heading:
            chunks.append({"heading": heading, "page_number": None, "content": heading})
            continue
        for piece in _split_long_block(body, max_chars=max_chars, overlap=overlap):
            chunks.append({"heading": heading, "page_number": None, "content": piece})

    return chunks


def chunk_plain_text(
    text: str,
    max_chars: int = DEFAULT_CHUNK_CHARS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
    page_number: Optional[int] = None,
    heading: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Paragraph-aware plain text chunker."""
    return [
        {"heading": heading, "page_number": page_number, "content": piece}
        for piece in _split_long_block(text, max_chars=max_chars, overlap=overlap)
    ]


def extract_pdf_pages(file_path: Path) -> List[Tuple[int, str]]:
    """Extracts per-page text from a PDF using Poppler pdftotext (or pypdf fallback)."""
    pdftotext_bin = shutil.which("pdftotext")
    if pdftotext_bin:
        proc = subprocess.run(
            [pdftotext_bin, str(file_path), "-"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise ValueError(f"pdftotext failed: {proc.stderr.strip()}")
        raw_pages = proc.stdout.split("\f")
        pages: List[Tuple[int, str]] = []
        for idx, page_text in enumerate(raw_pages, start=1):
            cleaned = page_text.strip()
            if cleaned:
                pages.append((idx, cleaned))
        return pages

    try:
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            cleaned = (page.extract_text() or "").strip()
            if cleaned:
                pages.append((idx, cleaned))
        return pages
    except ImportError as exc:
        raise ValueError(
            "PDF extraction requires 'pdftotext' (poppler-utils) or Python package 'pypdf'."
        ) from exc


def ingest_document(
    file_path: Optional[str] = None,
    filename: Optional[str] = None,
    content_bytes: Optional[bytes] = None,
    content_text: Optional[str] = None,
    content_base64: Optional[str] = None,
    title: Optional[str] = None,
    tags: Optional[str] = None,
    notes: Optional[str] = None,
    max_chunk_chars: int = DEFAULT_CHUNK_CHARS,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> Dict[str, Any]:
    """
    Imports a Markdown, TXT, or PDF document into Amber:
    1. Preserves the original document under DATA_DIR/documents/.
    2. Extracts clean text and stores the parent record in `items` (type='document').
    3. Splits content into deterministic chunks stored in `knowledge_chunks` & `knowledge_chunks_fts`.
    """
    source_path: Optional[Path] = None
    if file_path:
        source_path = Path(file_path).expanduser().resolve()
        if not source_path.exists() or not source_path.is_file():
            raise ValueError(f"Document file not found: {file_path}")
        orig_name = filename or source_path.name
        ext = source_path.suffix.lower() or ".txt"
        raw_bytes = source_path.read_bytes()
    else:
        orig_name = (filename or "document.txt").strip()
        ext = Path(orig_name).suffix.lower() or ".txt"
        if content_bytes is not None:
            raw_bytes = content_bytes
        elif content_base64 is not None:
            b64_clean = content_base64.split(",", 1)[-1]
            raw_bytes = base64.b64decode(b64_clean)
        elif content_text is not None:
            raw_bytes = content_text.encode("utf-8")
        else:
            raise ValueError("Must provide file_path, content_text, content_base64, or content_bytes")

    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported document format '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    item_id = str(uuid.uuid4())
    docs_dir = DATA_DIR / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)
    stored_path = docs_dir / f"{item_id}{ext}"
    stored_path.write_bytes(raw_bytes)

    # Extract text and chunk by format
    if ext == ".pdf":
        pages = extract_pdf_pages(stored_path)
        if not pages:
            stored_path.unlink(missing_ok=True)
            raise ValueError("No extractable text found in PDF document.")
        full_text = "\n\n".join(f"## Page {pnum}\n\n{ptext}" for pnum, ptext in pages)
        chunks: List[Dict[str, Any]] = []
        for pnum, ptext in pages:
            chunks.extend(
                chunk_plain_text(
                    ptext,
                    max_chars=max_chunk_chars,
                    overlap=chunk_overlap,
                    page_number=pnum,
                    heading=f"Page {pnum}",
                )
            )
    elif ext in (".md", ".markdown"):
        full_text = raw_bytes.decode("utf-8", errors="replace")
        chunks = chunk_markdown(full_text, max_chars=max_chunk_chars, overlap=chunk_overlap)
    else:
        full_text = raw_bytes.decode("utf-8", errors="replace")
        chunks = chunk_plain_text(full_text, max_chars=max_chunk_chars, overlap=chunk_overlap)

    if not chunks:
        stored_path.unlink(missing_ok=True)
        raise ValueError("Document contains no readable text content.")

    resolved_title = (title.strip() if title else "") or Path(orig_name).stem.replace("_", " ").replace("-", " ")
    preview_snippet = chunks[0]["content"][:220].replace("\n", " ").strip()
    fmt_label = ext.lstrip(".").upper()
    context_str = f"Document ({fmt_label}, {len(chunks)} chunks): {orig_name}"

    save_knowledge(
        item_id=item_id,
        item_type="document",
        title=resolved_title,
        payload=preview_snippet,
        context=context_str,
        source_url=str(source_path) if source_path else str(stored_path),
        notes=notes,
        tags=tags,
        raw_content=full_text,
    )

    with get_db() as conn:
        cursor = conn.cursor()
        for idx, ch in enumerate(chunks):
            chunk_id = str(uuid.uuid4())
            cursor.execute(
                """
                INSERT INTO knowledge_chunks (id, item_id, chunk_index, heading, page_number, content)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (chunk_id, item_id, idx, ch.get("heading"), ch.get("page_number"), ch["content"]),
            )
            cursor.execute(
                """
                INSERT INTO knowledge_chunks_fts (id, item_id, heading, content)
                VALUES (?, ?, ?, ?);
                """,
                (chunk_id, item_id, ch.get("heading") or "", ch["content"]),
            )

    return {
        "id": item_id,
        "type": "document",
        "title": resolved_title,
        "filename": orig_name,
        "stored_path": str(stored_path),
        "chunk_count": len(chunks),
        "char_count": len(full_text),
    }


def rebuild_document_chunks(
    item_id: str,
    raw_content: str,
    fmt_hint: Optional[str] = None,
    max_chunk_chars: int = DEFAULT_CHUNK_CHARS,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> int:
    """Rebuilds knowledge_chunks and knowledge_chunks_fts from raw_content (e.g. after v2 import)."""
    if not raw_content or not raw_content.strip():
        return 0

    is_markdown = bool(fmt_hint and "MD" in fmt_hint.upper()) or bool(
        re.search(r"^#{1,6}\s+", raw_content, re.M)
    )
    if is_markdown:
        chunks = chunk_markdown(raw_content, max_chars=max_chunk_chars, overlap=chunk_overlap)
    else:
        chunks = chunk_plain_text(raw_content, max_chars=max_chunk_chars, overlap=chunk_overlap)

    if not chunks:
        return 0

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM knowledge_chunks_fts WHERE item_id = ?;", (item_id,))
        cursor.execute("DELETE FROM knowledge_chunks WHERE item_id = ?;", (item_id,))
        for idx, ch in enumerate(chunks):
            chunk_id = str(uuid.uuid4())
            cursor.execute(
                """
                INSERT INTO knowledge_chunks (id, item_id, chunk_index, heading, page_number, content)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (chunk_id, item_id, idx, ch.get("heading"), ch.get("page_number"), ch["content"]),
            )
            cursor.execute(
                """
                INSERT INTO knowledge_chunks_fts (id, item_id, heading, content)
                VALUES (?, ?, ?, ?);
                """,
                (chunk_id, item_id, ch.get("heading") or "", ch["content"]),
            )
    return len(chunks)


def index_document_chunks(item_id: str) -> int:
    """Computes and stores dense vector embeddings for all chunks of a document item."""
    chunks = get_item_chunks(item_id)
    if not chunks:
        return 0
    indexed = 0
    try:
        item = get_item(item_id)
        if item:
            parent_text = f"{item['title']}\n{item['payload']}\n{(item.get('raw_content') or '')[:EMBED_TEXT_TRUNCATE_CHARS]}"
            pvec = embed_text(parent_text)
            save_embedding(item_id, EMBEDDING_MODEL, pvec.tobytes())

        for ch in chunks:
            heading = ch.get("heading") or ""
            text = f"{heading}\n{ch['content']}".strip()[:EMBED_TEXT_TRUNCATE_CHARS]
            if not text:
                continue
            vec = embed_text(text)
            save_chunk_embedding(ch["id"], EMBEDDING_MODEL, vec.tobytes())
            indexed += 1
        logger.info(f"Indexed {indexed} chunk embeddings for document {item_id}")
    except Exception as e:
        logger.error(f"Error indexing document chunks for {item_id}: {e}")
    return indexed
