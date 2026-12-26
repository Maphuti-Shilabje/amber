<p align="center">
  <img src="web/static/icons/icon-128.png" width="80" height="80" alt="Amber Logo" />
  <br />
  <h1 align="center">Amber</h1>
  <p align="center"><strong>Personal local-first memory vault, command preservation, and knowledge retrieval hub.</strong></p>
  <p align="center">
    <a href="https://addons.mozilla.org/en-US/firefox/addon/amber-personal-memory-capture/"><img src="https://img.shields.io/badge/Firefox-Amber_Capture-orange?logo=firefox-browser&logoColor=white" alt="Firefox Add-on" /></a>
    <img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License" />
    <img src="https://img.shields.io/badge/local--first-100%25-brightgreen.svg" alt="Local First" />
  </p>
</p>

---

## Overview
Amber captures and preserves commands, code snippets, web highlights, and technical processes exactly as they were, without degradation or taxonomic overhead. It replaces public search engine noise with an instant-retrieval, content-indexed local engine.

Like resin that preserves biological organisms intact across millennia, Amber freezes your essential workflows—the 5% of a webpage you actually needed, the obscure one-line bash flag, or the synthesized AI recipe—directly into your private SQLite vault.

---

## Key Features

* **Hybrid Search Engine:** Fuses lexical full-text search (SQLite FTS5 BM25) and dense ONNX semantic vector embeddings (`BAAI/bge-small-en-v1.5` via FastEmbed) using Reciprocal Rank Fusion (RRF) across knowledge items, structured processes, and document chunks.
* **Structured Processes & Guided Run Mode:** Store reusable multi-step runbooks with ordered commands, expected results, validation checks, warnings, linked original sources, checklist progress tracking, and non-destructive revision history (`v1`, `v2`, restore).
* **Zero-Dependency Local STDIO MCP (`amber-mcp`):** Connect Claude Code, Codex, and compatible AI clients directly to Amber over local STDIO with 7 tools (`save_knowledge`, `create_process`, `append_to_process`, `search_knowledge`, `get_process`, `list_processes`, `import_document`) and zero permanent MCP daemon.
* **Document Ingestion & Chunked Indexing:** Import local Markdown, TXT, and PDF files (`amber doc import` or Web Omnibox file upload) with heading/page-aware chunking and one-click promotion from Reader View into structured Processes.
* **Direct Answer Hero Card:** Automatically elevates top matching commands, documents, or processes into a high-visibility spotlight card with instant single-keystroke action (`↵`).
* **Zero-Admin Smart Ingest:** Single-field paste box with live type detection (CLI commands, URLs, code snippets, quotes) and auto-derived titles—zero taxonomy friction.
* **Offline Cached Reader View:** Distraction-free article and document reader with reading time estimates, formatted code blocks, on-demand scraping, and **Promote to Process**.
* **Embedded Syntax Highlighting:** Zero-dependency syntax highlighter for Bash, Python, JavaScript, SQL, YAML, and JSON styled in Amber's signature dark obsidian/amber palette.
* **Dual Presentation Adapters:**
  * **Unified CLI (`amber`):** Fast terminal lookups, clipboard piping (`amber -c`), interactive `fzf` search (`amber -i`), process management (`amber process`), document import (`amber doc`), and v1/v2 vault export/import.
  * **Web Omnibox (`http://127.0.0.1:7474`):** Spotlight-style keyboard navigation (`/`, `i`, `p`, `r`, `ArrowUp`/`ArrowDown`, `Enter`), hero answers, guided process runner, reader mode, and public search fallbacks.
* **Ambient Web & AI Chat Capture (v0.2.0):** Manifest V3 browser extension styled in Amber's obsidian/amber palette with `Alt+S` universal capture and full AI chat thread capture on ChatGPT, Claude, and Gemini.
* **Automatic Content Cleaning:** Background extraction via `trafilatura` strips cookie banners, navigation clutter, and ads from saved URLs to index pure content.
* **Configurable & Tuneable:** Full control over vector similarity floors, BM25 field weights, usage frequency boosts, and RRF smoothing constants.

---

## Directory Structure

```text
amber/
├── backend/
│   ├── core/         Transport-agnostic knowledge, process, document & retrieval services
│   ├── mcp/          Zero-dependency local STDIO MCP server (amber-mcp)
│   └── ...           FastAPI daemon, SQLite FTS5/WAL database, hybrid search, and scraper
├── cli/              Unified terminal binary (amber), amber-mcp wrapper, and fzf helper
├── web/              Static Omnibox web application (HTML, CSS, JS, icons)
├── extension/        Manifest V3 browser extension (v0.2.0) for Firefox and Chromium
├── scripts/          Release helpers (extension packaging)
├── tests/            Pytest backend, process, document, CLI, and MCP test suites
├── .env.example      Configuration template with all available parameter dials
├── CONFIGURATION.md  Complete hyperparameter guide, BM25 weights, and tuning recipes
├── amber.service     systemd user service unit definition
└── pyproject.toml    Project dependencies and build definition
```

---

## Setup and Installation

### Option A: Install via Pip / Pipx (Quickest)
```bash
# Install globally into an isolated environment
pipx install git+https://github.com/Maphuti-Shilabje/amber.git

# Start the background daemon
amber-server &
```

### Option B: Local Source Installation (Automated)
```bash
# Clone the repository
git clone https://github.com/Maphuti-Shilabje/amber.git
cd amber

# Run automated one-line setup (creates venv, links binaries, enables systemd daemon)
./install.sh
```

---

## CLI Usage (`amber`)

The `amber` command is globally available after installation.

### Ingestion Examples
```bash
# Preserve a shell command with tags
amber save -c "docker system prune -a --volumes -f" -t "Docker complete cleanup" -g "docker,devops"

# Preserve a bookmark URL (with automatic background content scraping)
amber save -u "https://onyxcoffeelab.com" -t "Onyx Coffee Lab" -n "Specialty Ethiopian blueberry beans"

# Preserve a quote or text snippet
amber save -q "Simplicity is prerequisite for reliability." -t "Dijkstra Quote" -g "quotes"

# Preserve from stdin pipe
echo "ssh -i ~/.ssh/prod.pem ubuntu@192.168.1.50" | amber save -c -t "SSH Production"
```

### Search & Retrieval Examples
```bash
# Fast hybrid search
amber "docker cleanup"
amber "blueberry coffee"

# Search and copy top matching payload directly to clipboard
amber -c "docker"

# Search and open top matching URL directly in browser
amber -o "coffee"

# Interactive split-pane TUI (powered by live backend hybrid search)
amber -i
```

### Vault Management & Migration Examples
```bash
# List preserved items (with optional type filtering and pagination)
amber list
amber list -t command -l 20

# Inspect an item by ID (and copy payload directly with -c)
amber get <id>
amber get <id> -c

# Delete an item by ID
amber delete <id>
amber delete <id> -y

# Export all vault items to JSON (pipeable or -o)
amber export -o my-vault-backup.json
amber export > backup.json

# Import vault items and processes from JSON (supports v1 and v2 backups)
amber import my-vault-backup.json

# Manage structured processes (zero daemon required)
amber process list
amber process get <id>
amber process create -t "Check Open Ports" -o "List listening sockets" -s "Inspect listeners::sudo ss -tulpn"
amber process history <id>
amber process restore <id> 1

# Import and inspect chunked technical documents (.md, .txt, .pdf)
amber doc import ./linux-handbook.md -t "Linux Handbook" -g "linux,ops"
amber doc chunks <item_id>

# Backfill missing vector embeddings for items, documents, and processes
amber reindex
```

---

## Local STDIO MCP Server (`amber-mcp`)

Connect Claude Code, OpenAI Codex, Antigravity, or any MCP-compatible client directly to your local Amber vault over STDIO without running a permanent MCP daemon:

```json
{
  "mcpServers": {
    "amber": {
      "command": "/home/maphuti/Documents/projects/amber/cli/amber-mcp"
    }
  }
}
```

Exposed tools: `save_knowledge`, `create_process`, `append_to_process`, `search_knowledge`, `get_process`, `list_processes`, and `import_document`.

---

## Web Omnibox Setup

Open **`http://127.0.0.1:7474`** in your browser.

* **Keyboard Navigation:**
  * Press **`/`** to focus search input.
  * Press **`i`** to open Smart Quick Ingest (and local document file import) from anywhere.
  * Press **`p`** to create a new structured **Process**.
  * Use **`ArrowUp`** / **`ArrowDown`** to navigate search cards.
  * Press **`Enter`** to trigger the primary action (copy command, visit link, open document, or open Process).
  * Press **`Shift+Enter`** on any item to open its source URL in a new tab.
  * Press **`r`** to open the distraction-free **Offline Reader View** (or Process View) for the selected item.
  * Press **`Esc`** to dismiss modals, reader view, or clear active search.
* **Structured Processes, Guided Run & Revision History:**
  * Click **Guided** inside any Process View to step through instructions one at a time (`←`/`→` to navigate, `c` to copy the current step command) with `localStorage` checklist progress tracking.
  * Click **History** to inspect saved revisions and non-destructively restore any previous version.
  * Click linked original sources at the bottom of a Process to open them directly in the Offline Reader View.
* **Direct Answer Hero Card:**
  * Your highest-scoring result is automatically highlighted with an elevated Amber ambient glow, complete with an instant `↵` keycap for rapid execution.
* **Smart Single-Input Quick Ingest & Document Upload:**
  * Press **`i`** and paste any URL, shell command, code block, or quote—or click **Import File (.md/.txt/.pdf)** to ingest a local document into chunked search.
  * Amber automatically detects the type and generates an editable title in real time.
  * Press **`Enter`** (single line) or **`Ctrl+Enter`** (multiline) to save instantly without touching your mouse.
* **Offline Cached Reader View:**
  * Read full saved articles, imported documents, and AI chat threads locally even when disconnected.
  * Calculates reading time estimates (`~X min read · N words`), renders formatted code blocks, allows on-demand scraping, and includes **Promote to Process** to turn any source into a linked runbook.
* **Filter Chips:** Switch between All, Processes, Documents, Commands, Bookmarks, Highlights, AI Chats, and Notes.
* **Browser Address Bar Search:**
  1. Open Browser Settings -> Search Engines -> Manage Search Engines.
  2. Add a new search engine:
     * **Name:** `Amber`
     * **Shortcut:** `a` or `@amber`
     * **URL:** `http://127.0.0.1:7474/?q=%s`

---

## Browser Extension Setup

Ambient capture extension with universal hotkey (`Alt+S`) for Firefox and Chromium.

### Mozilla Firefox:
* **One-Click Install:** **[Install from Firefox Add-ons (AMO)](https://addons.mozilla.org/en-US/firefox/addon/amber-personal-memory-capture/)**
* **Manual / Offline:** Open `about:debugging#/runtime/this-firefox` -> **Load Temporary Add-on...** -> select `extension/manifest.json`.

### Chromium Browsers (Chrome, Brave, Edge):
1. Open your browser extension manager (`chrome://extensions`, `edge://extensions`, or `brave://extensions`).
2. Enable **Developer mode**.
3. Click **Load unpacked** and select the `extension/` directory in this repository.

### Universal Hotkey & Usage (v0.2.0):
* **Highlight text on any webpage** $\rightarrow$ press **`Alt+S`** to preserve the exact quote.
* **On ChatGPT, Claude, or Gemini** $\rightarrow$ press **`Alt+S`**, use the right-click menu (**Preserve AI chat thread in Amber**), or click **Capture Full AI Chat Thread** in the popup to save the full formatted transcript into Amber.
* **Click anywhere on a webpage** $\rightarrow$ press **`Alt+S`** to preserve the page bookmark and trigger background scraping.
* Click the **Amber gemstone icon** in your toolbar to open the quick capture popup.

### Packaging for Release:
```bash
./scripts/package-extension.sh
```
Generates a clean `amber-extension-v<version>.zip` archive (excluding `promo/` and dotfiles) ready for Firefox AMO or Chrome Web Store submission.

---

## Desktop Launcher & Spotlight Integrations

### 1. Zero-Dependency GNOME / Ubuntu Floating Shortcut (`Super+A` or `Alt+Space`)
Launch Amber as a floating Spotlight search bar from anywhere on your desktop:
1. Open **Ubuntu Settings** -> **Keyboard** -> **View and Customize Shortcuts** -> **Custom Shortcuts**.
2. Click **+** (Add Shortcut):
   * **Name:** `Amber Search`
   * **Command:** `/home/maphuti/Documents/projects/amber/cli/amber-popup`
   * **Shortcut:** Press **`Super+A`** (or **`Alt+Space`**).
3. Whenever you hit the shortcut, a floating search bar appears, copies on `Enter`, and dismisses automatically.

### 2. Raycast Extension (macOS)
```bash
cd integrations/raycast
npm install
npm run dev
```

---

## Configuration & Tuning

All scoring hyperparameters, similarity thresholds, BM25 field weights, and database timeouts can be customized via environment variables or a `.env` file.

See **[CONFIGURATION.md](CONFIGURATION.md)** for detailed documentation and tuning recipes (e.g. High-Precision matching, High-Recall conceptual search, and Habit-Driven usage weighting).

---

## Testing

Run the automated test suite:
```bash
.venv/bin/python -m pytest -v
```

---

## Author

Created and maintained by **Maphuti Shilabje**.

---

## License

MIT License. Local-first, private by design, and telemetry-free.
