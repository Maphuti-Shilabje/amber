import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
AMBER_MCP_BIN = REPO_ROOT / "cli" / "amber-mcp"
AMBER_CLI_BIN = REPO_ROOT / "cli" / "amber"


def _send_rpc_session(messages, env):
    payload = "\n".join(json.dumps(m) for m in messages) + "\n"
    proc = subprocess.run(
        [str(AMBER_MCP_BIN)],
        input=payload,
        text=True,
        capture_output=True,
        env=env,
        timeout=15,
        check=True,
    )
    responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    return responses


def test_mcp_stdio_end_to_end():
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        db_path = tmp.name

    try:
        env = os.environ.copy()
        env["AMBER_DB_PATH"] = db_path
        env["AMBER_MCP_NO_DAEMON"] = "1"
        env["AMBER_DISABLE_EMBEDDINGS"] = "1"

        # 1. Initialize, ping, list tools, save_knowledge
        res1 = _send_rpc_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05", "clientInfo": {"name": "pytest"}},
                },
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "ping"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "save_knowledge",
                        "arguments": {
                            "payload": "pg_dump -Fc mydb > backup.dump",
                            "title": "Postgres custom backup command",
                            "tags": "postgres,backup",
                        },
                    },
                },
            ],
            env,
        )

        # Notification produces no response -> 4 responses total
        assert len(res1) == 4
        assert res1[0]["result"]["serverInfo"]["name"] == "amber-mcp"
        assert res1[1]["result"] == {}
        tool_names = {t["name"] for t in res1[2]["result"]["tools"]}
        assert tool_names == {
            "save_knowledge",
            "create_process",
            "append_to_process",
            "search_knowledge",
            "get_process",
            "list_processes",
            "import_document",
        }

        saved_item = json.loads(res1[3]["result"]["content"][0]["text"])
        assert res1[3]["result"]["isError"] is False
        assert saved_item["status"] == "ok"
        assert saved_item["type"] == "command"
        src_id = saved_item["id"]

        # 2. create_process -> append_to_process -> get_process -> list_processes -> search_knowledge
        res2 = _send_rpc_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "create_process",
                        "arguments": {
                            "title": "PostgreSQL Nightly Backup Procedure",
                            "objective": "Create and verify a compressed PostgreSQL database backup",
                            "environment": "PostgreSQL 16, Ubuntu 24.04",
                            "category": "databases",
                            "steps": [
                                {
                                    "title": "Dump database",
                                    "instruction": "Run pg_dump in custom compressed format.",
                                    "command": "pg_dump -Fc mydb > backup.dump",
                                }
                            ],
                            "source_item_ids": [src_id],
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "list_processes",
                        "arguments": {"category": "databases"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 12,
                    "method": "tools/call",
                    "params": {
                        "name": "search_knowledge",
                        "arguments": {"query": "pg_dump", "scope": "all", "mode": "lexical"},
                    },
                },
            ],
            env,
        )

        created = json.loads(res2[0]["result"]["content"][0]["text"])
        assert created["status"] == "ok"
        assert created["step_count"] == 1
        assert created["linked_sources"] == 1
        pid = created["id"]

        listed = json.loads(res2[1]["result"]["content"][0]["text"])
        assert listed["count"] == 1
        assert listed["processes"][0]["id"] == pid

        searched = json.loads(res2[2]["result"]["content"][0]["text"])
        assert searched["total_hits"] >= 2
        kinds = {r["record_kind"] for r in searched["results"]}
        assert kinds == {"knowledge", "process"}

        # 3. append_to_process, get_process, and validation error handling
        res3 = _send_rpc_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 20,
                    "method": "tools/call",
                    "params": {
                        "name": "append_to_process",
                        "arguments": {
                            "process_id": pid,
                            "steps": [
                                {
                                    "title": "Verify dump archive",
                                    "instruction": "List archive TOC to confirm dump integrity.",
                                    "command": "pg_restore --list backup.dump | head",
                                }
                            ],
                            "warnings": ["Store backups off-host before truncating WAL"],
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 21,
                    "method": "tools/call",
                    "params": {
                        "name": "get_process",
                        "arguments": {"process_id": pid, "include_sources": True},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 22,
                    "method": "tools/call",
                    "params": {
                        "name": "create_process",
                        "arguments": {
                            "title": "Bad source test",
                            "objective": "Should fail cleanly",
                            "steps": [{"instruction": "Step 1"}],
                            "source_item_ids": ["does-not-exist"],
                        },
                    },
                },
            ],
            env,
        )

        appended = json.loads(res3[0]["result"]["content"][0]["text"])
        assert appended["version"] == 2
        assert appended["step_count"] == 2

        fetched = json.loads(res3[1]["result"]["content"][0]["text"])
        assert len(fetched["steps"]) == 2
        assert len(fetched["sources"]) == 1
        assert fetched["sources"][0]["item_id"] == src_id

        assert res3[2]["result"]["isError"] is True
        assert "Unknown source knowledge" in res3[2]["result"]["content"][0]["text"]
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_mcp_zero_eager_fastembed_import():
    """Verifies that starting MCP and running lexical tools never imports fastembed/ONNX."""
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        db_path = tmp.name

    try:
        env = os.environ.copy()
        env["AMBER_DB_PATH"] = db_path
        env["AMBER_MCP_NO_DAEMON"] = "1"
        env["AMBER_DISABLE_EMBEDDINGS"] = "1"
        env["PYTHONPATH"] = str(REPO_ROOT)

        code = (
            "import sys; "
            "from backend.db import init_db; init_db(); "
            "from backend.mcp.server import dispatch_tool; "
            "dispatch_tool('save_knowledge', {'payload': 'ls -la'}); "
            "dispatch_tool('search_knowledge', {'query': 'ls', 'mode': 'lexical'}); "
            "assert 'fastembed' not in sys.modules, 'fastembed should not be eagerly imported'"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert proc.returncode == 0
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_cli_process_subcommands_without_daemon():
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        db_path = tmp.name

    try:
        env = os.environ.copy()
        env["AMBER_DB_PATH"] = db_path

        # Create process via CLI
        r_create = subprocess.run(
            [
                str(AMBER_CLI_BIN),
                "process",
                "create",
                "-t",
                "Check Open Ports",
                "-o",
                "List listening TCP/UDP ports on Linux",
                "-c",
                "networking",
                "-s",
                "List listening sockets with process names::sudo ss -tulpn",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "[OK] Created process 'Check Open Ports'" in r_create.stdout
        pid = r_create.stdout.split("id: ")[1].split(")")[0].strip()

        # List processes
        r_list = subprocess.run(
            [str(AMBER_CLI_BIN), "process", "list", "-c", "networking"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "Check Open Ports" in r_list.stdout

        # Get process
        r_get = subprocess.run(
            [str(AMBER_CLI_BIN), "process", "get", pid],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "sudo ss -tulpn" in r_get.stdout

        # Delete process
        r_del = subprocess.run(
            [str(AMBER_CLI_BIN), "process", "delete", pid, "-y"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "[OK] Deleted process" in r_del.stdout
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)
