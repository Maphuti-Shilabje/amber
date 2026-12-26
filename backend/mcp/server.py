#!/usr/bin/env python3
"""
Amber STDIO MCP Server (amber-mcp)

Zero-dependency JSON-RPC 2.0 Model Context Protocol adapter over local STDIO.
Calls backend.core.* directly against SQLite WAL with no permanent background daemon
required and zero eager ONNX/FastEmbed imports on startup.
"""

import json
import logging
import os
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from pydantic import ValidationError

from backend.config import HOST, PORT
from backend.db import init_db, get_item_chunks
from backend.core.models import (
    KnowledgeInput,
    ProcessCreateInput,
    ProcessStepInput,
    ProcessSourceInput,
)
from backend.core.knowledge import save_knowledge, get_knowledge
from backend.core.processes import (
    create_process,
    append_to_process,
    get_process,
    list_processes,
    list_process_revisions,
    restore_process_revision,
)
from backend.core.retrieval import search_vault
from backend.core.documents import ingest_document

# MCP STDIO requires stdout to carry ONLY JSON-RPC messages; log exclusively to stderr.
logging.basicConfig(
    stream=sys.stderr,
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("amber.mcp")

SERVER_NAME = "amber-mcp"
SERVER_VERSION = "0.2.0"
DEFAULT_PROTOCOL_VERSION = "2024-11-05"

STEP_ITEM_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Optional short step heading"},
        "instruction": {"type": "string", "description": "Required human-readable step instruction"},
        "command": {"type": "string", "description": "Optional exact copyable command or code snippet"},
        "expected_result": {"type": "string", "description": "Optional output or state indicating success"},
        "warning": {"type": "string", "description": "Optional safety warning for this step"},
        "validation": {"type": "string", "description": "Optional check to verify the step succeeded"},
        "recovery": {"type": "string", "description": "Optional rollback or troubleshooting guidance"},
    },
    "required": ["instruction"],
}

SOURCE_ITEM_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "item_id": {"type": "string", "description": "Existing knowledge item ID"},
        "relationship": {
            "type": "string",
            "description": "derived_from | reference | troubleshooting",
            "default": "derived_from",
        },
        "excerpt": {"type": "string", "description": "Optional relevant quote or note from the source"},
    },
    "required": ["item_id"],
}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "save_knowledge",
        "description": (
            "Save original knowledge (command, code snippet, bookmark URL, highlight, AI conversation, "
            "or note) into Amber's local SQLite vault. Type and title are auto-inferred if omitted."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string", "description": "Required command, snippet, URL, quote, or text"},
                "title": {"type": "string", "description": "Optional title (auto-derived if omitted)"},
                "type": {
                    "type": "string",
                    "description": "Optional type: command | snippet | bookmark | highlight | ai_chat | note | document | conversation",
                },
                "source_url": {"type": "string", "description": "Optional original source URL"},
                "context": {"type": "string", "description": "Optional environment/OS/directory context"},
                "notes": {"type": "string", "description": "Optional explanation or caveats"},
                "tags": {"type": "string", "description": "Optional comma-separated tags"},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "create_process",
        "description": (
            "Create a reusable, structured technical process in Amber with ordered steps, commands, "
            "optional prerequisites/warnings, and links back to original knowledge sources."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Clear process title"},
                "objective": {"type": "string", "description": "Specific technical objective this process accomplishes"},
                "steps": {
                    "type": "array",
                    "items": STEP_ITEM_SCHEMA,
                    "minItems": 1,
                    "description": "Ordered list of process steps",
                },
                "description": {"type": "string", "description": "Optional overview or summary"},
                "prerequisites": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of prerequisites",
                },
                "environment": {"type": "string", "description": "Optional environment requirements (e.g. Ubuntu 24.04)"},
                "warnings": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional global warnings",
                },
                "tags": {"type": "string", "description": "Optional comma-separated tags"},
                "category": {"type": "string", "description": "Optional lightweight category"},
                "source_item_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of existing knowledge item IDs to link as sources",
                },
                "sources": {
                    "type": "array",
                    "items": SOURCE_ITEM_SCHEMA,
                    "description": "Optional structured source links with relationship and excerpt",
                },
            },
            "required": ["title", "objective", "steps"],
        },
    },
    {
        "name": "append_to_process",
        "description": "Append additional steps, warnings, or source links to an existing Amber process.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "process_id": {"type": "string", "description": "Existing process ID"},
                "steps": {
                    "type": "array",
                    "items": STEP_ITEM_SCHEMA,
                    "description": "Additional steps to append in order",
                },
                "warnings": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Additional global warnings to append",
                },
                "source_item_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Additional knowledge item IDs to link as sources",
                },
                "sources": {
                    "type": "array",
                    "items": SOURCE_ITEM_SCHEMA,
                    "description": "Additional structured source links",
                },
            },
            "required": ["process_id"],
        },
    },
    {
        "name": "search_knowledge",
        "description": (
            "Search Amber's local vault across structured processes, original knowledge items, or both. "
            "Supports natural-language hybrid search and zero-overhead lexical FTS5 search."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query or natural language question"},
                "scope": {
                    "type": "string",
                    "enum": ["all", "processes", "knowledge"],
                    "default": "all",
                    "description": "Whether to search all records, processes only, or knowledge items only",
                },
                "type": {"type": "string", "description": "Optional filter for knowledge item type"},
                "category": {"type": "string", "description": "Optional filter for process category"},
                "limit": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
                "mode": {
                    "type": "string",
                    "enum": ["hybrid", "lexical"],
                    "default": "hybrid",
                    "description": "hybrid (BM25 + vector RRF) or lexical (instant FTS5 BM25 only)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_process",
        "description": "Retrieve a complete Amber process by ID, including ordered steps and linked sources.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "process_id": {"type": "string", "description": "Process ID"},
                "include_sources": {"type": "boolean", "default": True},
            },
            "required": ["process_id"],
        },
    },
    {
        "name": "list_processes",
        "description": "List available structured processes in Amber, optionally filtered by category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 20, "minimum": 1, "maximum": 100},
                "offset": {"type": "integer", "default": 0, "minimum": 0},
                "category": {"type": "string", "description": "Optional category filter"},
            },
        },
    },
    {
        "name": "import_document",
        "description": (
            "Import a local technical document (.md, .txt, .pdf) into Amber, preserving the original file "
            "and indexing it into searchable chunks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Absolute or relative local path to the document"},
                "title": {"type": "string", "description": "Optional document title override"},
                "tags": {"type": "string", "description": "Optional comma-separated tags"},
                "notes": {"type": "string", "description": "Optional notes about the document"},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "get_knowledge",
        "description": (
            "Retrieve a complete knowledge item by ID, including full offline raw_content "
            "and optionally extracted chunks for imported documents."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "item_id": {"type": "string", "description": "Knowledge item ID"},
                "include_chunks": {
                    "type": "boolean",
                    "default": False,
                    "description": "Include ordered document chunks if available",
                },
            },
            "required": ["item_id"],
        },
    },
    {
        "name": "list_process_revisions",
        "description": "List saved revision snapshots (version history) for a structured process.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "process_id": {"type": "string", "description": "Process ID"},
            },
            "required": ["process_id"],
        },
    },
    {
        "name": "restore_process_revision",
        "description": "Restore a process to a prior revision as a new version (non-destructive history).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "process_id": {"type": "string", "description": "Process ID"},
                "version": {"type": "integer", "minimum": 1, "description": "Revision version number to restore"},
            },
            "required": ["process_id", "version"],
        },
    },
]


def _try_daemon_search(
    query: str,
    scope: str,
    item_type: Optional[str],
    category: Optional[str],
    limit: int,
    mode: str,
) -> Optional[Dict[str, Any]]:
    """
    Opportunistically delegates hybrid search to a running local Amber HTTP daemon
    so MCP doesn't load a duplicate ONNX model into memory. Returns None if daemon
    is not running or if AMBER_MCP_NO_DAEMON=1 is set.
    """
    if os.environ.get("AMBER_MCP_NO_DAEMON") == "1":
        return None
    if mode == "lexical":
        return None

    host = os.environ.get("AMBER_HOST", HOST)
    port = os.environ.get("AMBER_PORT", str(PORT))
    params: Dict[str, Any] = {
        "q": query,
        "scope": scope,
        "limit": limit,
        "mode": mode,
    }
    if item_type:
        params["type"] = item_type
    if category:
        params["category"] = category

    url = f"http://{host}:{port}/api/search?{urllib.parse.urlencode(params)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "amber-mcp"})
        with urllib.request.urlopen(req, timeout=0.4) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    return None


def dispatch_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Executes an Amber MCP tool and returns the structured result dict."""
    args = arguments or {}

    if name == "save_knowledge":
        req = KnowledgeInput(**args)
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
        return {"status": "ok", **saved}

    if name == "create_process":
        req = ProcessCreateInput(**args)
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
        return {
            "status": "ok",
            "id": proc["id"],
            "title": proc["title"],
            "version": proc["version"],
            "step_count": len(proc.get("steps", [])),
            "linked_sources": len(proc.get("sources", [])),
        }

    if name == "append_to_process":
        process_id = args.get("process_id")
        if not process_id or not isinstance(process_id, str):
            raise ValueError("process_id is required")
        steps_raw = args.get("steps")
        steps = [ProcessStepInput(**s) for s in steps_raw] if steps_raw else None
        sources_raw = args.get("sources")
        sources = [ProcessSourceInput(**s) for s in sources_raw] if sources_raw else None

        updated = append_to_process(
            process_id=process_id,
            steps=steps,
            warnings=args.get("warnings"),
            source_item_ids=args.get("source_item_ids"),
            sources=sources,
        )
        if not updated:
            raise ValueError(f"Process not found: {process_id}")
        return {
            "status": "ok",
            "id": updated["id"],
            "version": updated["version"],
            "step_count": len(updated.get("steps", [])),
            "linked_sources": len(updated.get("sources", [])),
        }

    if name == "search_knowledge":
        query = (args.get("query") or "").strip()
        if not query:
            raise ValueError("query must not be empty")
        scope = args.get("scope", "all")
        if scope not in ("all", "processes", "knowledge"):
            raise ValueError("scope must be one of: all, processes, knowledge")
        limit = max(1, min(int(args.get("limit", 10)), 50))
        default_mode = "lexical" if os.environ.get("AMBER_DISABLE_EMBEDDINGS") == "1" else "hybrid"
        mode = args.get("mode", default_mode)
        if mode not in ("hybrid", "lexical"):
            raise ValueError("mode must be one of: hybrid, lexical")

        item_type = args.get("type")
        category = args.get("category")

        daemon_res = _try_daemon_search(
            query=query,
            scope=scope,
            item_type=item_type,
            category=category,
            limit=limit,
            mode=mode,
        )
        if daemon_res is not None:
            return daemon_res

        return search_vault(
            query=query,
            scope=scope,
            item_type=item_type,
            category=category,
            limit=limit,
            mode=mode,
        )

    if name == "get_process":
        process_id = args.get("process_id")
        if not process_id or not isinstance(process_id, str):
            raise ValueError("process_id is required")
        include_sources = bool(args.get("include_sources", True))
        proc = get_process(process_id, include_sources=include_sources)
        if not proc:
            raise ValueError(f"Process not found: {process_id}")
        return proc

    if name == "list_processes":
        limit = max(1, min(int(args.get("limit", 20)), 100))
        offset = max(0, int(args.get("offset", 0)))
        category = args.get("category")
        procs = list_processes(limit=limit, offset=offset, category=category)
        return {"count": len(procs), "processes": procs}

    if name == "import_document":
        file_path = (args.get("file_path") or "").strip()
        if not file_path:
            raise ValueError("file_path is required")
        doc = ingest_document(
            file_path=file_path,
            title=args.get("title"),
            tags=args.get("tags"),
            notes=args.get("notes"),
        )
        return {"status": "ok", **doc}

    if name == "get_knowledge":
        item_id = (args.get("item_id") or "").strip()
        if not item_id:
            raise ValueError("item_id is required")
        item = get_knowledge(item_id)
        if not item:
            raise ValueError(f"Knowledge item not found: {item_id}")
        result = dict(item)
        if bool(args.get("include_chunks", False)):
            result["chunks"] = get_item_chunks(item_id)
        return result

    if name == "list_process_revisions":
        process_id = (args.get("process_id") or "").strip()
        if not process_id:
            raise ValueError("process_id is required")
        proc = get_process(process_id, include_sources=False)
        if not proc:
            raise ValueError(f"Process not found: {process_id}")
        revs = list_process_revisions(process_id)
        return {"process_id": process_id, "count": len(revs), "revisions": revs}

    if name == "restore_process_revision":
        process_id = (args.get("process_id") or "").strip()
        if not process_id:
            raise ValueError("process_id is required")
        version = args.get("version")
        if version is None:
            raise ValueError("version is required")
        proc = get_process(process_id, include_sources=False)
        if not proc:
            raise ValueError(f"Process not found: {process_id}")
        restored = restore_process_revision(process_id, int(version))
        if not restored:
            raise ValueError(f"Revision v{version} not found for process {process_id}")
        return {
            "status": "ok",
            "id": restored["id"],
            "title": restored["title"],
            "version": restored["version"],
            "step_count": len(restored.get("steps", [])),
        }

    raise KeyError(f"Unknown tool: {name}")


def handle_jsonrpc_message(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Handles a single JSON-RPC 2.0 request or notification and returns a response dict (or None)."""
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id and expect no response
    if msg_id is None:
        return None

    if method == "initialize":
        client_version = params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": client_version,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        try:
            result = dispatch_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                    "isError": False,
                },
            }
        except KeyError as e:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": str(e)},
            }
        except (ValueError, ValidationError) as e:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Validation error: {e}"}],
                    "isError": True,
                },
            }
        except Exception as e:
            logger.exception(f"Unexpected error executing tool {tool_name}")
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Internal error: {e}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    init_db()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {e}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        response = handle_jsonrpc_message(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
