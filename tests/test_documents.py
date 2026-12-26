import base64
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pytest

if "AMBER_DB_PATH" not in os.environ:
    _tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    os.environ["AMBER_DB_PATH"] = _tmp.name

from fastapi.testclient import TestClient

from backend.config import EMBEDDING_MODEL
from backend.db import init_db, get_item_chunks, save_chunk_embedding, delete_item
from backend.core.documents import ingest_document, chunk_markdown
from backend.core.retrieval import search_vault
from backend.app import app

REPO_ROOT = Path(__file__).resolve().parent.parent
AMBER_CLI_BIN = REPO_ROOT / "cli" / "amber"


@pytest.fixture(scope="module", autouse=True)
def ensure_schema():
    init_db()


def test_markdown_deep_chunk_retrieval_and_cleanup(monkeypatch):
    # Create a long multi-section Markdown document (>4000 chars) where the target
    # phrase lives far beyond the 2000-char single-item truncation boundary.
    filler = ("Standard infrastructure operational guidance and background context. " * 40).strip()
    md_text = (
        f"# Server Handbook\n\n{filler}\n\n"
        f"## Storage Layout\n\n{filler}\n\n"
        "## Kernel Sysctl Tuning\n\n"
        "To prevent TCP SYN floods and improve high-concurrency socket queues, configure "
        "`net.core.somaxconn = 4096` and `vm.swappiness = 10` in `/etc/sysctl.d/99-amber.conf`, "
        "then reload with `sudo sysctl --system`.\n"
    )

    doc = ingest_document(
        filename="server-handbook.md",
        content_text=md_text,
        title="Linux Server Handbook",
        tags="linux,sysctl,handbook",
        max_chunk_chars=600,
    )

    assert doc["type"] == "document"
    assert doc["chunk_count"] >= 4
    assert Path(doc["stored_path"]).exists()

    chunks = get_item_chunks(doc["id"])
    assert len(chunks) == doc["chunk_count"]
    sysctl_chunk = next(c for c in chunks if c["heading"] == "Kernel Sysctl Tuning")
    assert "somaxconn" in sysctl_chunk["content"]

    # 1. Lexical chunk search finds the deep section and returns matched_heading
    lex = search_vault("somaxconn swappiness", scope="knowledge", item_type="document", mode="lexical")
    assert lex["total_hits"] >= 1
    top = lex["results"][0]
    assert top["id"] == doc["id"]
    assert top["matched_heading"] == "Kernel Sysctl Tuning"

    # 2. Vector chunk search (deterministic offline vector on the deep chunk)
    vec = np.zeros(384, dtype=np.float32)
    vec[7] = 1.0
    save_chunk_embedding(sysctl_chunk["id"], EMBEDDING_MODEL, vec.tobytes())
    monkeypatch.setattr("backend.search.embed_text", lambda _text: vec)

    hyb = search_vault("high concurrency tcp queue tuning", scope="knowledge", item_type="document", mode="hybrid")
    assert hyb["total_hits"] >= 1
    assert any(r["id"] == doc["id"] and r.get("matched_heading") == "Kernel Sysctl Tuning" for r in hyb["results"])

    # 3. Deleting the document cascades chunks and cleans up knowledge_chunks_fts
    assert delete_item(doc["id"]) is True
    assert get_item_chunks(doc["id"]) == []
    after_del = search_vault("somaxconn", scope="knowledge", mode="lexical")
    assert all(r["id"] != doc["id"] for r in after_del["results"])

    Path(doc["stored_path"]).unlink(missing_ok=True)


def test_document_http_api_base64_upload_and_chunks():
    client = TestClient(app)
    sample_md = "# Backup Policy\n\n## Retention\n\nKeep 7 daily, 4 weekly, and 6 monthly snapshots.\n"
    b64 = "data:text/markdown;base64," + base64.b64encode(sample_md.encode("utf-8")).decode("ascii")

    res = client.post(
        "/api/documents/import",
        json={
            "filename": "backup-policy.md",
            "content_base64": b64,
            "tags": "backups,policy",
        },
    )
    assert res.status_code == 200
    doc = res.json()
    assert doc["status"] == "ok"
    assert doc["chunk_count"] >= 2

    chunks_res = client.get(f"/api/items/{doc['id']}/chunks")
    assert chunks_res.status_code == 200
    assert chunks_res.json()["count"] == doc["chunk_count"]

    stats = client.get("/api/stats").json()
    assert stats["total_chunks"] >= doc["chunk_count"]

    Path(doc["stored_path"]).unlink(missing_ok=True)


def test_cli_doc_import_and_chunks_without_daemon():
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp_db, tempfile.NamedTemporaryFile(
        suffix=".md", mode="w", encoding="utf-8", delete=False
    ) as tmp_md:
        db_path = tmp_db.name
        md_path = tmp_md.name
        tmp_md.write("# WireGuard Setup\n\n## Generate Keys\n\nRun `wg genkey | tee privatekey | wg pubkey > publickey`.\n")

    try:
        env = os.environ.copy()
        env["AMBER_DB_PATH"] = db_path

        r_imp = subprocess.run(
            [str(AMBER_CLI_BIN), "doc", "import", md_path, "-t", "WireGuard Guide", "-g", "vpn,wireguard"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "[OK] Imported document 'WireGuard Guide'" in r_imp.stdout
        doc_id = r_imp.stdout.split("id: ")[1].split(")")[0].strip()

        r_chunks = subprocess.run(
            [str(AMBER_CLI_BIN), "doc", "chunks", doc_id],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "Generate Keys" in r_chunks.stdout
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)
        if os.path.exists(md_path):
            os.remove(md_path)


def _build_minimal_pdf(text: str) -> bytes:
    """Generates a valid single-page PDF 1.4 containing literal text for pdftotext testing."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def test_pdf_ingestion_file_cleanup_and_export_v2_chunk_rebuild():
    from backend.core.knowledge import delete_knowledge
    from backend.core.portability import export_vault_data, import_vault_data
    from backend.core.models import ImportRequest

    pdf_bytes = _build_minimal_pdf("Amber PDF extraction verification token zxcvbnm987")
    doc = ingest_document(
        filename="sample-guide.pdf",
        content_bytes=pdf_bytes,
        title="Sample PDF Guide",
        tags="pdf,test",
    )
    stored = Path(doc["stored_path"])
    assert stored.exists()
    chunks = get_item_chunks(doc["id"])
    assert len(chunks) == 1
    assert chunks[0]["page_number"] == 1
    assert "zxcvbnm987" in chunks[0]["content"]

    # Export v2 before deleting
    exported = export_vault_data(version=2)

    # Deleting via delete_knowledge removes both DB rows AND stored PDF on disk
    assert delete_knowledge(doc["id"]) is True
    assert not stored.exists()
    assert get_item_chunks(doc["id"]) == []

    # Re-importing v2 backup rebuilds knowledge_chunks and chunk FTS
    import_vault_data(ImportRequest(**exported))
    rebuilt = get_item_chunks(doc["id"])
    assert len(rebuilt) >= 1
    hit = search_vault("zxcvbnm987", scope="knowledge", item_type="document", mode="lexical")
    assert any(r["id"] == doc["id"] for r in hit["results"])

    # Clean up test record
    delete_knowledge(doc["id"])
