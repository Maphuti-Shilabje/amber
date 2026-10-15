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

* **Hybrid Search Engine:** Fuses lexical full-text search (SQLite FTS5 BM25) and dense ONNX semantic vector embeddings (`BAAI/bge-small-en-v1.5` via FastEmbed) using Reciprocal Rank Fusion (RRF).
* **Direct Answer Hero Card:** Automatically elevates top matching commands or bookmarks into a high-visibility spotlight card with instant single-keystroke action (`↵`).
* **Zero-Admin Smart Ingest:** Single-field paste box with live type detection (CLI commands, URLs, code snippets, quotes) and auto-derived titles—zero taxonomy friction.
* **Offline Cached Reader View:** Distraction-free article reader for scraped web bookmarks with reading time estimates, formatted code blocks, and on-demand scraping.
* **Embedded Syntax Highlighting:** Zero-dependency syntax highlighter for Bash, Python, JavaScript, SQL, YAML, and JSON styled in Amber's signature dark obsidian/amber palette.
* **Dual Presentation Adapters:**
  * **Unified CLI (`amber`):** Fast terminal lookups, instant clipboard piping (`amber -c`), interactive `fzf` split-pane live search (`amber -i`), and vault export/import (`amber export` / `amber import`).
  * **Web Omnibox (`http://127.0.0.1:7474`):** Spotlight-style keyboard navigation (`/`, `i`, `r`, `ArrowUp`/`ArrowDown`, `Enter`), hero answers, reader mode, and public search fallbacks.
* **Ambient Web Capture:** Manifest V3 browser extension with universal hotkey (`Alt+S`), text selection extraction, and in-page toast feedback.
* **Automatic Content Cleaning:** Background extraction via `trafilatura` strips cookie banners, navigation clutter, and ads from saved URLs to index pure content.
* **Configurable & Tuneable:** Full control over vector similarity floors, BM25 field weights, usage frequency boosts, and RRF smoothing constants.

---

## Directory Structure

```text
amber/
├── backend/          FastAPI daemon, SQLite FTS5 database, vector search, and scraper
├── cli/              Unified terminal binary (amber) and interactive fzf helper
├── web/              Static Omnibox web application (HTML, CSS, JS, icons)
├── extension/        Manifest V3 browser extension for Chrome, Brave, Edge, Firefox
├── tests/            Pytest backend integration test suite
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

# Import vault items from JSON
amber import my-vault-backup.json
```

---

## Web Omnibox Setup

Open **`http://127.0.0.1:7474`** in your browser.

* **Keyboard Navigation:**
  * Press **`/`** to focus search input.
  * Press **`i`** to open Smart Quick Ingest from anywhere.
  * Use **`ArrowUp`** / **`ArrowDown`** to navigate search cards.
  * Press **`Enter`** to trigger the primary action (copy command or visit link).
  * Press **`Shift+Enter`** on any item to open its source URL in a new tab.
  * Press **`r`** to open the distraction-free **Offline Reader View** for the selected item.
  * Press **`Esc`** to dismiss modals, reader view, or clear active search.
* **Direct Answer Hero Card:**
  * Your highest-scoring result is automatically highlighted with an elevated Amber ambient glow, complete with an instant `↵` keycap for rapid execution.
* **Smart Single-Input Quick Ingest:**
  * Press **`i`** and paste any URL, shell command, code block, or quote.
  * Amber automatically detects the type and generates an editable title in real time.
  * Press **`Enter`** (single line) or **`Ctrl+Enter`** (multiline) to save instantly without touching your mouse.
* **Offline Cached Reader View:**
  * Read full saved articles, docs, and notes locally even when disconnected or when websites go down.
  * Calculates reading time estimates (`~X min read · N words`), renders formatted code blocks, and allows on-demand background scraping.
* **Filter Chips:** Switch between All, Commands, Bookmarks, Highlights, AI Chats, and Notes.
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

### Universal Hotkey & Usage:
* **Highlight text on any webpage** $\rightarrow$ press **`Alt+S`** to preserve the exact quote.
* **Click anywhere on the page** $\rightarrow$ press **`Alt+S`** to preserve the page bookmark and trigger background scraping.
* Click the **Amber gemstone icon** in your toolbar to open the quick capture popup.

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
.venv/bin/python -m pytest tests/test_backend.py -v
```

---

## Author

Created and maintained by **Maphuti Shilabje**.

---

## License

MIT License. Local-first, private by design, and telemetry-free.
