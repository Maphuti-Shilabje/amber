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
