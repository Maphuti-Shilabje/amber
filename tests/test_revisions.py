import os
import subprocess
import tempfile
from pathlib import Path

import pytest

if "AMBER_DB_PATH" not in os.environ:
    _tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    os.environ["AMBER_DB_PATH"] = _tmp.name

from fastapi.testclient import TestClient

from backend.db import init_db, get_db
from backend.core.models import ProcessStepInput
from backend.core.processes import (
    create_process,
    update_process,
    append_to_process,
    list_process_revisions,
    restore_process_revision,
)
from backend.app import app

REPO_ROOT = Path(__file__).resolve().parent.parent
AMBER_CLI_BIN = REPO_ROOT / "cli" / "amber"


@pytest.fixture(scope="module", autouse=True)
def ensure_schema():
    init_db()


def test_revision_recording_backfill_and_restore():
    # 1. Create process -> v1 recorded
    proc = create_process(
        title="Nginx Reload Runbook",
        objective="Safely test and reload Nginx config",
        steps=[
            ProcessStepInput(
                title="Test syntax",
                instruction="Verify Nginx config syntax before reloading.",
                command="sudo nginx -t",
            )
        ],
    )
    pid = proc["id"]
    revs1 = list_process_revisions(pid)
    assert len(revs1) == 1
    assert revs1[0]["version"] == 1
    assert revs1[0]["change_note"] == "Initial version"
    assert revs1[0]["step_count"] == 1

    # 2. Simulate pre-Phase-5 process by clearing its revision rows, then updating -> backfills v1 + records v2
    with get_db() as conn:
        conn.execute("DELETE FROM process_revisions WHERE process_id = ?;", (pid,))

    updated = append_to_process(
        process_id=pid,
        steps=[
            ProcessStepInput(
                title="Reload Nginx",
                instruction="Reload workers with zero downtime.",
                command="sudo systemctl reload nginx",
            )
        ],
    )
    assert updated["version"] == 2
    assert len(updated["steps"]) == 2

    revs2 = list_process_revisions(pid)
    assert [r["version"] for r in revs2] == [2, 1]
    assert revs2[0]["step_count"] == 2
    assert revs2[1]["step_count"] == 1

    # 3. Update title via update_process -> v3
    v3 = update_process(
        process_id=pid,
        title="Nginx Zero-Downtime Reload",
        change_note="Clarified title",
    )
    assert v3["version"] == 3

    # 4. Restore v1 -> creates v4 with v1's title & 1 step, preserving v1..v3
    restored = restore_process_revision(pid, 1)
    assert restored is not None
    assert restored["version"] == 4
    assert restored["title"] == "Nginx Reload Runbook"
    assert len(restored["steps"]) == 1
    assert restored["steps"][0]["command"] == "sudo nginx -t"

    revs4 = list_process_revisions(pid)
    assert [r["version"] for r in revs4] == [4, 3, 2, 1]
    assert revs4[0]["change_note"] == "Restored from v1"


def test_revision_http_api_endpoints():
    client = TestClient(app)

    res = client.post(
        "/api/processes",
        json={
            "title": "Systemd Service Restart",
            "objective": "Restart and inspect a systemd unit",
            "steps": [{"instruction": "Restart unit", "command": "sudo systemctl restart foo"}],
        },
    )
    assert res.status_code == 200
    pid = res.json()["id"]

    # Patch to v2
    patch = client.patch(
        f"/api/processes/{pid}",
        json={
            "title": "Systemd Unit Restart & Status",
            "steps": [{"instruction": "Check status", "command": "systemctl status foo"}],
            "change_note": "Added status verification step",
        },
    )
    assert patch.status_code == 200
    assert patch.json()["version"] == 2

    # GET revisions
    rev_res = client.get(f"/api/processes/{pid}/revisions")
    assert rev_res.status_code == 200
    rev_data = rev_res.json()
    assert rev_data["count"] == 2
    assert [r["version"] for r in rev_data["revisions"]] == [2, 1]
    assert rev_data["revisions"][0]["change_note"] == "Added status verification step"

    # POST restore v1 -> becomes v3
    rest_res = client.post(f"/api/processes/{pid}/revisions/1/restore")
    assert rest_res.status_code == 200
    restored = rest_res.json()
    assert restored["version"] == 3
    assert restored["title"] == "Systemd Service Restart"
    assert len(restored["steps"]) == 1

    # Missing revision returns 404
    assert client.post(f"/api/processes/{pid}/revisions/99/restore").status_code == 404


def test_cli_process_history_and_restore_without_daemon():
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        db_path = tmp.name

    try:
        env = os.environ.copy()
        env["AMBER_DB_PATH"] = db_path

        r_create = subprocess.run(
            [
                str(AMBER_CLI_BIN),
                "process",
                "create",
                "-t",
                "CLI Revision Test",
                "-o",
                "Verify CLI history and restore",
                "-s",
                "Run echo::echo v1",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        pid = r_create.stdout.split("id: ")[1].split(")")[0].strip()

        # Mutate via Python core directly against the same temp DB to create v2
        subprocess.run(
            [
                str(REPO_ROOT / ".venv" / "bin" / "python3"),
                "-c",
                f"from backend.core.processes import update_process; "
                f"update_process('{pid}', title='CLI Revision Test v2', change_note='Renamed in v2')",
            ],
            env=env,
            cwd=str(REPO_ROOT),
            check=True,
        )

        # CLI history
        r_hist = subprocess.run(
            [str(AMBER_CLI_BIN), "process", "history", pid],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "v2 [current]" in r_hist.stdout
        assert "v1" in r_hist.stdout
        assert "Renamed in v2" in r_hist.stdout

        # CLI restore v1 -> v3
        r_rest = subprocess.run(
            [str(AMBER_CLI_BIN), "process", "restore", pid, "1"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "[OK] Restored process 'CLI Revision Test' from v1 -> now v3" in r_rest.stdout
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_clear_optional_fields_and_export_v2_preserves_revisions():
    from backend.core.processes import get_process, remove_process
    from backend.core.portability import export_vault_data, import_vault_data
    from backend.core.models import ImportRequest

    proc = create_process(
        title="Clearable Fields Process",
        objective="Verify clearing optional metadata and exporting revisions",
        description="Initial description",
        environment="Ubuntu 24.04",
        category="ops",
        tags="alpha,beta",
        prerequisites=["sudo access"],
        warnings=["Be careful"],
        steps=[ProcessStepInput(instruction="Step one", command="echo 1")],
    )
    pid = proc["id"]

    # Clear optional fields explicitly using "" and []
    cleared = update_process(
        process_id=pid,
        description="",
        environment="",
        category="",
        tags="",
        prerequisites=[],
        warnings=[],
        change_note="Cleared optional fields",
    )
    assert cleared["version"] == 2
    assert cleared["description"] is None
    assert cleared["environment"] is None
    assert cleared["category"] is None
    assert cleared["tags"] is None
    assert cleared["prerequisites"] == []
    assert cleared["warnings"] == []

    # Export v2 -> Delete -> Re-import v2 -> Verify both v1 and v2 revisions survived!
    backup = export_vault_data(version=2)
    assert remove_process(pid) is True
    assert get_process(pid) is None

    import_vault_data(ImportRequest(**backup))
    revs = list_process_revisions(pid)
    assert [r["version"] for r in revs] == [2, 1]
    assert revs[0]["change_note"] == "Cleared optional fields"
    assert revs[1]["snapshot"]["environment"] == "Ubuntu 24.04"

    remove_process(pid)
