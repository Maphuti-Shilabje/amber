#!/usr/bin/env python3
# Amber - Unified CLI

import sys
import os
import argparse
import urllib.request
import urllib.parse
import json
import subprocess
import shutil
import webbrowser
from pathlib import Path
from datetime import datetime

from backend.config import HOST, PORT

def get_base_url() -> str:
    h = os.environ.get("AMBER_HOST", HOST)
    p = os.environ.get("AMBER_PORT", str(PORT))
    return f"http://{h}:{p}"

def copy_to_clipboard(text: str) -> bool:
    if shutil.which("wl-copy"):
        try:
            p = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE)
            p.communicate(text.encode("utf-8"))
            return p.returncode == 0
        except Exception:
            pass
    if shutil.which("xclip"):
        try:
            p = subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE)
            p.communicate(text.encode("utf-8"))
            return p.returncode == 0
        except Exception:
            pass
    if shutil.which("pbcopy"):
        try:
            p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
            p.communicate(text.encode("utf-8"))
            return p.returncode == 0
        except Exception:
            pass
    print("Clipboard utility (wl-copy, xclip, pbcopy) not found.", file=sys.stderr)
    return False

def touch_item(base_url: str, item_id: str, is_process: bool = False):
    try:
        endpoint = f"{base_url}/api/processes/{item_id}/touch" if is_process else f"{base_url}/api/items/{item_id}/touch"
        req = urllib.request.Request(endpoint, method="POST")
        urllib.request.urlopen(req, timeout=1.0)
    except Exception:
        pass

def handle_save(args):
    base_url = get_base_url()
    positional = " ".join(args.text).strip() if getattr(args, "text", None) else ""
    payload = args.payload or args.cmd or args.url or args.quote or positional or ""
    
    # Read from stdin if no payload given and stdin is piped
    if not payload and not sys.stdin.isatty():
        payload = sys.stdin.read().strip()
    
    item_type = args.type
    if args.cmd:
        item_type = "command"
    elif args.url:
        item_type = "bookmark"
    elif args.quote:
        item_type = "highlight"

    source_url = args.url if item_type == "bookmark" else args.source_url
    title = args.title.strip() if args.title else None
    if not payload and title:
        payload = title
    if not payload:
        print("Error: Missing required payload or title.", file=sys.stderr)
        sys.exit(1)

    body = {
        "type": item_type,
        "title": title,
        "payload": payload,
        "source_url": source_url or None,
        "notes": args.notes or None,
        "tags": args.tags or None,
        "context": args.context or None,
        "auto_scrape": not args.no_scrape
    }

    try:
        req = urllib.request.Request(
            f"{base_url}/api/ingest",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=5.0) as res:
            data = json.loads(res.read().decode())
            item_id = data.get("id", "")
            saved_type = data.get("type", item_type or "note")
            saved_title = data.get("title", title or payload[:50])
            print(f"[OK] Preserved [{saved_type}]: '{saved_title}' (id: {item_id})")
    except urllib.error.URLError:
        from backend.db import init_db
        from backend.core.knowledge import save_knowledge

        init_db()
        saved = save_knowledge(
            payload=payload,
            title=title,
            item_type=item_type,
            source_url=source_url or None,
            notes=args.notes or None,
            tags=args.tags or None,
            context=args.context or None,
        )
        print(f"[OK] Preserved [{saved['type']}]: '{saved['title']}' (id: {saved['id']}) [offline]")
    except Exception as e:
        print(f"Error saving item: {e}", file=sys.stderr)
        sys.exit(1)

def handle_list(args):
    base_url = get_base_url()
    params = f"limit={args.limit}&offset={args.offset}"
    if args.type:
        params += f"&type={urllib.parse.quote(args.type)}"
    url = f"{base_url}/api/items?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "amber-cli"})
        with urllib.request.urlopen(req, timeout=5.0) as res:
            data = json.loads(res.read().decode())
            items = data.get("items", [])
    except urllib.error.URLError:
        from backend.db import init_db
        from backend.core.knowledge import list_knowledge

        init_db()
        items = list_knowledge(limit=args.limit, offset=args.offset, item_type=args.type or None)
    except Exception as e:
        print(f"Error listing items: {e}", file=sys.stderr)
        sys.exit(1)

    if not items:
        print("No items found.")
        return

    BOLD = "\033[1m"
    DIM = "\033[2m"
    CYAN = "\033[36m"
    RESET = "\033[0m"

    print(f"{BOLD}{'ID':<12} {'TYPE':<11} {'TITLE':<45} {'USED':<6} {'DATE'}{RESET}")
    print("-" * 85)
    for it in items:
        short_id = it.get("id", "")[:10]
        itype = it.get("type", "")[:10]
        title = it.get("title", "")
        if len(title) > 43:
            title = title[:40] + "..."
        used = f"{it.get('use_count', 0)}x"
        c_at = it.get("created_at")
        date_str = datetime.fromtimestamp(c_at / 1000).strftime("%Y-%m-%d") if c_at else "unknown"
        print(f"{CYAN}{short_id:<12}{RESET} {itype:<11} {title:<45} {used:<6} {DIM}{date_str}{RESET}")

def handle_get(args):
    base_url = get_base_url()
    url = f"{base_url}/api/items/{urllib.parse.quote(args.id)}"
    offline_mode = False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "amber-cli"})
        with urllib.request.urlopen(req, timeout=5.0) as res:
            item = json.loads(res.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"Error: Item '{args.id}' not found.", file=sys.stderr)
            sys.exit(1)
        print(f"HTTP Error: {e.code}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError:
        from backend.db import init_db
        from backend.core.knowledge import get_knowledge

        init_db()
        item = get_knowledge(args.id)
        if not item:
            print(f"Error: Item '{args.id}' not found.", file=sys.stderr)
            sys.exit(1)
        offline_mode = True
    except Exception as e:
        print(f"Error getting item: {e}", file=sys.stderr)
        sys.exit(1)

    BOLD = "\033[1m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    DIM = "\033[2m"
    RESET = "\033[0m"

    c_at = item.get("created_at")
    created_str = datetime.fromtimestamp(c_at / 1000).strftime("%Y-%m-%d %H:%M:%S") if c_at else "unknown"
    l_used = item.get("last_used_at")
    last_str = datetime.fromtimestamp(l_used / 1000).strftime("%Y-%m-%d %H:%M:%S") if l_used else "never"

    print(f"{BOLD}{CYAN}ID:{RESET}        {item.get('id')}")
    print(f"{BOLD}{CYAN}Type:{RESET}      {item.get('type')}")
    print(f"{BOLD}{CYAN}Title:{RESET}     {item.get('title')}")
    print(f"{BOLD}{CYAN}Payload:{RESET}\n{GREEN}{item.get('payload')}{RESET}")
    if item.get("notes"):
        print(f"{BOLD}{CYAN}Notes:{RESET}     {item.get('notes')}")
    if item.get("tags"):
        print(f"{BOLD}{CYAN}Tags:{RESET}      {item.get('tags')}")
    if item.get("context"):
        print(f"{BOLD}{CYAN}Context:{RESET}   {item.get('context')}")
    if item.get("source_url"):
        print(f"{BOLD}{CYAN}URL:{RESET}       {item.get('source_url')}")
    print(f"{BOLD}{CYAN}Usage:{RESET}     {item.get('use_count', 0)} times (last: {last_str})")
    print(f"{BOLD}{CYAN}Created:{RESET}   {created_str}")

    if args.copy:
        copy_to_clipboard(item.get("payload", ""))
        if offline_mode:
            from backend.core.knowledge import touch_knowledge
            touch_knowledge(item.get("id"))
        else:
            touch_item(base_url, item.get("id"))
        print(f"\n{DIM}[Payload copied to clipboard]{RESET}")

def handle_delete(args):
    base_url = get_base_url()
    get_url = f"{base_url}/api/items/{urllib.parse.quote(args.id)}"
    offline_mode = False
    try:
        req = urllib.request.Request(get_url, headers={"User-Agent": "amber-cli"})
        with urllib.request.urlopen(req, timeout=5.0) as res:
            item = json.loads(res.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"Error: Item '{args.id}' not found.", file=sys.stderr)
            sys.exit(1)
        print(f"HTTP Error: {e.code}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError:
        from backend.db import init_db
        from backend.core.knowledge import get_knowledge

        init_db()
        item = get_knowledge(args.id)
        if not item:
            print(f"Error: Item '{args.id}' not found.", file=sys.stderr)
            sys.exit(1)
        offline_mode = True

    title = item.get("title", args.id)
    itype = item.get("type", "item")

    if not args.yes:
        try:
            confirm = input(f"Delete [{itype}] '{title}'? [y/N]: ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            print("\nCancelled.")
            return
        if confirm not in ("y", "yes"):
            print("Cancelled.")
            return

    if offline_mode:
        from backend.core.knowledge import delete_knowledge
        if delete_knowledge(args.id):
            print(f"[OK] Deleted [{itype}] '{title}' ({args.id}) [offline]")
        else:
            print(f"Error deleting item '{args.id}'.", file=sys.stderr)
            sys.exit(1)
        return

    del_url = f"{base_url}/api/items/{urllib.parse.quote(args.id)}"
    try:
        req = urllib.request.Request(del_url, method="DELETE", headers={"User-Agent": "amber-cli"})
        with urllib.request.urlopen(req, timeout=5.0) as res:
            pass
        print(f"[OK] Deleted [{itype}] '{title}' ({args.id})")
    except Exception as e:
        print(f"Error deleting item: {e}", file=sys.stderr)
        sys.exit(1)

def handle_export(args):
    base_url = get_base_url()
    url = f"{base_url}/api/export"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "amber-cli"})
        with urllib.request.urlopen(req, timeout=10.0) as res:
            parsed = json.loads(res.read().decode())
    except urllib.error.URLError:
        from backend.db import init_db
        from backend.core.portability import export_vault_data

        init_db()
        parsed = export_vault_data(version=2)
    except Exception as e:
        print(f"Error exporting vault: {e}", file=sys.stderr)
        sys.exit(1)

    formatted = json.dumps(parsed, indent=2)

    if args.output:
        out_path = Path(args.output).resolve()
        out_path.write_text(formatted, encoding="utf-8")
        total_items = parsed.get("total_items", len(parsed.get("items", [])))
        total_procs = parsed.get("total_processes", len(parsed.get("processes", [])))
        print(f"[OK] Exported {total_items} items and {total_procs} processes to {out_path}")
    else:
        print(formatted)

def handle_import(args):
    base_url = get_base_url()
    try:
        if args.file == "-":
            content = sys.stdin.read()
        else:
            in_path = Path(args.file).resolve()
            if not in_path.exists():
                print(f"Error: File '{args.file}' not found.", file=sys.stderr)
                sys.exit(1)
            content = in_path.read_text(encoding="utf-8")
        
        payload = json.loads(content)
        if isinstance(payload, list):
            payload = {"version": 1, "items": payload}
        elif "items" not in payload and "processes" not in payload:
            print("Error: JSON format must contain an 'items' or 'processes' array (or be a list of items).", file=sys.stderr)
            sys.exit(1)

        try:
            req = urllib.request.Request(
                f"{base_url}/api/import",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "amber-cli"}
            )
            with urllib.request.urlopen(req, timeout=30.0) as res:
                res_data = json.loads(res.read().decode())
                imported_count = res_data.get("imported", 0)
                print(f"[OK] {res_data.get('message', f'Successfully imported {imported_count} items.')}")
        except urllib.error.URLError:
            from backend.db import init_db
            from backend.core.models import ImportRequest
            from backend.core.portability import import_vault_data

            init_db()
            imp_items, imp_procs = import_vault_data(ImportRequest(**payload))
            print(f"[OK] Imported {len(imp_items)} items and {len(imp_procs)} processes [offline]")
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON file: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error importing vault: {e}", file=sys.stderr)
        sys.exit(1)

def handle_interactive(query: str, item_type: str = ""):
    if not shutil.which("fzf"):
        print("Error: fzf is not installed. Install it with: sudo apt install fzf", file=sys.stderr)
        sys.exit(1)

    base_url = get_base_url()
    
    # Locate fzf backend helper
    cli_dir = Path(__file__).resolve().parent.parent / "cli"
    helper_script = cli_dir / "_fzf_backend.py"
    if not helper_script.exists():
        # Fallback to python module execution
        helper_cmd = f"python3 -m backend.cli _fzf_fetch"
    else:
        helper_cmd = str(helper_script)

    env = os.environ.copy()
    h = os.environ.get("AMBER_HOST", HOST)
    p = os.environ.get("AMBER_PORT", str(PORT))
    env["AMBER_HOST"] = h
    env["AMBER_PORT"] = p
    
    # Ensure package root is always in PYTHONPATH regardless of cwd
    pkg_root = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = pkg_root + (":" + env["PYTHONPATH"] if "PYTHONPATH" in env else "")

    # Fetch initial list
    initial_items = fetch_fzf_items(query, item_type)
    if not initial_items and not query:
        print("No items in memory found.", file=sys.stderr)
        sys.exit(0)

    py_exe = sys.executable
    fzf_args = [
        "fzf",
        "--query", query,
        "--disabled",
        "--bind", f'change:reload("{py_exe}" -m backend.cli _fzf_fetch {{q}} "{item_type}")',
        "--delimiter", "\t",
        "--with-nth", "1,2",
        "--preview", f'echo {{}} | cut -f4 | xargs -I@ curl -s "{base_url}/api/items/@" | jq -r \'"Title: " + .title + "\nType: " + .type + "\nContext: " + (.context // "none") + "\nTags: " + (.tags // "none") + "\n\n--- PAYLOAD ---\n" + .payload + "\n\n--- NOTES ---\n" + (.notes // "")\'',
        "--preview-window", "right:55%:wrap",
        "--bind", "ctrl-y:execute(echo {} | cut -f5 | wl-copy || echo {} | cut -f5 | xclip -selection clipboard)+abort",
        "--header", "Enter: Copy Payload | Ctrl-Y: Quick Copy | Esc: Cancel"
    ]

    try:
        proc = subprocess.Popen(
            fzf_args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env=env
        )
        stdout, _ = proc.communicate(input=initial_items)
        selection = stdout.strip()
        if selection:
            parts = selection.split("\t")
            if len(parts) >= 5:
                title = parts[0]
                item_id = parts[3]
                payload = parts[4]
                copy_to_clipboard(payload)
                touch_item(base_url, item_id)
                print(f"[COPIED] {title}")
                print(payload)
    except Exception as e:
        print(f"Interactive mode error: {e}", file=sys.stderr)

def fetch_fzf_items(query: str, item_type: str = "") -> str:
    base_url = get_base_url()
    lines = []
    try:
        if not query.strip():
            if item_type == "process":
                url = f"{base_url}/api/processes?limit=150"
                req = urllib.request.Request(url, headers={"User-Agent": "amber-cli/fzf"})
                with urllib.request.urlopen(req, timeout=2.0) as res:
                    data = json.loads(res.read().decode())
                    for proc in data.get("processes", []):
                        title = f"[process] {proc.get('title', '')}"
                        snippet = (proc.get("objective") or "").replace("\n", " ")[:80]
                        tags = proc.get("tags") or ""
                        raw_payload = (proc.get("objective") or "").replace("\t", "    ")
                        lines.append(f"{title}\t{snippet}\t{tags}\t{proc.get('id', '')}\t{raw_payload}")
            else:
                url = f"{base_url}/api/items?limit=150"
                if item_type:
                    url += f"&type={urllib.parse.quote(item_type)}"
                req = urllib.request.Request(url, headers={"User-Agent": "amber-cli/fzf"})
                with urllib.request.urlopen(req, timeout=2.0) as res:
                    data = json.loads(res.read().decode())
                    for item in data.get("items", []):
                        title = f"[{item.get('type', '')}] {item.get('title', '')}"
                        snippet = (item.get("payload") or "").replace("\n", " ")[:80]
                        tags = item.get("tags") or ""
                        raw_payload = (item.get("payload") or "").replace("\t", "    ")
                        lines.append(f"{title}\t{snippet}\t{tags}\t{item.get('id', '')}\t{raw_payload}")
        else:
            if item_type == "process":
                url = f"{base_url}/api/search?q={urllib.parse.quote(query)}&scope=processes&limit=100"
            elif not item_type:
                url = f"{base_url}/api/search?q={urllib.parse.quote(query)}&scope=all&limit=100"
            else:
                url = f"{base_url}/api/search?q={urllib.parse.quote(query)}&scope=knowledge&type={urllib.parse.quote(item_type)}&limit=100"
            req = urllib.request.Request(url, headers={"User-Agent": "amber-cli/fzf"})
            with urllib.request.urlopen(req, timeout=2.0) as res:
                data = json.loads(res.read().decode())
                for item in data.get("results", []):
                    is_proc = item.get("record_kind") == "process" or item.get("type") == "process"
                    title = f"[{'process' if is_proc else item.get('type', '')}] {item.get('title', '')}"
                    if is_proc:
                        first_cmd = ""
                        steps = item.get("steps") or []
                        if steps and steps[0].get("command"):
                            first_cmd = steps[0]["command"]
                        snippet = (item.get("objective") or "").replace("\n", " ")[:80]
                        raw_payload = (first_cmd or item.get("objective") or "").replace("\t", "    ")
                    else:
                        snippet = (item.get("payload") or "").replace("\n", " ")[:80]
                        raw_payload = (item.get("payload") or "").replace("\t", "    ")
                    tags = item.get("tags") or ""
                    lines.append(f"{title}\t{snippet}\t{tags}\t{item.get('id', '')}\t{raw_payload}")
    except Exception:
        pass
    return "\n".join(lines)

def handle_search(query: str, limit: int = 10, item_type: str = "", copy_first: bool = False, open_first: bool = False):
    base_url = get_base_url()
    if item_type == "process":
        scope = "processes"
        params = f"q={urllib.parse.quote(query)}&scope=processes&limit={limit}"
    elif not item_type:
        scope = "all"
        params = f"q={urllib.parse.quote(query)}&scope=all&limit={limit}"
    else:
        scope = "knowledge"
        params = f"q={urllib.parse.quote(query)}&scope=knowledge&type={urllib.parse.quote(item_type)}&limit={limit}"

    url = f"{base_url}/api/search?{params}"
    offline_mode = False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "amber-cli"})
        with urllib.request.urlopen(req, timeout=5.0) as res:
            data = json.loads(res.read().decode())
    except urllib.error.URLError:
        from backend.db import init_db
        from backend.core.retrieval import search_vault

        init_db()
        data = search_vault(
            query=query,
            scope=scope,
            item_type=None if scope != "knowledge" else item_type,
            limit=limit,
            mode="lexical",
        )
        offline_mode = True
    except Exception as e:
        print(f"Search error: {e}", file=sys.stderr)
        sys.exit(1)

    results = data.get("results", [])
    total_hits = data.get("total_hits", 0)
    elapsed_ms = data.get("elapsed_ms", 0)

    if total_hits == 0:
        print(f"No results found for '{query}' ({elapsed_ms}ms).")
        return

    if copy_first:
        top = results[0]
        is_proc = top.get("record_kind") == "process" or top.get("type") == "process"
        if is_proc:
            steps = top.get("steps") or []
            copy_text = (steps[0].get("command") if steps and steps[0].get("command") else None) or top.get("objective", "")
        else:
            copy_text = top.get("payload", "")
        copy_to_clipboard(copy_text)
        if offline_mode:
            if is_proc:
                from backend.core.processes import record_process_use
                record_process_use(top.get("id", ""))
            else:
                from backend.core.knowledge import touch_knowledge
                touch_knowledge(top.get("id", ""))
        else:
            touch_item(base_url, top.get("id", ""), is_process=is_proc)
        print(f"[COPIED TO CLIPBOARD] {top.get('title', '')}")
        print(copy_text)
        return

    if open_first:
        top = results[0]
        is_proc = top.get("record_kind") == "process" or top.get("type") == "process"
        if is_proc:
            print(f"[PROCESS] {top.get('title', '')} — view full steps with: amber process get {top.get('id', '')}")
            return
        target_url = top.get("source_url") or top.get("payload", "")
        if not offline_mode:
            touch_item(base_url, top.get("id", ""))
        print(f"[OPENING IN BROWSER] {top.get('title', '')} -> {target_url}")
        webbrowser.open(target_url)
        return

    # ANSI Formatting
    BOLD = "\033[1m"
    GREEN = "\033[32m"
    CYAN = "\033[36m"
    DIM = "\033[2m"
    RESET = "\033[0m"

    mode_tag = " [offline lexical]" if offline_mode else ""
    print(f"{BOLD}Results for:{RESET} '{query}' {DIM}({total_hits} hits in {elapsed_ms}ms{mode_tag}){RESET}\n")

    for idx, item in enumerate(results, start=1):
        item_id = item.get("id", "")
        is_proc = item.get("record_kind") == "process" or item.get("type") == "process"
        if is_proc:
            title = item.get("title", "")
            objective = item.get("objective", "")
            steps = item.get("steps") or []
            use_count = item.get("use_count", 0)
            print(f"{BOLD}{CYAN}[{idx}] [process] {title}{RESET} {DIM}(v{item.get('version', 1)}, {len(steps)} steps, used {use_count}x){RESET}")
            print(f"    Objective: {objective}")
            if steps and steps[0].get("command"):
                print(f"    {GREEN}$ {steps[0]['command']}{RESET}")
            print(f"    {DIM}ID: {item_id} | View: amber process get {item_id}{RESET}")
            print()
            continue

        item_type_val = item.get("type", "note")
        title = item.get("title", "")
        payload = item.get("payload", "")
        context = item.get("context")
        source_url = item.get("source_url")
        notes = item.get("notes")
        tags = item.get("tags")
        use_count = item.get("use_count", 0)

        print(f"{BOLD}{CYAN}[{idx}] [{item_type_val}] {title}{RESET} {DIM}(used {use_count}x){RESET}")
        print(f"    {GREEN}{payload}{RESET}")
        if notes:
            print(f"    {DIM}Notes: {notes}{RESET}")
        if context or tags:
            print(f"    {DIM}Context: {context or 'none'} | Tags: {tags or 'none'}{RESET}")
        if source_url:
            print(f"    {DIM}URL: {source_url}{RESET}")
        print()


# -----------------------------------------------------------------------------
# V2 Process & Reindex Handlers (Direct Core Access, Zero-Daemon Capable)
# -----------------------------------------------------------------------------

def handle_process_list(args):
    from backend.db import init_db
    from backend.core.processes import list_processes

    init_db()
    procs = list_processes(limit=args.limit, offset=args.offset, category=args.category or None)
    if not procs:
        print("No processes found in vault.")
        return

    BOLD = "\033[1m"
    CYAN = "\033[36m"
    DIM = "\033[2m"
    RESET = "\033[0m"

    for p in procs:
        cat = f" [{p['category']}]" if p.get("category") else ""
        steps_n = p.get("step_count", 0)
        sources_n = p.get("source_count", 0)
        print(f"{BOLD}{CYAN}{p['title']}{RESET}{DIM}{cat} (v{p.get('version', 1)}, {steps_n} steps, {sources_n} sources){RESET}")
        print(f"    {DIM}ID: {p['id']}{RESET}")
        print(f"    Objective: {p['objective']}")
        print()


def handle_process_get(args):
    from backend.db import init_db
    from backend.core.processes import get_process, record_process_use

    init_db()
    proc = get_process(args.id, include_sources=True)
    if not proc:
        print(f"Error: Process '{args.id}' not found.", file=sys.stderr)
        sys.exit(1)

    record_process_use(proc["id"])

    BOLD = "\033[1m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    DIM = "\033[2m"
    RESET = "\033[0m"

    print(f"{BOLD}{CYAN}{proc['title']}{RESET} {DIM}(v{proc.get('version', 1)} | id: {proc['id']}){RESET}")
    print(f"{BOLD}Objective:{RESET} {proc['objective']}")
    if proc.get("description"):
        print(f"{DIM}{proc['description']}{RESET}")
    if proc.get("environment"):
        print(f"{DIM}Environment: {proc['environment']}{RESET}")
    if proc.get("prerequisites"):
        print(f"\n{BOLD}Prerequisites:{RESET}")
        for pre in proc["prerequisites"]:
            print(f"  - {pre}")
    if proc.get("warnings"):
        print(f"\n{YELLOW}{BOLD}Warnings:{RESET}")
        for w in proc["warnings"]:
            print(f"  {YELLOW}! {w}{RESET}")

    print(f"\n{BOLD}Steps:{RESET}")
    for step in proc.get("steps", []):
        heading = f" — {step['title']}" if step.get("title") else ""
        print(f"  {BOLD}{step['step_order']}.{heading}{RESET}")
        print(f"     {step['instruction']}")
        if step.get("command"):
            print(f"     {GREEN}$ {step['command']}{RESET}")
        if step.get("expected_result"):
            print(f"     {DIM}Expected: {step['expected_result']}{RESET}")
        if step.get("validation"):
            print(f"     {DIM}Validate: {step['validation']}{RESET}")
        if step.get("warning"):
            print(f"     {YELLOW}Warning: {step['warning']}{RESET}")
        if step.get("recovery"):
            print(f"     {DIM}Recovery: {step['recovery']}{RESET}")

    sources = proc.get("sources") or []
    if sources:
        print(f"\n{BOLD}Linked Sources:{RESET}")
        for src in sources:
            url_part = f" ({src['source_url']})" if src.get("source_url") else ""
            print(f"  - [{src['type']}] {src['title']}{url_part} {DIM}(id: {src['item_id']}){RESET}")
    print()


def handle_process_create(args):
    from backend.db import init_db
    from backend.core.models import ProcessCreateInput, ProcessStepInput
    from backend.core.processes import create_process

    init_db()

    if args.from_json:
        try:
            raw = sys.stdin.read() if args.from_json == "-" else Path(args.from_json).read_text(encoding="utf-8")
            req = ProcessCreateInput(**json.loads(raw))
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
            print(f"[OK] Created process '{proc['title']}' ({len(proc['steps'])} steps, id: {proc['id']})")
            return
        except Exception as e:
            print(f"Error creating process from JSON: {e}", file=sys.stderr)
            sys.exit(1)

    if not args.title or not args.objective or not args.step:
        print("Error: --title, --objective, and at least one --step (or --from-json) are required.", file=sys.stderr)
        sys.exit(1)

    parsed_steps = []
    for raw_step in args.step:
        if "::" in raw_step:
            instruction, cmd = raw_step.split("::", 1)
            parsed_steps.append(ProcessStepInput(instruction=instruction.strip(), command=cmd.strip() or None))
        else:
            parsed_steps.append(ProcessStepInput(instruction=raw_step.strip()))

    try:
        proc = create_process(
            title=args.title,
            objective=args.objective,
            steps=parsed_steps,
            description=args.description,
            environment=args.environment,
            tags=args.tags,
            category=args.category,
            source_item_ids=args.source or None,
        )
        print(f"[OK] Created process '{proc['title']}' ({len(proc['steps'])} steps, id: {proc['id']})")
    except Exception as e:
        print(f"Error creating process: {e}", file=sys.stderr)
        sys.exit(1)


def handle_process_delete(args):
    from backend.db import init_db
    from backend.core.processes import get_process, remove_process

    init_db()
    proc = get_process(args.id, include_sources=False)
    if not proc:
        print(f"Error: Process '{args.id}' not found.", file=sys.stderr)
        sys.exit(1)

    if not args.yes:
        confirm = input(f"Delete process '{proc['title']}' ({args.id})? Linked sources are preserved. [y/N]: ").strip().lower()
        if confirm not in ("y", "yes"):
            print("Cancelled.")
            return

    if remove_process(args.id):
        print(f"[OK] Deleted process '{proc['title']}' ({args.id})")
    else:
        print(f"Error deleting process '{args.id}'.", file=sys.stderr)
        sys.exit(1)


def handle_process_history(args):
    from backend.db import init_db
    from backend.core.processes import get_process, list_process_revisions

    init_db()
    proc = get_process(args.id, include_sources=False)
    if not proc:
        print(f"Error: Process '{args.id}' not found.", file=sys.stderr)
        sys.exit(1)

    revs = list_process_revisions(args.id)
    BOLD = "\033[1m"
    CYAN = "\033[36m"
    DIM = "\033[2m"
    RESET = "\033[0m"

    print(f"{BOLD}{CYAN}{proc['title']}{RESET} {DIM}(current: v{proc.get('version', 1)} | {len(revs)} revisions){RESET}\n")
    for rev in revs:
        ts_ms = rev.get("created_at") or 0
        dt_str = datetime.fromtimestamp(ts_ms / 1000.0).strftime("%Y-%m-%d %H:%M") if ts_ms else "unknown"
        cur_tag = " [current]" if rev["version"] == proc.get("version") else ""
        note = rev.get("change_note") or "Revision"
        print(f"  {BOLD}v{rev['version']}{cur_tag}{RESET} {DIM}({dt_str} · {rev['step_count']} steps){RESET} — {note}")
    print()


def handle_process_restore(args):
    from backend.db import init_db
    from backend.core.processes import get_process, restore_process_revision

    init_db()
    proc = get_process(args.id, include_sources=False)
    if not proc:
        print(f"Error: Process '{args.id}' not found.", file=sys.stderr)
        sys.exit(1)

    restored = restore_process_revision(args.id, args.version)
    if not restored:
        print(f"Error: Revision v{args.version} not found for process '{args.id}'.", file=sys.stderr)
        sys.exit(1)

    print(f"[OK] Restored process '{restored['title']}' from v{args.version} -> now v{restored['version']}")


def handle_doc_import(args):
    from backend.db import init_db
    from backend.core.documents import ingest_document

    init_db()
    try:
        doc = ingest_document(
            file_path=args.file,
            title=args.title,
            tags=args.tags,
            notes=args.notes,
        )
        print(
            f"[OK] Imported document '{doc['title']}' "
            f"({doc['chunk_count']} chunks, {doc['char_count']} chars, id: {doc['id']})"
        )
        print(f"     Stored copy: {doc['stored_path']}")
    except Exception as e:
        print(f"Error importing document: {e}", file=sys.stderr)
        sys.exit(1)


def handle_doc_chunks(args):
    from backend.db import init_db, get_item_chunks
    from backend.core.knowledge import get_knowledge

    init_db()
    item = get_knowledge(args.id)
    if not item:
        print(f"Error: Document '{args.id}' not found.", file=sys.stderr)
        sys.exit(1)
    chunks = get_item_chunks(args.id)
    if not chunks:
        print(f"No chunks stored for '{item['title']}' ({args.id}).")
        return

    BOLD = "\033[1m"
    CYAN = "\033[36m"
    DIM = "\033[2m"
    RESET = "\033[0m"

    print(f"{BOLD}{CYAN}{item['title']}{RESET} {DIM}({len(chunks)} chunks){RESET}\n")
    for ch in chunks:
        loc = []
        if ch.get("heading"):
            loc.append(ch["heading"])
        if ch.get("page_number"):
            loc.append(f"p.{ch['page_number']}")
        loc_str = f" — {' · '.join(loc)}" if loc else ""
        preview = ch["content"].replace("\n", " ")[:140]
        print(f"  {BOLD}[#{ch['chunk_index']}]{loc_str}{RESET}")
        print(f"     {DIM}{preview}{RESET}")


def handle_reindex(args):
    from backend.db import init_db, get_db
    from backend.config import EMBEDDING_MODEL
    from backend.core.knowledge import process_and_index_item
    from backend.core.processes import index_process_embedding
    from backend.core.documents import index_document_chunks

    init_db()
    with get_db() as conn:
        cursor = conn.cursor()
        if args.all:
            cursor.execute("SELECT id, payload, source_url FROM items WHERE type != 'document';")
            missing_items = [dict(r) for r in cursor.fetchall()]
            cursor.execute("SELECT id FROM items WHERE type = 'document';")
            missing_docs = [r["id"] for r in cursor.fetchall()]
            cursor.execute("SELECT id FROM processes;")
            missing_procs = [r["id"] for r in cursor.fetchall()]
        else:
            cursor.execute(
                "SELECT id, payload, source_url FROM items "
                "WHERE type != 'document' AND id NOT IN (SELECT item_id FROM embeddings WHERE model = ?);",
                (EMBEDDING_MODEL,),
            )
            missing_items = [dict(r) for r in cursor.fetchall()]
            cursor.execute(
                "SELECT DISTINCT kc.item_id FROM knowledge_chunks kc "
                "WHERE kc.id NOT IN (SELECT chunk_id FROM chunk_embeddings WHERE model = ?);",
                (EMBEDDING_MODEL,),
            )
            missing_docs = [r["item_id"] for r in cursor.fetchall()]
            cursor.execute(
                "SELECT id FROM processes "
                "WHERE id NOT IN (SELECT process_id FROM process_embeddings WHERE model = ?);",
                (EMBEDDING_MODEL,),
            )
            missing_procs = [r["id"] for r in cursor.fetchall()]

    print(
        f"Reindexing {len(missing_items)} knowledge item(s), "
        f"{len(missing_docs)} document(s), and {len(missing_procs)} process(es)..."
    )
    for it in missing_items:
        process_and_index_item(it["id"], it["payload"], auto_scrape=False, source_url=it.get("source_url"))
    for doc_id in missing_docs:
        index_document_chunks(doc_id)
    for pid in missing_procs:
        index_process_embedding(pid)
    print("[OK] Reindex complete.")

def main():
    # Internal fzf helper call
    if len(sys.argv) > 1 and sys.argv[1] == "_fzf_fetch":
        q = sys.argv[2] if len(sys.argv) > 2 else ""
        t = sys.argv[3] if len(sys.argv) > 3 else ""
        print(fetch_fzf_items(q, t))
        sys.exit(0)

    # Server subcommand
    if len(sys.argv) > 1 and sys.argv[1] == "server":
        from backend.app import main as server_main
        server_main()
        return

    if len(sys.argv) > 1 and sys.argv[1] == "save":
        save_parser = argparse.ArgumentParser(prog="amber save", description="Preserve a command, bookmark, or note")
        save_parser.add_argument("text", nargs="*", help="Positional payload (type and title auto-inferred)")
        save_parser.add_argument("-c", "--cmd", "--command", help="Preserve a shell command")
        save_parser.add_argument("-u", "--url", help="Preserve a bookmark URL")
        save_parser.add_argument("-q", "--quote", help="Preserve a highlighted quote")
        save_parser.add_argument("-p", "--payload", help="Generic payload content")
        save_parser.add_argument("-t", "--title", help="Title or description")
        save_parser.add_argument("-n", "--notes", help="Explanations or context notes")
        save_parser.add_argument("-g", "--tags", help="Comma-separated tags")
        save_parser.add_argument("--source-url", default=None, help="Source URL")
        save_parser.add_argument("--context", help="Environment context (e.g. Ubuntu, Bash)")
        save_parser.add_argument("--type", help="Item type override")
        save_parser.add_argument("--no-scrape", action="store_true", help="Disable auto web scraping for URLs")
        args = save_parser.parse_args(sys.argv[2:])
        handle_save(args)
        return

    if len(sys.argv) > 1 and sys.argv[1] in ("list", "ls"):
        list_parser = argparse.ArgumentParser(prog="amber list", description="List preserved memory items")
        list_parser.add_argument("-t", "--type", default="", help="Filter by type: command | snippet | bookmark | highlight | ai_chat | note")
        list_parser.add_argument("-l", "--limit", type=int, default=50, help="Maximum number of items to list (default: 50)")
        list_parser.add_argument("--offset", type=int, default=0, help="Pagination offset (default: 0)")
        args = list_parser.parse_args(sys.argv[2:])
        handle_list(args)
        return

    if len(sys.argv) > 1 and sys.argv[1] in ("get", "info"):
        get_parser = argparse.ArgumentParser(prog="amber get", description="Inspect an item by its ID")
        get_parser.add_argument("id", help="Item ID")
        get_parser.add_argument("-c", "--copy", action="store_true", help="Copy payload directly to clipboard")
        args = get_parser.parse_args(sys.argv[2:])
        handle_get(args)
        return

    if len(sys.argv) > 1 and sys.argv[1] in ("delete", "rm"):
        del_parser = argparse.ArgumentParser(prog="amber delete", description="Delete an item from vault by ID")
        del_parser.add_argument("id", help="Item ID to delete")
        del_parser.add_argument("-y", "--yes", "--force", action="store_true", help="Skip confirmation prompt")
        args = del_parser.parse_args(sys.argv[2:])
        handle_delete(args)
        return

    if len(sys.argv) > 1 and sys.argv[1] == "export":
        exp_parser = argparse.ArgumentParser(prog="amber export", description="Export vault records to JSON")
        exp_parser.add_argument("-o", "--output", help="Output file path (default: stdout)")
        args = exp_parser.parse_args(sys.argv[2:])
        handle_export(args)
        return

    if len(sys.argv) > 1 and sys.argv[1] == "import":
        imp_parser = argparse.ArgumentParser(prog="amber import", description="Import records from JSON file")
        imp_parser.add_argument("file", help="Input JSON file path (or '-' for stdin)")
        args = imp_parser.parse_args(sys.argv[2:])
        handle_import(args)
        return

    if len(sys.argv) > 1 and sys.argv[1] == "mcp":
        from backend.mcp.server import main as mcp_main
        mcp_main()
        return

    if len(sys.argv) > 1 and sys.argv[1] == "reindex":
        re_parser = argparse.ArgumentParser(prog="amber reindex", description="Backfill missing vector embeddings")
        re_parser.add_argument("--all", action="store_true", help="Recompute embeddings for all records")
        args = re_parser.parse_args(sys.argv[2:])
        handle_reindex(args)
        return

    if len(sys.argv) > 1 and sys.argv[1] in ("doc", "document"):
        doc_parser = argparse.ArgumentParser(prog="amber doc", description="Import and inspect technical documents")
        sub = doc_parser.add_subparsers(dest="action")

        d_imp = sub.add_parser("import", help="Import a Markdown, TXT, or PDF file into chunked storage")
        d_imp.add_argument("file", help="Path to .md, .txt, or .pdf file")
        d_imp.add_argument("-t", "--title", help="Optional document title override")
        d_imp.add_argument("-g", "--tags", help="Comma-separated tags")
        d_imp.add_argument("-n", "--notes", help="Optional notes")

        d_chunks = sub.add_parser("chunks", help="List extracted chunks for a document item ID")
        d_chunks.add_argument("id", help="Document item ID")

        args = doc_parser.parse_args(sys.argv[2:])
        if args.action == "import":
            handle_doc_import(args)
        elif args.action == "chunks":
            handle_doc_chunks(args)
        else:
            doc_parser.print_help()
        return

    if len(sys.argv) > 1 and sys.argv[1] in ("process", "proc"):
        proc_parser = argparse.ArgumentParser(prog="amber process", description="Manage structured technical processes")
        sub = proc_parser.add_subparsers(dest="action")

        p_list = sub.add_parser("list", aliases=["ls"], help="List stored processes")
        p_list.add_argument("-c", "--category", default="", help="Filter by category")
        p_list.add_argument("-l", "--limit", type=int, default=50, help="Max results")
        p_list.add_argument("--offset", type=int, default=0, help="Pagination offset")

        p_get = sub.add_parser("get", aliases=["info"], help="Display a complete process with steps and sources")
        p_get.add_argument("id", help="Process ID")

        p_create = sub.add_parser("create", help="Create a new structured process")
        p_create.add_argument("-t", "--title", help="Process title")
        p_create.add_argument("-o", "--objective", help="Technical objective")
        p_create.add_argument("-d", "--description", help="Optional description")
        p_create.add_argument("-e", "--environment", help="Environment requirements (e.g. Ubuntu 24.04)")
        p_create.add_argument("-c", "--category", help="Optional category")
        p_create.add_argument("-g", "--tags", help="Comma-separated tags")
        p_create.add_argument(
            "-s",
            "--step",
            action="append",
            help="Repeatable step as 'instruction' or 'instruction::command'",
        )
        p_create.add_argument("--source", action="append", help="Repeatable source knowledge item ID to link")
        p_create.add_argument("--from-json", help="Load full process definition from a JSON file (or '-' for stdin)")

        p_del = sub.add_parser("delete", aliases=["rm"], help="Delete a process (preserves linked sources)")
        p_del.add_argument("id", help="Process ID")
        p_del.add_argument("-y", "--yes", "--force", action="store_true", help="Skip confirmation prompt")

        p_hist = sub.add_parser("history", help="Show revision history for a process")
        p_hist.add_argument("id", help="Process ID")

        p_rest = sub.add_parser("restore", help="Restore a process to a prior revision as a new version")
        p_rest.add_argument("id", help="Process ID")
        p_rest.add_argument("version", type=int, help="Revision version number to restore")

        args = proc_parser.parse_args(sys.argv[2:])
        if args.action in ("list", "ls", None):
            if args.action is None:
                args.category = ""
                args.limit = 50
                args.offset = 0
            handle_process_list(args)
        elif args.action in ("get", "info"):
            handle_process_get(args)
        elif args.action == "create":
            handle_process_create(args)
        elif args.action in ("delete", "rm"):
            handle_process_delete(args)
        elif args.action == "history":
            handle_process_history(args)
        elif args.action == "restore":
            handle_process_restore(args)
        return

    epilog_text = """
subcommands:
  save                  Preserve a command, bookmark, quote, or note
  list, ls              List preserved items (with filtering and pagination)
  get, info             Display full item details by ID (-c to copy payload)
  delete, rm            Delete an item by ID
  process, proc         Manage structured processes (list/get/create/delete/history/restore)
  doc, document         Import and inspect documents (import/chunks)
  reindex               Backfill missing vector embeddings for items, docs, and processes
  export                Export vault records to JSON (stdout or -o file)
  import                Import records from JSON file (or stdin)
  mcp                   Run the local STDIO MCP server (same as amber-mcp)
  server                Start the Amber backend daemon
"""

    parser = argparse.ArgumentParser(
        prog="amber",
        description="Amber - Personal local-first memory vault, command preservation & retrieval",
        epilog=epilog_text,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=True
    )
    parser.add_argument("query", nargs="*", default=[], help="Search query terms")
    parser.add_argument("-t", "--type", default="", help="Filter by type: command | snippet | bookmark | highlight | ai_chat | note")
    parser.add_argument("-l", "--limit", type=int, default=10, help="Limit number of results (default: 10)")
    parser.add_argument("-c", "--copy", action="store_true", help="Copy top result payload directly to clipboard")
    parser.add_argument("-o", "--open", action="store_true", help="Open top matching URL directly in browser")
    parser.add_argument("-i", "--interactive", action="store_true", help="Interactive fzf split-pane search")

    args = parser.parse_args()
    query_str = " ".join(args.query).strip()

    if args.interactive or (not query_str and len(sys.argv) == 1):
        handle_interactive(query_str, args.type)
        return

    if not query_str:
        parser.print_help()
        sys.exit(0)

    handle_search(
        query=query_str,
        limit=args.limit,
        item_type=args.type,
        copy_first=args.copy,
        open_first=args.open
    )

if __name__ == "__main__":
    main()
