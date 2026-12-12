import os
import tempfile
import pytest

# Ensure an isolated temp DB if run standalone
if "AMBER_DB_PATH" not in os.environ:
    _tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    os.environ["AMBER_DB_PATH"] = _tmp.name

import numpy as np
from fastapi.testclient import TestClient

from backend.db import init_db, get_schema_version, get_item, save_process_embedding
from backend.config import EMBEDDING_MODEL
from backend.core.knowledge import save_knowledge
from backend.core.processes import (
    create_process,
    append_to_process,
    update_process,
    get_process,
    list_processes,
    remove_process,
    record_process_use,
    index_process_embedding,
)
from backend.core.models import ProcessStepInput, ProcessSourceInput
from backend.core.retrieval import search_vault
from backend.app import app


@pytest.fixture(scope="module", autouse=True)
def ensure_v2_schema():
    init_db()


def test_schema_version_is_v2():
    assert get_schema_version() == 2


def test_process_lifecycle_and_source_immutability(monkeypatch):
    # 1. Save an original knowledge source
    src = save_knowledge(
        payload="df -h && du -sh /* | sort -rh | head -n 20",
        title="Disk usage triage commands",
        tags="linux,disk,triage",
        notes="Original chat note from troubleshooting session",
    )
    src_id = src["id"]

    # 2. Create a structured process linked to that source
    proc = create_process(
        title="Diagnose High Disk Usage on Ubuntu",
        objective="Identify and safely reclaim disk space on a full Ubuntu root volume",
        description="Standard step-by-step disk triage runbook.",
        prerequisites=["SSH access with sudo privileges"],
        environment="Ubuntu 22.04 / 24.04",
        warnings=["Never delete open log files blindly without checking lsof"],
        tags="ubuntu,disk,storage",
        category="troubleshooting",
        steps=[
            ProcessStepInput(
                title="Check filesystem utilization",
                instruction="Inspect mounted filesystems to confirm which mount is full.",
                command="df -h",
                expected_result="Shows percentage used per mount point",
            ),
            ProcessStepInput(
                title="Find largest directories",
                instruction="Locate top space consumers under root.",
                command="sudo du -xhd1 / | sort -rh | head -n 15",
                validation="Identify directories consuming >10GB",
            ),
        ],
        sources=[
            ProcessSourceInput(
                item_id=src_id,
                relationship="derived_from",
                excerpt="Core du/df triage commands",
            )
        ],
    )

    assert proc is not None
    assert proc["version"] == 1
    assert len(proc["steps"]) == 2
    assert proc["steps"][0]["step_order"] == 1
    assert proc["steps"][1]["step_order"] == 2
    assert len(proc["sources"]) == 1
    assert proc["sources"][0]["item_id"] == src_id

    # 3. Append a step and warning -> version bumps to 2
    updated = append_to_process(
        process_id=proc["id"],
        steps=[
            ProcessStepInput(
                title="Vacuum systemd journal logs",
                instruction="Trim journald logs older than 7 days.",
                command="sudo journalctl --vacuum-time=7d",
                recovery="Logs are rotated automatically; no rollback needed",
            )
        ],
        warnings=["Check /var/lib/docker before pruning containers"],
    )
    assert updated["version"] == 2
    assert len(updated["steps"]) == 3
    assert updated["steps"][2]["step_order"] == 3
    assert len(updated["warnings"]) == 2

    # 4. Lexical search finds the process by step command and title
    lex = search_vault("journalctl vacuum", scope="processes", mode="lexical")
    assert lex["total_hits"] >= 1
    assert lex["results"][0]["id"] == proc["id"]
    assert lex["results"][0]["record_kind"] == "process"

    # 5. Hybrid semantic search finds the process via vector similarity (deterministic offline test)
    vec = np.zeros(384, dtype=np.float32)
    vec[0] = 1.0
    save_process_embedding(proc["id"], EMBEDDING_MODEL, vec.tobytes())
    monkeypatch.setattr("backend.search.embed_text", lambda _text: vec)
    hyb = search_vault("reclaim full ubuntu hard drive storage", scope="processes", mode="hybrid")
    assert hyb["total_hits"] >= 1
    assert any(r["id"] == proc["id"] for r in hyb["results"])

    # 6. Unified scope="all" returns both knowledge and processes
    unified = search_vault("disk", scope="all", mode="lexical")
    kinds = {r["record_kind"] for r in unified["results"]}
    assert "process" in kinds
    assert "knowledge" in kinds

    # 7. Touch increments use_count
    assert record_process_use(proc["id"]) is True
    fetched = get_process(proc["id"])
    assert fetched["use_count"] == 1

    # 8. Deleting the process preserves the original knowledge item (immutability)
    assert remove_process(proc["id"]) is True
    assert get_process(proc["id"]) is None
    preserved_source = get_item(src_id)
    assert preserved_source is not None
    assert preserved_source["title"] == "Disk usage triage commands"


def test_process_validation_rejects_unknown_source():
    with pytest.raises(ValueError, match="Unknown source knowledge"):
        create_process(
            title="Invalid Source Process",
            objective="Should fail validation",
            steps=[ProcessStepInput(instruction="Step one")],
            source_item_ids=["non-existent-item-id-999"],
        )


def test_processes_http_api_and_export_v2_roundtrip():
    client = TestClient(app)

    # Create a knowledge item via API
    ing = client.post(
        "/api/ingest",
        json={"payload": "sudo ufw allow OpenSSH && sudo ufw enable", "title": "UFW Firewall Setup"},
    )
    assert ing.status_code == 200
    src_id = ing.json()["id"]

    # Create process via API
    res = client.post(
        "/api/processes",
        json={
            "title": "Bare-Metal Ubuntu Firewall Hardening",
            "objective": "Lock down incoming ports on a fresh Ubuntu server",
            "environment": "Ubuntu 24.04",
            "category": "infrastructure",
            "steps": [
                {
                    "title": "Allow SSH before enabling firewall",
                    "instruction": "Ensure SSH port 22 is permitted so you do not lock yourself out.",
                    "command": "sudo ufw allow OpenSSH",
                },
                {
                    "title": "Enable UFW",
                    "instruction": "Turn on UFW and verify active rules.",
                    "command": "sudo ufw enable && sudo ufw status verbose",
                },
            ],
            "source_item_ids": [src_id],
        },
    )
    assert res.status_code == 200
    proc = res.json()
    pid = proc["id"]
    assert len(proc["steps"]) == 2
    assert len(proc["sources"]) == 1

    # List & Get
    list_res = client.get("/api/processes?category=infrastructure")
    assert list_res.status_code == 200
    assert any(p["id"] == pid for p in list_res.json()["processes"])

    get_res = client.get(f"/api/processes/{pid}")
    assert get_res.status_code == 200
    assert get_res.json()["title"] == "Bare-Metal Ubuntu Firewall Hardening"

    # PATCH append step
    patch_res = client.patch(
        f"/api/processes/{pid}",
        json={"steps": [{"instruction": "Allow HTTPS traffic", "command": "sudo ufw allow 443/tcp"}]},
    )
    assert patch_res.status_code == 200
    assert len(patch_res.json()["steps"]) == 3
    assert patch_res.json()["version"] == 2

    # Search via API with scope=processes
    search_res = client.get("/api/search?q=ufw&scope=processes&mode=lexical")
    assert search_res.status_code == 200
    assert any(r["id"] == pid for r in search_res.json()["results"])

    # Stats includes schema_version & total_processes
    stats_res = client.get("/api/stats")
    assert stats_res.status_code == 200
    assert stats_res.json()["schema_version"] == 2
    assert stats_res.json()["total_processes"] >= 1

    # Export v2 -> Delete -> Import v2 -> Verify restored
    exp = client.get("/api/export")
    assert exp.status_code == 200
    exp_data = exp.json()
    assert exp_data["version"] == 2
    assert any(p["id"] == pid for p in exp_data["processes"])

    del_res = client.delete(f"/api/processes/{pid}")
    assert del_res.status_code == 200
    assert client.get(f"/api/processes/{pid}").status_code == 404

    imp = client.post("/api/import", json=exp_data)
    assert imp.status_code == 200
    assert imp.json()["imported_processes"] >= 1

    restored = client.get(f"/api/processes/{pid}")
    assert restored.status_code == 200
    assert len(restored.json()["steps"]) == 3
    assert len(restored.json()["sources"]) == 1
