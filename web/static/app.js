// Amber - Web Omnibox Client

document.addEventListener("DOMContentLoaded", () => {
    // DOM Elements
    const searchInput = document.getElementById("search-input");
    const btnClearSearch = document.getElementById("btn-clear-search");
    const resultsContainer = document.getElementById("results-container");
    const searchMeta = document.getElementById("search-meta");
    const resultsCount = document.getElementById("results-count");
    const resultsLatency = document.getElementById("results-latency");
    const filterChips = document.querySelectorAll(".chip");
    const publicFallback = document.getElementById("public-fallback");
    const statsCounter = document.getElementById("stats-counter");
    const toast = document.getElementById("toast");

    // Fallback links
    const linkGoogle = document.getElementById("link-google");
    const linkDdg = document.getElementById("link-ddg");
    const linkGithub = document.getElementById("link-github");
    const linkKagi = document.getElementById("link-kagi");

    // Modal elements
    const btnOpenIngest = document.getElementById("btn-open-ingest");
    const btnCloseModal = document.getElementById("btn-close-modal");
    const btnCancelIngest = document.getElementById("btn-cancel-ingest");
    const modalIngest = document.getElementById("modal-ingest");
    const formIngest = document.getElementById("form-ingest");
    const inputPayload = document.getElementById("input-payload");
    const inputType = document.getElementById("input-type");
    const detectedTypeDot = document.getElementById("detected-type-dot");
    const inputTitle = document.getElementById("input-title");
    const btnToggleExtra = document.getElementById("btn-toggle-extra");
    const extraFields = document.getElementById("extra-fields");
    const inputUrl = document.getElementById("input-url");
    const inputNotes = document.getElementById("input-notes");
    const inputTags = document.getElementById("input-tags");
    const inputContext = document.getElementById("input-context");
    const btnSubmitIngest = document.getElementById("btn-submit-ingest");

    // Reader modal elements
    const modalReader = document.getElementById("modal-reader");
    const readerTitle = document.getElementById("reader-title");
    const readerDomain = document.getElementById("reader-domain");
    const readerDate = document.getElementById("reader-date");
    const readerStats = document.getElementById("reader-stats");
    const readerContent = document.getElementById("reader-content");
    const readerEmpty = document.getElementById("reader-empty");
    const btnReaderClose = document.getElementById("btn-reader-close");
    const btnReaderCopy = document.getElementById("btn-reader-copy");
    const btnReaderVisit = document.getElementById("btn-reader-visit");
    const btnReaderScrape = document.getElementById("btn-reader-scrape");

    let currentReaderItem = null;

    const typeColors = {
        command: "var(--dot-command)",
        bookmark: "var(--dot-bookmark)",
        snippet: "var(--dot-snippet)",
        highlight: "var(--dot-highlight)",
        note: "var(--dot-note)",
        ai_chat: "var(--dot-ai_chat)"
    };

    let titleManuallyEdited = false;

    function detectItemType(text) {
        const trimmed = text.trim();
        if (!trimmed) return "command";
        if (/^https?:\/\//i.test(trimmed)) return "bookmark";
        const firstWord = trimmed.split(/\s+/)[0].toLowerCase();
        const commandPrefixes = new Set([
            "docker", "git", "sudo", "python", "python3", "pip", "pipx", "npm", "npx",
            "cargo", "curl", "wget", "tar", "cat", "echo", "systemctl", "ssh", "grep",
            "apt", "apt-get", "service", "journalctl", "chmod", "chown", "pkill", "kill",
            "amber", "amber-server", "ls", "cd", "mkdir", "rm", "cp", "mv", "touch"
        ]);
        if (commandPrefixes.has(firstWord) || trimmed.includes(" | ") || trimmed.includes(" && ") || /^\.\/|^\$|^\~\//.test(trimmed)) {
            return "command";
        }
        if (trimmed.includes("\n") && /(def |import |const |let |function|class |SELECT |CREATE )/i.test(trimmed)) {
            return "snippet";
        }
        if ((trimmed.startsWith('"') && trimmed.endsWith('"')) || (trimmed.startsWith('“') && trimmed.endsWith('”'))) {
            return "highlight";
        }
        return "note";
    }

    function autoDeriveTitle(text, type) {
        const trimmed = text.trim();
        if (!trimmed) return "";
        if (type === "bookmark") {
            try {
                const url = new URL(trimmed);
                const host = url.hostname.replace(/^www\./, "");
                const parts = url.pathname.replace(/\/$/, "").split("/").filter(Boolean);
                const last = parts.length > 0 ? parts[parts.length - 1] : "";
                return last ? `${host}: ${decodeURIComponent(last)}` : host;
            } catch (_) {
                return trimmed.slice(0, 50);
            }
        }
        const firstLine = trimmed.split("\n")[0].slice(0, 60);
        return firstLine || "Untitled";
    }

    function updateLiveDetection() {
        if (!inputPayload) return;
        const text = inputPayload.value;
        const detected = detectItemType(text);
        const effectiveType = inputType.value === "auto" ? detected : inputType.value;

        if (detectedTypeDot) {
            detectedTypeDot.style.backgroundColor = typeColors[effectiveType] || "var(--dot-command)";
            detectedTypeDot.style.boxShadow = `0 0 8px ${typeColors[effectiveType] || "var(--dot-command)"}`;
        }

        const autoOption = inputType.querySelector('option[value="auto"]');
        if (autoOption) {
            autoOption.textContent = text.trim() ? `Auto (${detected})` : "Auto-Detect";
        }

        if (!titleManuallyEdited && inputTitle) {
            if (text.trim()) {
                inputTitle.value = autoDeriveTitle(text, effectiveType);
            } else {
                inputTitle.value = "";
            }
        }

        if (inputUrl && detected === "bookmark" && !inputUrl.value) {
            inputUrl.value = text.trim();
        }
    }

    // State
    let currentQuery = "";
    let currentFilter = "";
    let debounceTimer = null;
    let selectedIndex = -1;
    let currentResults = [];

    // Initialize with loading skeleton
    renderLoadingSkeleton();
    fetchStats();
    
    // Check URL parameters for search query
    const urlParams = new URLSearchParams(window.location.search);
    const initialQuery = urlParams.get("q");
    if (initialQuery) {
        currentQuery = initialQuery.trim();
        searchInput.value = currentQuery;
        btnClearSearch.classList.remove("hidden");
        performSearch(currentQuery, currentFilter);
    } else {
        loadRecentItems();
    }

    // Event Listeners
    searchInput.addEventListener("input", (e) => {
        currentQuery = e.target.value.trim();
        if (currentQuery.length > 0) {
            btnClearSearch.classList.remove("hidden");
        } else {
            btnClearSearch.classList.add("hidden");
        }

        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            if (currentQuery.length > 0) {
                performSearch(currentQuery, currentFilter);
            } else {
                loadRecentItems();
            }
        }, 150);
    });

    btnClearSearch.addEventListener("click", () => {
        searchInput.value = "";
        currentQuery = "";
        btnClearSearch.classList.add("hidden");
        searchInput.focus();
        loadRecentItems();
    });

    // Filter Chips
    filterChips.forEach(chip => {
        chip.addEventListener("click", () => {
            filterChips.forEach(c => c.classList.remove("active"));
            chip.classList.add("active");
            currentFilter = chip.dataset.type;
            if (currentQuery.length > 0) {
                performSearch(currentQuery, currentFilter);
            } else {
                loadRecentItems();
            }
        });
    });

    // Keyboard Shortcuts
    document.addEventListener("keydown", (e) => {
        // Focus search with '/'
        if (e.key === "/" && document.activeElement !== searchInput && modalIngest.classList.contains("hidden")) {
            e.preventDefault();
            searchInput.focus();
            searchInput.select();
        }

        // Open quick ingest with 'i'
        if ((e.key === "i" || e.key === "I") && 
            document.activeElement !== searchInput && 
            modalIngest.classList.contains("hidden") && 
            (!modalReader || modalReader.classList.contains("hidden")) &&
            !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
            e.preventDefault();
            openModal();
        }

        // Open Reader view with 'r' when item selected in results
        if ((e.key === "r" || e.key === "R") &&
            document.activeElement !== searchInput && 
            modalIngest.classList.contains("hidden") && 
            (!modalReader || modalReader.classList.contains("hidden")) &&
            !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
            if (selectedIndex >= 0 && selectedIndex < currentResults.length) {
                e.preventDefault();
                openReader(currentResults[selectedIndex]);
            }
        }

        // Clear or close modal with Esc
        if (e.key === "Escape") {
            if (modalReader && !modalReader.classList.contains("hidden")) {
                closeReader();
            } else if (!modalIngest.classList.contains("hidden")) {
                closeModal();
            } else if (searchInput.value) {
                searchInput.value = "";
                currentQuery = "";
                btnClearSearch.classList.add("hidden");
                loadRecentItems();
            }
        }

        // Navigate search results
        if (e.key === "ArrowDown") {
            if (currentResults.length > 0) {
                e.preventDefault();
                selectedIndex = Math.min(selectedIndex + 1, currentResults.length - 1);
                updateCardSelection();
            }
        } else if (e.key === "ArrowUp") {
            if (currentResults.length > 0) {
                e.preventDefault();
                selectedIndex = Math.max(selectedIndex - 1, 0);
                updateCardSelection();
            }
        } else if (e.key === "Enter" && selectedIndex >= 0 && selectedIndex < currentResults.length) {
            e.preventDefault();
            const item = currentResults[selectedIndex];
            if (e.shiftKey && item.source_url) {
                if (item.type === "bookmark") {
                    copyToClipboard(item.source_url, item.id);
                } else {
                    window.open(item.source_url, "_blank");
                    touchItem(item.id);
                }
            } else {
                triggerPrimaryAction(item);
            }
        }
    });

    // Ingest Modal Handlers
    btnOpenIngest.addEventListener("click", openModal);
    btnCloseModal.addEventListener("click", closeModal);
    btnCancelIngest.addEventListener("click", closeModal);

    modalIngest.addEventListener("click", (e) => {
        if (e.target === modalIngest) {
            closeModal();
        }
    });

    if (inputPayload) {
        inputPayload.addEventListener("input", updateLiveDetection);
        inputPayload.addEventListener("keydown", (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                e.preventDefault();
                formIngest.requestSubmit();
            } else if (e.key === "Enter" && !e.shiftKey && !inputPayload.value.includes("\n")) {
                e.preventDefault();
                formIngest.requestSubmit();
            }
        });
    }

    if (inputType) {
        inputType.addEventListener("change", updateLiveDetection);
    }

    if (inputTitle) {
        inputTitle.addEventListener("input", () => {
            titleManuallyEdited = inputTitle.value.trim().length > 0;
        });
    }

    if (btnToggleExtra && extraFields) {
        btnToggleExtra.addEventListener("click", () => {
            const isHidden = extraFields.classList.toggle("hidden");
            btnToggleExtra.textContent = isHidden 
                ? "+ Add tags, notes, or context (optional)" 
                : "− Hide additional options";
        });
    }

    formIngest.addEventListener("submit", async (e) => {
        e.preventDefault();
        const payloadText = inputPayload ? inputPayload.value.trim() : "";
        if (!payloadText) return;

        const chosenType = inputType.value === "auto" ? null : inputType.value;
        const chosenTitle = inputTitle.value.trim() || null;

        const payloadData = {
            type: chosenType,
            title: chosenTitle,
            payload: payloadText,
            source_url: (inputUrl && inputUrl.value.trim()) || null,
            notes: (inputNotes && inputNotes.value.trim()) || null,
            tags: (inputTags && inputTags.value.trim()) || null,
            context: (inputContext && inputContext.value.trim()) || null,
            auto_scrape: true
        };

        if (btnSubmitIngest) {
            btnSubmitIngest.disabled = true;
            btnSubmitIngest.innerHTML = `Preserving...`;
        }

        try {
            const res = await fetch("/api/ingest", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payloadData)
            });
            if (res.ok) {
                const data = await res.json();
                showToast(`Preserved: ${data.title || 'Saved to memory'}`);
                closeModal();
                formIngest.reset();
                titleManuallyEdited = false;
                fetchStats();
                if (currentQuery.length > 0) {
                    performSearch(currentQuery, currentFilter);
                } else {
                    loadRecentItems();
                }
            } else {
                showToast("Failed to preserve item");
            }
        } catch (err) {
            console.error("Ingest error:", err);
            showToast("Error connecting to daemon");
        } finally {
            if (btnSubmitIngest) {
                btnSubmitIngest.disabled = false;
                btnSubmitIngest.innerHTML = `Preserve <span class="action-keycap">↵</span>`;
            }
        }
    });

    // Core Fetch Functions
    async function performSearch(query, itemType) {
        let url = `/api/search?q=${encodeURIComponent(query)}&limit=25`;
        if (itemType) {
            url += `&type=${encodeURIComponent(itemType)}`;
        }

        try {
            const res = await fetch(url);
            const data = await res.json();
            currentResults = data.results || [];
            selectedIndex = currentResults.length > 0 ? 0 : -1;

            renderResults(currentResults);
            
            searchMeta.classList.remove("hidden");
            resultsCount.textContent = `${data.total_hits} memory matches`;
            resultsLatency.textContent = `${data.elapsed_ms}ms`;

            updateFallbackLinks(query);
            publicFallback.classList.remove("hidden");
        } catch (err) {
            console.error("Search error:", err);
            showToast("Search failed — is the daemon running?");
        }
    }

    async function loadRecentItems() {
        let url = `/api/items?limit=20`;
        if (currentFilter) {
            url += `&type=${encodeURIComponent(currentFilter)}`;
        }

        try {
            const res = await fetch(url);
            const data = await res.json();
            currentResults = data.items || [];
            selectedIndex = -1;

            renderResults(currentResults, true);
            searchMeta.classList.add("hidden");
            publicFallback.classList.add("hidden");
        } catch (err) {
            console.error("Load items error:", err);
            showToast("Couldn't load items — is the daemon running?");
        }
    }

    async function fetchStats() {
        try {
            const res = await fetch("/api/stats");
            const data = await res.json();
            const statsText = document.getElementById("stats-text");
            if (statsText) {
                statsText.textContent = `${data.total_items} memory records`;
            } else if (statsCounter) {
                statsCounter.textContent = `${data.total_items} memory records`;
            }
        } catch (err) {
            const statsText = document.getElementById("stats-text");
            if (statsText) {
                statsText.textContent = "daemon offline";
            }
        }
    }

    // Render Loading Skeleton Shimmer
    function renderLoadingSkeleton() {
        resultsContainer.innerHTML = `
            <div class="skeleton-card">
                <div class="skeleton-line skeleton-title"></div>
                <div class="skeleton-line skeleton-payload"></div>
                <div class="skeleton-line skeleton-footer"></div>
            </div>
            <div class="skeleton-card">
                <div class="skeleton-line skeleton-title"></div>
                <div class="skeleton-line skeleton-payload"></div>
                <div class="skeleton-line skeleton-footer"></div>
            </div>
        `;
    }

    // Render Cards
    function renderResults(items, isRecent = false) {
        resultsContainer.innerHTML = "";

        if (items.length === 0) {
            resultsContainer.innerHTML = `
                <div class="result-card empty-state-card">
                    <span class="empty-state-title">${isRecent ? "Nothing preserved in amber yet" : "No traces found in amber"}</span>
                    <span class="empty-state-subtitle">${isRecent ? "Capture shell commands, web highlights, or AI recipes using Alt+S in your browser or the '+ Ingest' button above." : "Preserved items are kept exact. You can search the public web below or ingest a new record."}</span>
                </div>
            `;
            return;
        }

        items.forEach((item, idx) => {
            const isHero = !isRecent && idx === 0;
            const card = document.createElement("div");
            card.className = `result-card ${isHero ? "hero-card" : ""} ${idx === selectedIndex ? "selected" : ""}`;
            card.dataset.index = idx;

            const isCode = item.type === "command" || item.type === "snippet";
            const isHighlight = item.type === "highlight";
            const tags = item.tags ? item.tags.split(",").map(t => `<span class="tag-item">${escapeHtml(t.trim())}</span>`).join("") : "";

            let payloadHtml = "";
            if (item.payload) {
                if (isCode && window.AmberHighlighter) {
                    payloadHtml = `<div class="payload-box">${window.AmberHighlighter.highlight(item.payload.trim(), item)}</div>`;
                } else {
                    payloadHtml = `<div class="payload-box ${isHighlight ? "payload-highlight" : ""}">${escapeHtml(item.payload.trim())}</div>`;
                }
            }

            const hasOfflineContent = item.raw_content && item.raw_content.trim().length > 0;
            const canRead = hasOfflineContent || item.type === "bookmark" || item.type === "note" || item.type === "highlight";

            let actionButtons = "";
            if (isHero) {
                if (canRead && (item.type === "bookmark" || hasOfflineContent)) {
                    actionButtons += `<button class="btn-card-action btn-reader btn-reader-pill" data-id="${item.id}">Reader</button>`;
                }
                if (isCode || isHighlight || item.type === "note" || item.type === "ai_chat") {
                    actionButtons += `<button class="btn-card-action btn-hero-action btn-copy" data-id="${item.id}">Copy <span class="action-keycap">↵</span></button>`;
                } else if (item.source_url) {
                    actionButtons += `<a href="${escapeHtml(item.source_url)}" target="_blank" class="btn-card-action btn-hero-action btn-visit" data-id="${item.id}">Visit <span class="action-keycap">↵</span></a>`;
                }
            } else {
                if (canRead && (item.type === "bookmark" || hasOfflineContent)) {
                    actionButtons += `<button class="btn-card-action btn-reader" data-id="${item.id}">Reader</button>`;
                }
                if (isCode || isHighlight || item.type === "note" || item.type === "ai_chat") {
                    actionButtons += `<button class="btn-card-action btn-copy" data-id="${item.id}">Copy ↵</button>`;
                }
                if (item.source_url) {
                    actionButtons += `<a href="${escapeHtml(item.source_url)}" target="_blank" class="btn-card-action btn-visit" data-id="${item.id}">Visit ↗</a>`;
                }
            }
            actionButtons += `<button class="btn-card-action btn-delete" data-id="${item.id}">Delete ×</button>`;

            card.innerHTML = `
                <div class="result-header">
                    <div class="result-title-area">
                        ${isHero ? `<span class="hero-badge">Direct Answer</span>` : ""}
                        <span class="type-badge type-${item.type}">${item.type}</span>
                        <span class="result-title">${escapeHtml(item.title)}</span>
                    </div>
                    <div class="result-actions">
                        ${actionButtons}
                    </div>
                </div>

                ${payloadHtml}

                ${item.notes ? `<div class="result-notes">${escapeHtml(item.notes)}</div>` : ""}

                <div class="result-footer">
                    <div class="meta-tags">
                        ${tags}
                        ${item.context ? `<span class="dim">Context: ${escapeHtml(item.context)}</span>` : ""}
                    </div>
                    <div class="meta-usage">
                        ${item.use_count > 0 ? `<span class="dim">Used ${item.use_count}x</span>` : ""}
                    </div>
                </div>
            `;

            // Action button bindings
            const readerBtn = card.querySelector(".btn-reader");
            if (readerBtn) {
                readerBtn.addEventListener("click", (e) => {
                    e.stopPropagation();
                    openReader(item);
                });
            }

            const copyBtn = card.querySelector(".btn-copy");
            if (copyBtn) {
                copyBtn.addEventListener("click", (e) => {
                    e.stopPropagation();
                    copyToClipboard(item.payload, item.id);
                });
            }

            const visitBtn = card.querySelector(".btn-visit");
            if (visitBtn) {
                visitBtn.addEventListener("click", (e) => {
                    e.stopPropagation();
                    touchItem(item.id);
                });
            }

            const deleteBtn = card.querySelector(".btn-delete");
            if (deleteBtn) {
                let confirmTimer = null;
                deleteBtn.addEventListener("click", (e) => {
                    e.stopPropagation();
                    if (deleteBtn.classList.contains("confirming")) {
                        clearTimeout(confirmTimer);
                        deleteItem(item.id);
                        return;
                    }
                    deleteBtn.classList.add("confirming");
                    deleteBtn.textContent = "Confirm ×";
                    confirmTimer = setTimeout(() => {
                        deleteBtn.classList.remove("confirming");
                        deleteBtn.textContent = "Delete ×";
                    }, 3000);
                });
            }

            // Card click selects card without hijacking text selection
            card.addEventListener("click", () => {
                const sel = window.getSelection();
                if (sel && sel.toString().trim().length > 0) {
                    return; // user is highlighting text, do not steal selection
                }
                selectedIndex = idx;
                updateCardSelection();
            });

            // Double click triggers the primary action
            card.addEventListener("dblclick", () => {
                triggerPrimaryAction(item);
            });

            resultsContainer.appendChild(card);
        });
    }

    function triggerPrimaryAction(item) {
        if (!item) return;
        const isCode = item.type === "command" || item.type === "snippet";
        const isHighlight = item.type === "highlight";
        if (isCode || isHighlight || item.type === "note" || item.type === "ai_chat") {
            copyToClipboard(item.payload, item.id);
        } else if (item.source_url) {
            window.open(item.source_url, "_blank");
            touchItem(item.id);
        }
    }

    function updateCardSelection() {
        const cards = document.querySelectorAll(".result-card");
        cards.forEach((card, idx) => {
            if (idx === selectedIndex) {
                card.classList.add("selected");
                card.scrollIntoView({ block: "nearest", behavior: "smooth" });
            } else {
                card.classList.remove("selected");
            }
        });
    }

    function updateFallbackLinks(query) {
        const eq = encodeURIComponent(query);
        linkGoogle.href = `https://www.google.com/search?q=${eq}`;
        linkDdg.href = `https://duckduckgo.com/?q=${eq}`;
        linkGithub.href = `https://github.com/search?q=${eq}`;
        linkKagi.href = `https://kagi.com/search?q=${eq}`;
    }

    async function copyToClipboard(text, itemId) {
        try {
            await navigator.clipboard.writeText(text);
            showToast("Copied to clipboard");
            if (itemId) touchItem(itemId);
        } catch (err) {
            console.error("Clipboard copy error:", err);
        }
    }

    async function touchItem(itemId) {
        try {
            await fetch(`/api/items/${itemId}/touch`, { method: "POST" });
            fetchStats();
        } catch (err) {
            console.error("Touch error:", err);
        }
    }

    async function deleteItem(itemId) {
        try {
            const res = await fetch(`/api/items/${itemId}`, { method: "DELETE" });
            if (res.ok) {
                showToast("Item deleted");
                fetchStats();
                if (currentQuery.length > 0) {
                    performSearch(currentQuery, currentFilter);
                } else {
                    loadRecentItems();
                }
            } else {
                showToast("Failed to delete item");
            }
        } catch (err) {
            console.error("Delete error:", err);
            showToast("Error connecting to daemon");
        }
    }

    function showToast(msg) {
        toast.textContent = msg;
        toast.classList.remove("hidden");
        setTimeout(() => {
            toast.classList.add("hidden");
        }, 2200);
    }

    let lastFocusedBeforeModal = null;

    function getFocusableModalElements() {
        return Array.from(
            modalIngest.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')
        ).filter(el => !el.disabled && el.offsetParent !== null);
    }

    function trapModalFocus(e) {
        if (e.key !== "Tab") return;
        const focusable = getFocusableModalElements();
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];

        if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
        }
    }

    function openModal() {
        lastFocusedBeforeModal = document.activeElement;
        modalIngest.classList.remove("hidden");
        titleManuallyEdited = false;
        if (extraFields) {
            extraFields.classList.add("hidden");
            if (btnToggleExtra) {
                btnToggleExtra.textContent = "+ Add tags, notes, or context (optional)";
            }
        }
        if (inputPayload) {
            inputPayload.focus();
        }
        updateLiveDetection();
        modalIngest.addEventListener("keydown", trapModalFocus);
    }

    function closeModal() {
        modalIngest.classList.add("hidden");
        modalIngest.removeEventListener("keydown", trapModalFocus);
        if (lastFocusedBeforeModal) {
            lastFocusedBeforeModal.focus();
            lastFocusedBeforeModal = null;
        }
    }

    function getReadingTime(text) {
        if (!text) return { words: 0, timeStr: "0 min read" };
        const words = text.trim().split(/\s+/).filter(Boolean).length;
        const minutes = Math.max(1, Math.round(words / 200));
        return {
            words,
            timeStr: `~${minutes} min read · ${words.toLocaleString()} words`
        };
    }

    function formatInline(str) {
        let safe = escapeHtml(str);
        safe = safe.replace(/`([^`]+)`/g, '<code>$1</code>');
        safe = safe.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
        return safe;
    }

    function renderArticleContent(rawText) {
        if (!rawText) return "";
        const lines = rawText.split("\n");
        let html = "";
        let inCodeBlock = false;
        let codeBuffer = [];
        let inList = false;

        for (let i = 0; i < lines.length; i++) {
            const line = lines[i];

            if (line.trim().startsWith("```")) {
                if (inCodeBlock) {
                    html += `<pre><code>${escapeHtml(codeBuffer.join("\n"))}</code></pre>`;
                    codeBuffer = [];
                    inCodeBlock = false;
                } else {
                    if (inList) { html += "</ul>"; inList = false; }
                    inCodeBlock = true;
                }
                continue;
            }

            if (inCodeBlock) {
                codeBuffer.push(line);
                continue;
            }

            const trimmed = line.trim();

            if (!trimmed) {
                if (inList) { html += "</ul>"; inList = false; }
                continue;
            }

            if (trimmed.startsWith("### ")) {
                if (inList) { html += "</ul>"; inList = false; }
                html += `<h3>${formatInline(trimmed.slice(4))}</h3>`;
            } else if (trimmed.startsWith("## ")) {
                if (inList) { html += "</ul>"; inList = false; }
                html += `<h2>${formatInline(trimmed.slice(3))}</h2>`;
            } else if (trimmed.startsWith("# ")) {
                if (inList) { html += "</ul>"; inList = false; }
                html += `<h2>${formatInline(trimmed.slice(2))}</h2>`;
            } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ") || /^\d+\.\s/.test(trimmed)) {
                if (!inList) { html += "<ul>"; inList = true; }
                const itemText = trimmed.replace(/^[-*]\s+|\d+\.\s+/, "");
                html += `<li>${formatInline(itemText)}</li>`;
            } else if (trimmed.startsWith("> ")) {
                if (inList) { html += "</ul>"; inList = false; }
                html += `<blockquote>${formatInline(trimmed.slice(2))}</blockquote>`;
            } else {
                if (inList) { html += "</ul>"; inList = false; }
                html += `<p>${formatInline(line)}</p>`;
            }
        }

        if (inCodeBlock) {
            html += `<pre><code>${escapeHtml(codeBuffer.join("\n"))}</code></pre>`;
        }
        if (inList) {
            html += "</ul>";
        }

        return html;
    }

    function trapReaderFocus(e) {
        if (e.key !== "Tab" || !modalReader) return;
        const focusable = Array.from(
            modalReader.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')
        ).filter(el => !el.disabled && el.offsetParent !== null);
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];

        if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
        }
    }

    function openReader(item) {
        if (!item || !modalReader) return;
        currentReaderItem = item;
        lastFocusedBeforeModal = document.activeElement;

        readerTitle.textContent = item.title || "Untitled";

        const originSep = modalReader.querySelector(".reader-origin-sep");

        if (item.source_url) {
            try {
                const host = new URL(item.source_url).hostname.replace(/^www\./, "");
                readerDomain.textContent = host;
                readerDomain.href = item.source_url;
                readerDomain.classList.remove("hidden");
                if (originSep) originSep.classList.remove("hidden");
            } catch (_) {
                readerDomain.textContent = item.source_url;
                readerDomain.href = item.source_url;
                readerDomain.classList.remove("hidden");
            }
            if (btnReaderVisit) {
                btnReaderVisit.href = item.source_url;
                btnReaderVisit.classList.remove("hidden");
            }
        } else {
            readerDomain.classList.add("hidden");
            if (originSep) originSep.classList.add("hidden");
            if (btnReaderVisit) btnReaderVisit.classList.add("hidden");
        }

        const dateVal = item.created_at ? new Date(item.created_at) : new Date();
        readerDate.textContent = `Saved ${dateVal.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}`;

        const textToDisplay = item.raw_content || (item.type !== "bookmark" ? item.payload : "");

        if (textToDisplay && textToDisplay.trim().length > 0) {
            readerContent.innerHTML = renderArticleContent(textToDisplay);
            readerStats.textContent = getReadingTime(textToDisplay).timeStr;
            readerContent.classList.remove("hidden");
            readerEmpty.classList.add("hidden");
        } else if (item.source_url) {
            readerStats.textContent = "Uncached";
            readerContent.classList.add("hidden");
            readerEmpty.classList.remove("hidden");
            if (btnReaderScrape) {
                btnReaderScrape.disabled = false;
                btnReaderScrape.textContent = "Fetch Offline Content Now";
            }
        } else {
            readerContent.innerHTML = `<p>${escapeHtml(item.payload)}</p>`;
            readerStats.textContent = getReadingTime(item.payload).timeStr;
            readerContent.classList.remove("hidden");
            readerEmpty.classList.add("hidden");
        }

        modalReader.classList.remove("hidden");
        modalReader.addEventListener("keydown", trapReaderFocus);
        if (btnReaderClose) btnReaderClose.focus();
        touchItem(item.id);
    }

    function closeReader() {
        if (!modalReader) return;
        modalReader.classList.add("hidden");
        modalReader.removeEventListener("keydown", trapReaderFocus);
        currentReaderItem = null;
        if (lastFocusedBeforeModal) {
            lastFocusedBeforeModal.focus();
            lastFocusedBeforeModal = null;
        }
    }

    if (btnReaderClose) {
        btnReaderClose.addEventListener("click", closeReader);
    }

    if (modalReader) {
        modalReader.addEventListener("click", (e) => {
            if (e.target === modalReader) {
                closeReader();
            }
        });
    }

    if (btnReaderCopy) {
        btnReaderCopy.addEventListener("click", () => {
            if (!currentReaderItem) return;
            const content = currentReaderItem.raw_content || currentReaderItem.payload || "";
            if (content) {
                copyToClipboard(content, currentReaderItem.id);
            }
        });
    }

    if (btnReaderScrape) {
        btnReaderScrape.addEventListener("click", async () => {
            if (!currentReaderItem) return;
            btnReaderScrape.disabled = true;
            btnReaderScrape.textContent = "Fetching offline content...";
            try {
                const res = await fetch(`/api/items/${currentReaderItem.id}/scrape`, { method: "POST" });
                if (res.ok) {
                    showToast("Offline content fetch initiated...");
                    let attempts = 0;
                    const poll = setInterval(async () => {
                        attempts++;
                        try {
                            const r = await fetch(`/api/items/${currentReaderItem.id}`);
                            if (r.ok) {
                                const updated = await r.json();
                                if (updated.raw_content) {
                                    clearInterval(poll);
                                    currentReaderItem.raw_content = updated.raw_content;
                                    openReader(currentReaderItem);
                                    showToast("Offline cache ready!");
                                    return;
                                }
                            }
                        } catch (_) {}
                        if (attempts >= 6) {
                            clearInterval(poll);
                            btnReaderScrape.disabled = false;
                            btnReaderScrape.textContent = "Retry Fetch";
                            showToast("Fetch timed out or site blocked scraping");
                        }
                    }, 1200);
                } else {
                    btnReaderScrape.disabled = false;
                    btnReaderScrape.textContent = "Retry Fetch";
                    showToast("Failed to queue fetch");
                }
            } catch (err) {
                btnReaderScrape.disabled = false;
                btnReaderScrape.textContent = "Retry Fetch";
                showToast("Connection error");
            }
        });
    }

    function escapeHtml(str) {
        if (!str) return "";
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }
});
