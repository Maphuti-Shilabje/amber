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
    const btnReaderPromote = document.getElementById("btn-reader-promote");
    const btnImportDocFile = document.getElementById("btn-import-doc-file");
    const inputDocFile = document.getElementById("input-doc-file");

    let currentReaderItem = null;

    // Process View & Form Modal elements
    const btnOpenProcess = document.getElementById("btn-open-process");
    const modalProcessView = document.getElementById("modal-process-view");
    const btnProcessViewClose = document.getElementById("btn-process-view-close");
    const btnProcessGuided = document.getElementById("btn-process-guided");
    const btnProcessHistory = document.getElementById("btn-process-history");
    const btnProcessCopyMd = document.getElementById("btn-process-copy-md");
    const btnProcessEdit = document.getElementById("btn-process-edit");
    const processViewMeta = document.getElementById("process-view-meta");
    const processViewTitle = document.getElementById("process-view-title");
    const processViewObjective = document.getElementById("process-view-objective");
    const processViewDescription = document.getElementById("process-view-description");
    const processViewPills = document.getElementById("process-view-pills");
    const processViewHistory = document.getElementById("process-view-history");
    const processHistoryList = document.getElementById("process-history-list");
    const processProgressWrap = document.getElementById("process-progress-wrap");
    const processProgressLabel = document.getElementById("process-progress-label");
    const processProgressFill = document.getElementById("process-progress-fill");
    const btnProcessResetProgress = document.getElementById("btn-process-reset-progress");
    const processViewPrereqs = document.getElementById("process-view-prereqs");
    const processViewWarnings = document.getElementById("process-view-warnings");
    const processViewSteps = document.getElementById("process-view-steps");
    const processGuidedStage = document.getElementById("process-guided-stage");
    const processViewSources = document.getElementById("process-view-sources");
    const processViewSourcesList = document.getElementById("process-view-sources-list");

    const modalProcessForm = document.getElementById("modal-process-form");
    const formProcess = document.getElementById("form-process");
    const btnCloseProcessForm = document.getElementById("btn-close-process-form");
    const btnCancelProcessForm = document.getElementById("btn-cancel-process-form");
    const btnSubmitProcess = document.getElementById("btn-submit-process");
    const processFormHeading = document.getElementById("process-form-heading");
    const procEditId = document.getElementById("proc-edit-id");
    const procSourceId = document.getElementById("proc-source-id");
    const procTitle = document.getElementById("proc-title");
    const procObjective = document.getElementById("proc-objective");
    const procStepsEditor = document.getElementById("proc-steps-editor");
    const btnAddStep = document.getElementById("btn-add-step");
    const btnToggleProcExtra = document.getElementById("btn-toggle-proc-extra");
    const procExtraFields = document.getElementById("proc-extra-fields");
    const procEnvironment = document.getElementById("proc-environment");
    const procCategory = document.getElementById("proc-category");
    const procTags = document.getElementById("proc-tags");
    const procDescription = document.getElementById("proc-description");
    const procPrereqs = document.getElementById("proc-prereqs");
    const procWarnings = document.getElementById("proc-warnings");

    let currentViewedProcess = null;
    let guidedMode = false;
    let guidedStepIndex = 0;
    const GUIDED_STORAGE_KEY = "amber_guided_progress_v1";

    function isAnyModalOpen() {
        return (
            !modalIngest.classList.contains("hidden") ||
            (modalReader && !modalReader.classList.contains("hidden")) ||
            (modalProcessView && !modalProcessView.classList.contains("hidden")) ||
            (modalProcessForm && !modalProcessForm.classList.contains("hidden"))
        );
    }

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
        const modalOpen = isAnyModalOpen();
        const inField = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);

        // Focus search with '/'
        if (e.key === "/" && document.activeElement !== searchInput && !modalOpen) {
            e.preventDefault();
            searchInput.focus();
            searchInput.select();
        }

        // Open quick ingest with 'i'
        if ((e.key === "i" || e.key === "I") && document.activeElement !== searchInput && !modalOpen && !inField) {
            e.preventDefault();
            openModal();
        }

        // Open new process form with 'p'
        if ((e.key === "p" || e.key === "P") && document.activeElement !== searchInput && !modalOpen && !inField) {
            e.preventDefault();
            openProcessForm(null);
        }

        // Open Reader view with 'r' when item selected in results
        if ((e.key === "r" || e.key === "R") && document.activeElement !== searchInput && !modalOpen && !inField) {
            if (selectedIndex >= 0 && selectedIndex < currentResults.length) {
                const sel = currentResults[selectedIndex];
                e.preventDefault();
                if (sel.record_kind === "process" || sel.type === "process") {
                    openProcessView(sel.id);
                } else {
                    openReader(sel);
                }
            }
        }

        // Clear or close active modal with Esc
        if (e.key === "Escape") {
            if (modalProcessForm && !modalProcessForm.classList.contains("hidden")) {
                closeProcessForm();
            } else if (modalReader && !modalReader.classList.contains("hidden")) {
                closeReader();
            } else if (modalProcessView && !modalProcessView.classList.contains("hidden")) {
                closeProcessView();
            } else if (!modalIngest.classList.contains("hidden")) {
                closeModal();
            } else if (searchInput.value) {
                searchInput.value = "";
                currentQuery = "";
                btnClearSearch.classList.add("hidden");
                loadRecentItems();
            }
        }

        // Guided Process View keyboard navigation
        if (
            modalProcessView &&
            !modalProcessView.classList.contains("hidden") &&
            (!modalReader || modalReader.classList.contains("hidden")) &&
            (!modalProcessForm || modalProcessForm.classList.contains("hidden")) &&
            guidedMode &&
            currentViewedProcess &&
            !inField
        ) {
            const steps = currentViewedProcess.steps || [];
            if (e.key === "ArrowRight" && steps.length > 0) {
                e.preventDefault();
                guidedStepIndex = Math.min(guidedStepIndex + 1, steps.length - 1);
                renderProcessBody();
                return;
            }
            if (e.key === "ArrowLeft" && steps.length > 0) {
                e.preventDefault();
                guidedStepIndex = Math.max(guidedStepIndex - 1, 0);
                renderProcessBody();
                return;
            }
            if ((e.key === "c" || e.key === "C") && steps[guidedStepIndex] && steps[guidedStepIndex].command) {
                e.preventDefault();
                copyToClipboard(steps[guidedStepIndex].command.trim(), null);
                return;
            }
        }

        if (modalOpen) return;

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
        if (itemType === "process") {
            url += `&scope=processes`;
        } else if (!itemType) {
            url += `&scope=all`;
        } else {
            url += `&scope=knowledge&type=${encodeURIComponent(itemType)}`;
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
        try {
            if (currentFilter === "process") {
                const res = await fetch("/api/processes?limit=25");
                const data = await res.json();
                currentResults = (data.processes || []).map(p => ({
                    ...p,
                    record_kind: "process",
                    type: "process"
                }));
            } else if (!currentFilter) {
                const [itemsRes, procsRes] = await Promise.all([
                    fetch("/api/items?limit=20"),
                    fetch("/api/processes?limit=10")
                ]);
                const itemsData = await itemsRes.json();
                const procsData = await procsRes.json();
                const normItems = (itemsData.items || []).map(i => ({ ...i, record_kind: "knowledge" }));
                const normProcs = (procsData.processes || []).map(p => ({
                    ...p,
                    record_kind: "process",
                    type: "process"
                }));
                currentResults = [...normItems, ...normProcs]
                    .sort((a, b) => (b.updated_at || b.created_at || 0) - (a.updated_at || a.created_at || 0))
                    .slice(0, 25);
            } else {
                const res = await fetch(`/api/items?limit=20&type=${encodeURIComponent(currentFilter)}`);
                const data = await res.json();
                currentResults = (data.items || []).map(i => ({ ...i, record_kind: "knowledge" }));
            }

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
            const procCount = data.total_processes || 0;
            const label = procCount > 0
                ? `${data.total_items} records · ${procCount} ${procCount === 1 ? "process" : "processes"}`
                : `${data.total_items} memory records`;
            if (statsText) {
                statsText.textContent = label;
            } else if (statsCounter) {
                statsCounter.textContent = label;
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
            const isProcess = item.record_kind === "process" || item.type === "process";
            const card = document.createElement("div");
            card.className = `result-card ${isHero ? "hero-card" : ""} ${idx === selectedIndex ? "selected" : ""}`;
            card.dataset.index = idx;

            if (isProcess) {
                const tags = item.tags ? item.tags.split(",").map(t => `<span class="tag-item">${escapeHtml(t.trim())}</span>`).join("") : "";
                const stepCount = item.step_count != null ? item.step_count : (item.steps ? item.steps.length : 0);
                let stepPreviewHtml = "";
                if (item.steps && item.steps.length > 0) {
                    const previewLines = item.steps.slice(0, 2).map(s => `
                        <div class="process-step-preview-line">
                            <span class="process-step-preview-num">${s.step_order}.</span>
                            <span>${escapeHtml(s.command || s.title || s.instruction)}</span>
                        </div>
                    `).join("");
                    stepPreviewHtml = `<div class="process-step-preview">${previewLines}</div>`;
                }

                const openBtnHtml = isHero
                    ? `<button class="btn-card-action btn-hero-action btn-open-proc" data-id="${item.id}">Open <span class="action-keycap">↵</span></button>`
                    : `<button class="btn-card-action btn-reader-pill btn-open-proc" data-id="${item.id}">Open ↵</button>`;

                card.innerHTML = `
                    <div class="result-header">
                        <div class="result-title-area">
                            ${isHero ? `<span class="hero-badge">Direct Answer</span>` : ""}
                            <span class="type-badge type-process">process</span>
                            <span class="result-title">${escapeHtml(item.title)}</span>
                        </div>
                        <div class="result-actions">
                            ${openBtnHtml}
                            <button class="btn-card-action btn-delete" data-id="${item.id}">Delete ×</button>
                        </div>
                    </div>

                    <div class="process-card-objective">${escapeHtml(item.objective || "")}</div>
                    ${stepPreviewHtml}

                    <div class="result-footer">
                        <div class="meta-tags">
                            <span class="tag-item">${stepCount} ${stepCount === 1 ? "step" : "steps"}</span>
                            ${item.category ? `<span class="tag-item">${escapeHtml(item.category)}</span>` : ""}
                            ${tags}
                            ${item.environment ? `<span class="dim">${escapeHtml(item.environment)}</span>` : ""}
                        </div>
                        <div class="meta-usage">
                            <span class="dim">v${item.version || 1}${item.use_count > 0 ? ` · Used ${item.use_count}x` : ""}</span>
                        </div>
                    </div>
                `;

                const openProcBtn = card.querySelector(".btn-open-proc");
                if (openProcBtn) {
                    openProcBtn.addEventListener("click", (e) => {
                        e.stopPropagation();
                        openProcessView(item.id);
                    });
                }

                const deleteBtn = card.querySelector(".btn-delete");
                if (deleteBtn) {
                    let confirmTimer = null;
                    deleteBtn.addEventListener("click", (e) => {
                        e.stopPropagation();
                        if (deleteBtn.classList.contains("confirming")) {
                            clearTimeout(confirmTimer);
                            deleteProcess(item.id);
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

                card.addEventListener("click", () => {
                    const sel = window.getSelection();
                    if (sel && sel.toString().trim().length > 0) return;
                    selectedIndex = idx;
                    updateCardSelection();
                });

                card.addEventListener("dblclick", () => {
                    openProcessView(item.id);
                });

                resultsContainer.appendChild(card);
                return;
            }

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
            const isDocument = item.type === "document";
            const canRead = hasOfflineContent || isDocument || item.type === "bookmark" || item.type === "note" || item.type === "highlight";

            let chunkMatchPill = "";
            if (item.matched_heading || item.matched_page) {
                const parts = [];
                if (item.matched_heading) parts.push(item.matched_heading);
                if (item.matched_page) parts.push(`p.${item.matched_page}`);
                chunkMatchPill = `<span class="matched-chunk-pill">${escapeHtml(parts.join(" · "))}</span>`;
            }

            let actionButtons = "";
            if (isHero) {
                if (isDocument) {
                    actionButtons += `<button class="btn-card-action btn-hero-action btn-reader" data-id="${item.id}">Read <span class="action-keycap">↵</span></button>`;
                } else {
                    if (canRead && (item.type === "bookmark" || hasOfflineContent)) {
                        actionButtons += `<button class="btn-card-action btn-reader btn-reader-pill" data-id="${item.id}">Reader</button>`;
                    }
                    if (isCode || isHighlight || item.type === "note" || item.type === "ai_chat") {
                        actionButtons += `<button class="btn-card-action btn-hero-action btn-copy" data-id="${item.id}">Copy <span class="action-keycap">↵</span></button>`;
                    } else if (item.source_url) {
                        actionButtons += `<a href="${escapeHtml(item.source_url)}" target="_blank" class="btn-card-action btn-hero-action btn-visit" data-id="${item.id}">Visit <span class="action-keycap">↵</span></a>`;
                    }
                }
            } else {
                if (canRead && (isDocument || item.type === "bookmark" || hasOfflineContent)) {
                    actionButtons += `<button class="btn-card-action btn-reader" data-id="${item.id}">Reader</button>`;
                }
                if (isCode || isHighlight || item.type === "note" || item.type === "ai_chat") {
                    actionButtons += `<button class="btn-card-action btn-copy" data-id="${item.id}">Copy ↵</button>`;
                }
                if (item.source_url && !isDocument) {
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
                        ${chunkMatchPill}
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
        if (item.record_kind === "process" || item.type === "process") {
            openProcessView(item.id);
            return;
        }
        if (item.type === "document") {
            openReader(item);
            return;
        }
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

    const modalFocusStack = [];

    function pushModalFocus() {
        modalFocusStack.push(document.activeElement);
    }

    function popModalFocus() {
        const prev = modalFocusStack.pop();
        if (prev && typeof prev.focus === "function") {
            prev.focus();
        }
    }

    function createFocusTrap(modalEl) {
        return function (e) {
            if (e.key !== "Tab" || !modalEl) return;
            const focusable = Array.from(
                modalEl.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')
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
        };
    }

    const trapIngestFocus = createFocusTrap(modalIngest);
    const trapReaderFocus = createFocusTrap(modalReader);
    const trapProcessViewFocus = createFocusTrap(modalProcessView);
    const trapProcessFormFocus = createFocusTrap(modalProcessForm);

    function openModal() {
        pushModalFocus();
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
        modalIngest.addEventListener("keydown", trapIngestFocus);
    }

    function closeModal() {
        modalIngest.classList.add("hidden");
        modalIngest.removeEventListener("keydown", trapIngestFocus);
        popModalFocus();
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

    function openReader(item) {
        if (!item || !modalReader) return;
        currentReaderItem = item;
        pushModalFocus();

        readerTitle.textContent = item.title || "Untitled";

        const originSep = modalReader.querySelector(".reader-origin-sep");
        const isWebUrl = Boolean(item.source_url && /^https?:\/\//i.test(item.source_url));

        if (isWebUrl) {
            try {
                const host = new URL(item.source_url).hostname.replace(/^www\./, "");
                readerDomain.textContent = host;
            } catch (_) {
                readerDomain.textContent = item.source_url;
            }
            readerDomain.setAttribute("href", item.source_url);
            readerDomain.classList.remove("hidden");
            if (originSep) originSep.classList.remove("hidden");
            if (btnReaderVisit) {
                btnReaderVisit.href = item.source_url;
                btnReaderVisit.classList.remove("hidden");
            }
        } else if (item.source_url) {
            const baseName = item.source_url.split("/").pop() || item.source_url;
            readerDomain.textContent = baseName;
            readerDomain.removeAttribute("href");
            readerDomain.classList.remove("hidden");
            if (originSep) originSep.classList.remove("hidden");
            if (btnReaderVisit) btnReaderVisit.classList.add("hidden");
        } else {
            readerDomain.removeAttribute("href");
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
        } else if (isWebUrl) {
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
        popModalFocus();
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

    if (btnReaderPromote) {
        btnReaderPromote.addEventListener("click", () => {
            if (!currentReaderItem) return;
            const srcItem = currentReaderItem;
            closeReader();
            openProcessForm(null, srcItem);
        });
    }

    if (btnImportDocFile && inputDocFile) {
        btnImportDocFile.addEventListener("click", () => inputDocFile.click());
        inputDocFile.addEventListener("change", () => {
            const file = inputDocFile.files && inputDocFile.files[0];
            if (!file) return;
            const reader = new FileReader();
            btnImportDocFile.disabled = true;
            btnImportDocFile.textContent = "Importing...";
            reader.onload = async () => {
                try {
                    const res = await fetch("/api/documents/import", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            filename: file.name,
                            content_base64: reader.result,
                            title: (inputTitle && inputTitle.value.trim()) || null,
                            tags: (inputTags && inputTags.value.trim()) || null,
                            notes: (inputNotes && inputNotes.value.trim()) || null
                        })
                    });
                    if (res.ok) {
                        const doc = await res.json();
                        showToast(`Imported '${doc.title}' (${doc.chunk_count} chunks)`);
                        closeModal();
                        formIngest.reset();
                        fetchStats();
                        loadRecentItems();
                    } else {
                        const err = await res.json().catch(() => ({}));
                        showToast(err.detail || "Failed to import document");
                    }
                } catch (err) {
                    console.error("Doc import error:", err);
                    showToast("Error importing document");
                } finally {
                    inputDocFile.value = "";
                    btnImportDocFile.disabled = false;
                    btnImportDocFile.textContent = "Import File (.md/.txt/.pdf)";
                }
            };
            reader.readAsDataURL(file);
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

    // -------------------------------------------------------------------------
    // V2 Process View, Create/Edit & Delete
    // -------------------------------------------------------------------------
    async function deleteProcess(processId) {
        try {
            const res = await fetch(`/api/processes/${processId}`, { method: "DELETE" });
            if (res.ok) {
                showToast("Process deleted (linked sources preserved)");
                fetchStats();
                if (currentQuery.length > 0) {
                    performSearch(currentQuery, currentFilter);
                } else {
                    loadRecentItems();
                }
            } else {
                showToast("Failed to delete process");
            }
        } catch (err) {
            console.error("Delete process error:", err);
            showToast("Error connecting to daemon");
        }
    }

    function formatProcessMarkdown(proc) {
        const lines = [`# ${proc.title}`, "", `**Objective:** ${proc.objective}`];
        if (proc.description) lines.push("", proc.description);
        if (proc.environment) lines.push("", `**Environment:** ${proc.environment}`);
        if (proc.prerequisites && proc.prerequisites.length) {
            lines.push("", "## Prerequisites");
            proc.prerequisites.forEach(p => lines.push(`- ${p}`));
        }
        if (proc.warnings && proc.warnings.length) {
            lines.push("", "## Warnings");
            proc.warnings.forEach(w => lines.push(`- ${w}`));
        }
        lines.push("", "## Steps");
        (proc.steps || []).forEach(s => {
            const heading = s.title ? `**${s.title}** — ` : "";
            lines.push("", `${s.step_order}. ${heading}${s.instruction}`);
            if (s.command) {
                lines.push("```bash", s.command, "```");
            }
            if (s.expected_result) lines.push(`   - Expected: ${s.expected_result}`);
            if (s.validation) lines.push(`   - Validate: ${s.validation}`);
            if (s.warning) lines.push(`   - Warning: ${s.warning}`);
            if (s.recovery) lines.push(`   - Recovery: ${s.recovery}`);
        });
        return lines.join("\n");
    }

    function _readAllGuidedProgress() {
        try {
            const raw = localStorage.getItem(GUIDED_STORAGE_KEY);
            return raw ? JSON.parse(raw) : {};
        } catch (_) {
            return {};
        }
    }

    function loadProcessProgress(proc) {
        if (!proc) return new Set();
        const all = _readAllGuidedProgress();
        const entry = all[proc.id];
        if (!entry || entry.version !== (proc.version || 1)) {
            return new Set();
        }
        return new Set(Array.isArray(entry.completed) ? entry.completed : []);
    }

    function saveProcessProgress(proc, completedSet) {
        if (!proc) return;
        try {
            const all = _readAllGuidedProgress();
            all[proc.id] = {
                version: proc.version || 1,
                completed: Array.from(completedSet)
            };
            localStorage.setItem(GUIDED_STORAGE_KEY, JSON.stringify(all));
        } catch (_) {}
    }

    function toggleStepDone(proc, stepOrder) {
        const done = loadProcessProgress(proc);
        if (done.has(stepOrder)) {
            done.delete(stepOrder);
        } else {
            done.add(stepOrder);
        }
        saveProcessProgress(proc, done);
        renderProcessBody();
    }

    function resetProcessProgress(proc) {
        if (!proc) return;
        saveProcessProgress(proc, new Set());
        guidedStepIndex = 0;
        renderProcessBody();
        showToast("Checklist progress reset");
    }

    function renderProcessBody() {
        const proc = currentViewedProcess;
        if (!proc) return;
        const steps = proc.steps || [];
        const completed = loadProcessProgress(proc);

        // Progress bar
        if (processProgressWrap && steps.length > 0) {
            const doneCount = steps.filter(s => completed.has(s.step_order)).length;
            const pct = Math.round((doneCount / steps.length) * 100);
            processProgressWrap.classList.remove("hidden");
            processProgressFill.style.width = `${pct}%`;
            if (doneCount === steps.length) {
                processProgressLabel.textContent = `All ${steps.length} steps completed`;
                processProgressLabel.classList.add("all-done");
            } else {
                processProgressLabel.textContent = `${doneCount} / ${steps.length} steps completed`;
                processProgressLabel.classList.remove("all-done");
            }
        } else if (processProgressWrap) {
            processProgressWrap.classList.add("hidden");
        }

        // Toggle Guided button active styling
        if (btnProcessGuided) {
            btnProcessGuided.classList.toggle("btn-process-guided-active", guidedMode);
            btnProcessGuided.textContent = guidedMode ? "All Steps" : "Guided";
        }

        if (guidedMode && steps.length > 0) {
            guidedStepIndex = Math.max(0, Math.min(guidedStepIndex, steps.length - 1));
            processViewSteps.classList.add("hidden");
            processGuidedStage.classList.remove("hidden");

            const step = steps[guidedStepIndex];
            const isDone = completed.has(step.step_order);
            const isLast = guidedStepIndex === steps.length - 1;

            let cmdBlock = "";
            if (step.command) {
                const highlighted = window.AmberHighlighter
                    ? window.AmberHighlighter.highlight(step.command.trim(), { type: "command" })
                    : escapeHtml(step.command.trim());
                cmdBlock = `
                    <div class="process-step-cmd-wrap">
                        <div class="payload-box">${highlighted}</div>
                        <button type="button" class="btn-step-copy">Copy</button>
                    </div>
                `;
            }

            const metaLines = [];
            if (step.expected_result) metaLines.push(`<div><strong>Expected:</strong> ${escapeHtml(step.expected_result)}</div>`);
            if (step.validation) metaLines.push(`<div><strong>Validate:</strong> ${escapeHtml(step.validation)}</div>`);
            if (step.warning) metaLines.push(`<div class="process-step-meta-warn"><strong>Warning:</strong> ${escapeHtml(step.warning)}</div>`);
            if (step.recovery) metaLines.push(`<div><strong>Recovery:</strong> ${escapeHtml(step.recovery)}</div>`);

            const dotsHtml = steps.map((s, idx) => {
                const cls = [
                    "process-guided-dot",
                    idx === guidedStepIndex ? "active" : "",
                    completed.has(s.step_order) ? "done" : ""
                ].filter(Boolean).join(" ");
                return `<button type="button" class="${cls}" data-step-idx="${idx}" title="Jump to step ${s.step_order}">${completed.has(s.step_order) ? "✓" : s.step_order}</button>`;
            }).join("");

            processGuidedStage.innerHTML = `
                <div class="process-guided-card">
                    <div class="process-guided-kicker">
                        <span>Step ${step.step_order} of ${steps.length}${isDone ? " · Completed" : ""}</span>
                        <span class="process-guided-hints">← / → navigate${step.command ? " · c copy" : ""}</span>
                    </div>
                    <div class="process-step-header">
                        <button type="button" class="process-step-num process-step-num-btn" title="Toggle step completed">${isDone ? "✓" : step.step_order}</button>
                        <span class="process-step-title">${escapeHtml(step.title || `Step ${step.step_order}`)}</span>
                    </div>
                    <div class="process-step-instruction">${escapeHtml(step.instruction)}</div>
                    ${cmdBlock}
                    ${metaLines.length ? `<div class="process-step-meta">${metaLines.join("")}</div>` : ""}
                </div>
                <div class="process-guided-nav">
                    <button type="button" id="btn-guided-prev" class="btn btn-secondary" ${guidedStepIndex === 0 ? "disabled" : ""}>← Previous</button>
                    <div class="process-guided-dots">${dotsHtml}</div>
                    <button type="button" id="btn-guided-next" class="btn btn-primary">${isLast ? "Complete Run ✓" : "Mark Done & Next →"}</button>
                </div>
            `;

            const copyBtn = processGuidedStage.querySelector(".btn-step-copy");
            if (copyBtn && step.command) {
                copyBtn.addEventListener("click", () => copyToClipboard(step.command.trim(), null));
            }
            const toggleBtn = processGuidedStage.querySelector(".process-step-num-btn");
            if (toggleBtn) {
                toggleBtn.addEventListener("click", () => toggleStepDone(proc, step.step_order));
            }
            const prevBtn = processGuidedStage.querySelector("#btn-guided-prev");
            if (prevBtn) {
                prevBtn.addEventListener("click", () => {
                    guidedStepIndex = Math.max(0, guidedStepIndex - 1);
                    renderProcessBody();
                });
            }
            const nextBtn = processGuidedStage.querySelector("#btn-guided-next");
            if (nextBtn) {
                nextBtn.addEventListener("click", () => {
                    const updated = loadProcessProgress(proc);
                    updated.add(step.step_order);
                    saveProcessProgress(proc, updated);
                    if (!isLast) {
                        guidedStepIndex += 1;
                    } else {
                        showToast(`Completed all steps for '${proc.title}'`);
                    }
                    renderProcessBody();
                });
            }
            processGuidedStage.querySelectorAll(".process-guided-dot").forEach((dot) => {
                dot.addEventListener("click", () => {
                    guidedStepIndex = parseInt(dot.dataset.stepIdx, 10) || 0;
                    renderProcessBody();
                });
            });
            return;
        }

        // Standard All Steps mode with interactive checklist circles
        processGuidedStage.classList.add("hidden");
        processViewSteps.classList.remove("hidden");
        processViewSteps.innerHTML = "";

        steps.forEach((step) => {
            const isDone = completed.has(step.step_order);
            const card = document.createElement("div");
            card.className = `process-step-card${isDone ? " completed" : ""}`;

            let cmdBlock = "";
            if (step.command) {
                const highlighted = window.AmberHighlighter
                    ? window.AmberHighlighter.highlight(step.command.trim(), { type: "command" })
                    : escapeHtml(step.command.trim());
                cmdBlock = `
                    <div class="process-step-cmd-wrap">
                        <div class="payload-box">${highlighted}</div>
                        <button type="button" class="btn-step-copy">Copy</button>
                    </div>
                `;
            }

            const metaLines = [];
            if (step.expected_result) metaLines.push(`<div><strong>Expected:</strong> ${escapeHtml(step.expected_result)}</div>`);
            if (step.validation) metaLines.push(`<div><strong>Validate:</strong> ${escapeHtml(step.validation)}</div>`);
            if (step.warning) metaLines.push(`<div class="process-step-meta-warn"><strong>Warning:</strong> ${escapeHtml(step.warning)}</div>`);
            if (step.recovery) metaLines.push(`<div><strong>Recovery:</strong> ${escapeHtml(step.recovery)}</div>`);

            card.innerHTML = `
                <div class="process-step-header">
                    <button type="button" class="process-step-num process-step-num-btn" title="Mark step done">${isDone ? "✓" : step.step_order}</button>
                    <span class="process-step-title">${escapeHtml(step.title || `Step ${step.step_order}`)}</span>
                </div>
                <div class="process-step-instruction">${escapeHtml(step.instruction)}</div>
                ${cmdBlock}
                ${metaLines.length ? `<div class="process-step-meta">${metaLines.join("")}</div>` : ""}
            `;

            const toggleBtn = card.querySelector(".process-step-num-btn");
            if (toggleBtn) {
                toggleBtn.addEventListener("click", () => toggleStepDone(proc, step.step_order));
            }
            const copyBtn = card.querySelector(".btn-step-copy");
            if (copyBtn && step.command) {
                copyBtn.addEventListener("click", () => {
                    copyToClipboard(step.command.trim(), null);
                });
            }

            processViewSteps.appendChild(card);
        });
    }

    async function loadProcessHistoryPanel() {
        if (!currentViewedProcess || !processHistoryList) return;
        const proc = currentViewedProcess;
        processHistoryList.innerHTML = `<div class="dim">Loading revisions...</div>`;
        try {
            const res = await fetch(`/api/processes/${proc.id}/revisions`);
            if (!res.ok) {
                processHistoryList.innerHTML = `<div class="dim">Could not load revision history.</div>`;
                return;
            }
            const data = await res.json();
            const revs = data.revisions || [];
            if (revs.length === 0) {
                processHistoryList.innerHTML = `<div class="dim">No revisions recorded yet.</div>`;
                return;
            }
            processHistoryList.innerHTML = "";
            revs.forEach((rev) => {
                const isCurrent = rev.version === proc.version;
                const dt = rev.created_at
                    ? new Date(rev.created_at).toLocaleString("en-US", {
                          month: "short",
                          day: "numeric",
                          hour: "2-digit",
                          minute: "2-digit"
                      })
                    : "";
                const row = document.createElement("div");
                row.className = "process-history-row";
                row.innerHTML = `
                    <div class="process-history-meta">
                        <span class="process-history-ver">v${rev.version}${isCurrent ? `<span class="current-tag">current</span>` : ""}</span>
                        <span class="process-history-note">${escapeHtml(rev.change_note || "Revision")} · ${rev.step_count} ${rev.step_count === 1 ? "step" : "steps"}${dt ? ` · ${dt}` : ""}</span>
                    </div>
                    ${isCurrent ? "" : `<button type="button" class="btn-reader-action btn-restore-rev">Restore</button>`}
                `;
                const restoreBtn = row.querySelector(".btn-restore-rev");
                if (restoreBtn) {
                    restoreBtn.addEventListener("click", async () => {
                        restoreBtn.disabled = true;
                        restoreBtn.textContent = "Restoring...";
                        try {
                            const r = await fetch(`/api/processes/${proc.id}/revisions/${rev.version}/restore`, {
                                method: "POST"
                            });
                            if (r.ok) {
                                const restored = await r.json();
                                showToast(`Restored v${rev.version} as v${restored.version}`);
                                if (processViewHistory) processViewHistory.classList.add("hidden");
                                await openProcessView(proc.id);
                                fetchStats();
                                if (currentQuery.length > 0) {
                                    performSearch(currentQuery, currentFilter);
                                } else {
                                    loadRecentItems();
                                }
                            } else {
                                showToast("Failed to restore revision");
                                restoreBtn.disabled = false;
                                restoreBtn.textContent = "Restore";
                            }
                        } catch (_) {
                            showToast("Connection error");
                            restoreBtn.disabled = false;
                            restoreBtn.textContent = "Restore";
                        }
                    });
                }
                processHistoryList.appendChild(row);
            });
        } catch (_) {
            processHistoryList.innerHTML = `<div class="dim">Error loading history.</div>`;
        }
    }

    async function openProcessView(processId) {
        if (!modalProcessView) return;
        try {
            const res = await fetch(`/api/processes/${processId}?include_sources=true`);
            if (!res.ok) {
                showToast("Could not load process");
                return;
            }
            const proc = await res.json();
            currentViewedProcess = proc;
            guidedMode = false;
            guidedStepIndex = 0;
            const wasHidden = modalProcessView.classList.contains("hidden");
            if (wasHidden) {
                pushModalFocus();
            }
            if (processViewHistory) processViewHistory.classList.add("hidden");

            const steps = proc.steps || [];
            processViewMeta.textContent = `v${proc.version || 1} · ${steps.length} ${steps.length === 1 ? "step" : "steps"}`;
            processViewTitle.textContent = proc.title;
            processViewObjective.textContent = proc.objective;

            if (proc.description) {
                processViewDescription.textContent = proc.description;
                processViewDescription.classList.remove("hidden");
            } else {
                processViewDescription.classList.add("hidden");
            }

            // Metadata pills
            const pills = [];
            if (proc.category) pills.push(`<span class="process-pill">${escapeHtml(proc.category)}</span>`);
            if (proc.environment) pills.push(`<span class="process-pill">${escapeHtml(proc.environment)}</span>`);
            if (proc.tags) {
                proc.tags.split(",").map(t => t.trim()).filter(Boolean).forEach(t => {
                    pills.push(`<span class="process-pill">#${escapeHtml(t)}</span>`);
                });
            }
            processViewPills.innerHTML = pills.join("");

            // Prerequisites
            if (proc.prerequisites && proc.prerequisites.length > 0) {
                processViewPrereqs.innerHTML = `
                    <div class="process-callout-title">Prerequisites</div>
                    <ul>${proc.prerequisites.map(p => `<li>${escapeHtml(p)}</li>`).join("")}</ul>
                `;
                processViewPrereqs.classList.remove("hidden");
            } else {
                processViewPrereqs.classList.add("hidden");
            }

            // Global warnings
            if (proc.warnings && proc.warnings.length > 0) {
                processViewWarnings.innerHTML = `
                    <div class="process-callout-title">Warnings</div>
                    <ul>${proc.warnings.map(w => `<li>${escapeHtml(w)}</li>`).join("")}</ul>
                `;
                processViewWarnings.classList.remove("hidden");
            } else {
                processViewWarnings.classList.add("hidden");
            }

            // Render progress bar & step cards (or guided stage)
            renderProcessBody();

            // Linked Original Sources -> click to open in Offline Reader View
            const sources = proc.sources || [];
            if (sources.length > 0) {
                processViewSourcesList.innerHTML = "";
                sources.forEach((src) => {
                    const btn = document.createElement("button");
                    btn.type = "button";
                    btn.className = "process-source-chip";
                    btn.innerHTML = `
                        <span class="process-source-main">
                            <span class="type-badge type-${escapeHtml(src.type)}">${escapeHtml(src.type)}</span>
                            <span>${escapeHtml(src.title)}</span>
                        </span>
                        <span class="process-source-rel">${escapeHtml(src.relationship || "source")} ↗</span>
                    `;
                    btn.addEventListener("click", async () => {
                        try {
                            const r = await fetch(`/api/items/${src.item_id}`);
                            if (r.ok) {
                                const fullItem = await r.json();
                                openReader(fullItem);
                            } else {
                                showToast("Source item not found");
                            }
                        } catch (_) {
                            showToast("Could not load source item");
                        }
                    });
                    processViewSourcesList.appendChild(btn);
                });
                processViewSources.classList.remove("hidden");
            } else {
                processViewSources.classList.add("hidden");
            }

            modalProcessView.classList.remove("hidden");
            modalProcessView.removeEventListener("keydown", trapProcessViewFocus);
            modalProcessView.addEventListener("keydown", trapProcessViewFocus);
            if (btnProcessViewClose) btnProcessViewClose.focus();

            // Record usage in background
            fetch(`/api/processes/${processId}/touch`, { method: "POST" }).catch(() => {});
        } catch (err) {
            console.error("Open process error:", err);
            showToast("Error loading process");
        }
    }

    function closeProcessView() {
        if (!modalProcessView) return;
        modalProcessView.classList.add("hidden");
        modalProcessView.removeEventListener("keydown", trapProcessViewFocus);
        currentViewedProcess = null;
        popModalFocus();
    }

    function addProcessStepRow(stepData = {}) {
        if (!procStepsEditor) return;
        const idx = procStepsEditor.children.length + 1;
        const hasDetails = Boolean(
            stepData.expected_result || stepData.validation || stepData.warning || stepData.recovery
        );
        const row = document.createElement("div");
        row.className = "proc-step-row";
        row.innerHTML = `
            <div class="proc-step-row-top">
                <span class="proc-step-row-label">Step ${idx}</span>
                <button type="button" class="btn-remove-step" title="Remove step">Remove ×</button>
            </div>
            <input type="text" class="proc-step-title-input" placeholder="Step heading (optional)" value="${escapeHtml(stepData.title || "")}">
            <textarea class="proc-step-instruction-input" rows="2" placeholder="Instruction (required)" required>${escapeHtml(stepData.instruction || "")}</textarea>
            <input type="text" class="proc-step-cmd-input" placeholder="Command or snippet (optional)" value="${escapeHtml(stepData.command || "")}">
            <button type="button" class="btn-toggle-extra btn-toggle-step-details">${hasDetails ? "− Hide step details" : "+ Step details (expected, validate, warning, recovery)"}</button>
            <div class="proc-step-extra-wrap${hasDetails ? "" : " hidden"}">
                <div class="proc-step-extra-grid">
                    <input type="text" class="proc-step-expected-input" placeholder="Expected result (optional)" value="${escapeHtml(stepData.expected_result || "")}">
                    <input type="text" class="proc-step-validation-input" placeholder="Validation check (optional)" value="${escapeHtml(stepData.validation || "")}">
                    <input type="text" class="proc-step-warning-input" placeholder="Step warning (optional)" value="${escapeHtml(stepData.warning || "")}">
                    <input type="text" class="proc-step-recovery-input" placeholder="Recovery / rollback (optional)" value="${escapeHtml(stepData.recovery || "")}">
                </div>
            </div>
        `;

        const toggleDetailsBtn = row.querySelector(".btn-toggle-step-details");
        const extraWrap = row.querySelector(".proc-step-extra-wrap");
        if (toggleDetailsBtn && extraWrap) {
            toggleDetailsBtn.addEventListener("click", () => {
                const isHidden = extraWrap.classList.toggle("hidden");
                toggleDetailsBtn.textContent = isHidden
                    ? "+ Step details (expected, validate, warning, recovery)"
                    : "− Hide step details";
            });
        }

        const rmBtn = row.querySelector(".btn-remove-step");
        rmBtn.addEventListener("click", () => {
            if (procStepsEditor.children.length <= 1) {
                showToast("A process needs at least one step");
                return;
            }
            row.remove();
            Array.from(procStepsEditor.children).forEach((child, i) => {
                const lbl = child.querySelector(".proc-step-row-label");
                if (lbl) lbl.textContent = `Step ${i + 1}`;
            });
        });

        procStepsEditor.appendChild(row);
    }

    function openProcessForm(existingProc = null, sourceItem = null) {
        if (!modalProcessForm) return;
        pushModalFocus();
        formProcess.reset();
        procStepsEditor.innerHTML = "";
        if (procSourceId) procSourceId.value = "";

        if (existingProc) {
            processFormHeading.textContent = "Edit Process";
            procEditId.value = existingProc.id;
            procTitle.value = existingProc.title || "";
            procObjective.value = existingProc.objective || "";
            procEnvironment.value = existingProc.environment || "";
            procCategory.value = existingProc.category || "";
            procTags.value = existingProc.tags || "";
            procDescription.value = existingProc.description || "";
            procPrereqs.value = (existingProc.prerequisites || []).join("\n");
            procWarnings.value = (existingProc.warnings || []).join("\n");

            const steps = existingProc.steps && existingProc.steps.length ? existingProc.steps : [{}];
            steps.forEach(s => addProcessStepRow(s));

            const hasExtra = existingProc.environment || existingProc.category || existingProc.tags ||
                existingProc.description || (existingProc.prerequisites && existingProc.prerequisites.length) ||
                (existingProc.warnings && existingProc.warnings.length);
            if (hasExtra) {
                procExtraFields.classList.remove("hidden");
                btnToggleProcExtra.textContent = "− Hide additional options";
            } else {
                procExtraFields.classList.add("hidden");
                btnToggleProcExtra.textContent = "+ Add environment, prerequisites, warnings, or tags (optional)";
            }
        } else {
            processFormHeading.textContent = sourceItem ? "Promote Source to Process" : "New Process";
            procEditId.value = "";
            if (sourceItem) {
                if (procSourceId) procSourceId.value = sourceItem.id;
                procTitle.value = sourceItem.title || "";
                procTags.value = sourceItem.tags || "";
            }
            addProcessStepRow({});
            procExtraFields.classList.add("hidden");
            btnToggleProcExtra.textContent = "+ Add environment, prerequisites, warnings, or tags (optional)";
        }

        modalProcessForm.classList.remove("hidden");
        modalProcessForm.removeEventListener("keydown", trapProcessFormFocus);
        modalProcessForm.addEventListener("keydown", trapProcessFormFocus);
        procTitle.focus();
    }

    function closeProcessForm() {
        if (!modalProcessForm) return;
        modalProcessForm.classList.add("hidden");
        modalProcessForm.removeEventListener("keydown", trapProcessFormFocus);
        popModalFocus();
    }

    if (btnOpenProcess) {
        btnOpenProcess.addEventListener("click", () => openProcessForm(null));
    }
    if (btnProcessViewClose) {
        btnProcessViewClose.addEventListener("click", closeProcessView);
    }
    if (modalProcessView) {
        modalProcessView.addEventListener("click", (e) => {
            if (e.target === modalProcessView) closeProcessView();
        });
    }
    if (btnProcessGuided) {
        btnProcessGuided.addEventListener("click", () => {
            if (!currentViewedProcess) return;
            guidedMode = !guidedMode;
            if (guidedMode) {
                const steps = currentViewedProcess.steps || [];
                const done = loadProcessProgress(currentViewedProcess);
                const firstPending = steps.findIndex(s => !done.has(s.step_order));
                guidedStepIndex = firstPending >= 0 ? firstPending : 0;
            }
            renderProcessBody();
        });
    }
    if (btnProcessHistory && processViewHistory) {
        btnProcessHistory.addEventListener("click", () => {
            if (!currentViewedProcess) return;
            const nowHidden = processViewHistory.classList.toggle("hidden");
            if (!nowHidden) {
                loadProcessHistoryPanel();
            }
        });
    }
    if (btnProcessResetProgress) {
        btnProcessResetProgress.addEventListener("click", () => {
            if (currentViewedProcess) resetProcessProgress(currentViewedProcess);
        });
    }
    if (btnProcessCopyMd) {
        btnProcessCopyMd.addEventListener("click", () => {
            if (!currentViewedProcess) return;
            copyToClipboard(formatProcessMarkdown(currentViewedProcess), null);
        });
    }
    if (btnProcessEdit) {
        btnProcessEdit.addEventListener("click", () => {
            if (!currentViewedProcess) return;
            const procToEdit = currentViewedProcess;
            closeProcessView();
            openProcessForm(procToEdit);
        });
    }

    if (btnCloseProcessForm) btnCloseProcessForm.addEventListener("click", closeProcessForm);
    if (btnCancelProcessForm) btnCancelProcessForm.addEventListener("click", closeProcessForm);
    if (modalProcessForm) {
        modalProcessForm.addEventListener("click", (e) => {
            if (e.target === modalProcessForm) closeProcessForm();
        });
    }
    if (btnAddStep) {
        btnAddStep.addEventListener("click", () => addProcessStepRow({}));
    }
    if (btnToggleProcExtra && procExtraFields) {
        btnToggleProcExtra.addEventListener("click", () => {
            const isHidden = procExtraFields.classList.toggle("hidden");
            btnToggleProcExtra.textContent = isHidden
                ? "+ Add environment, prerequisites, warnings, or tags (optional)"
                : "− Hide additional options";
        });
    }

    if (formProcess) {
        formProcess.addEventListener("submit", async (e) => {
            e.preventDefault();
            const titleVal = procTitle.value.trim();
            const objVal = procObjective.value.trim();
            if (!titleVal || !objVal) return;

            const stepRows = Array.from(procStepsEditor.querySelectorAll(".proc-step-row"));
            const steps = stepRows.map((row) => ({
                title: row.querySelector(".proc-step-title-input").value.trim() || null,
                instruction: row.querySelector(".proc-step-instruction-input").value.trim(),
                command: row.querySelector(".proc-step-cmd-input").value.trim() || null,
                expected_result: row.querySelector(".proc-step-expected-input").value.trim() || null,
                validation: row.querySelector(".proc-step-validation-input").value.trim() || null,
                warning: row.querySelector(".proc-step-warning-input").value.trim() || null,
                recovery: row.querySelector(".proc-step-recovery-input").value.trim() || null
            })).filter(s => s.instruction);

            if (steps.length === 0) {
                showToast("Add at least one step instruction");
                return;
            }

            const splitLines = (txt) => txt.split("\n").map(l => l.trim()).filter(Boolean);
            const prereqs = splitLines(procPrereqs.value);
            const warns = splitLines(procWarnings.value);

            const editId = procEditId.value.trim();
            const isEdit = Boolean(editId);

            const body = {
                title: titleVal,
                objective: objVal,
                steps,
                description: isEdit ? procDescription.value.trim() : (procDescription.value.trim() || null),
                environment: isEdit ? procEnvironment.value.trim() : (procEnvironment.value.trim() || null),
                category: isEdit ? procCategory.value.trim() : (procCategory.value.trim() || null),
                tags: isEdit ? procTags.value.trim() : (procTags.value.trim() || null),
                prerequisites: isEdit ? prereqs : (prereqs.length ? prereqs : null),
                warnings: isEdit ? warns : (warns.length ? warns : null)
            };

            const sourceId = procSourceId ? procSourceId.value.trim() : "";
            if (sourceId) {
                body.source_item_ids = [sourceId];
            }
            const url = isEdit ? `/api/processes/${editId}` : "/api/processes";
            const method = isEdit ? "PATCH" : "POST";
            if (isEdit) {
                body.replace_steps = true;
            }

            btnSubmitProcess.disabled = true;
            btnSubmitProcess.textContent = "Saving...";
            try {
                const res = await fetch(url, {
                    method,
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(body)
                });
                if (res.ok) {
                    const saved = await res.json();
                    showToast(editId ? `Updated: ${saved.title}` : `Created: ${saved.title}`);
                    closeProcessForm();
                    fetchStats();
                    if (currentQuery.length > 0) {
                        performSearch(currentQuery, currentFilter);
                    } else {
                        loadRecentItems();
                    }
                } else {
                    const errData = await res.json().catch(() => ({}));
                    showToast(errData.detail || "Failed to save process");
                }
            } catch (err) {
                console.error("Save process error:", err);
                showToast("Error connecting to daemon");
            } finally {
                btnSubmitProcess.disabled = false;
                btnSubmitProcess.innerHTML = `Save Process <span class="action-keycap">↵</span>`;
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
