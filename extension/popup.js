// Amber - Extension Popup Controller

const API_BASE = "http://127.0.0.1:7474";

function isRestrictedUrl(url) {
  if (!url) return true;
  const restrictedProtocols = [
    "chrome://",
    "chrome-extension://",
    "edge://",
    "brave://",
    "about:",
    "devtools://",
    "view-source:",
    "data:"
  ];
  if (restrictedProtocols.some(prefix => url.startsWith(prefix))) return true;
  if (url.includes("chromewebstore.google.com") || url.includes("chrome.google.com/webstore")) return true;
  return false;
}

function isAiChatUrl(url) {
  if (!url) return false;
  try {
    const host = new URL(url).hostname.toLowerCase();
    return (
      host === "chatgpt.com" ||
      host === "chat.openai.com" ||
      host === "claude.ai" ||
      host === "gemini.google.com"
    );
  } catch (_) {
    return false;
  }
}

// Injectable DOM extractor for AI chat threads (ChatGPT, Claude, Gemini)
function extractAiChatFromPage() {
  const MAX_CHARS = 40000;
  const turns = [];

  // 1. ChatGPT / OpenAI style attributes
  const roleNodes = document.querySelectorAll("[data-message-author-role]");
  if (roleNodes.length > 0) {
    roleNodes.forEach((node) => {
      const role = (node.getAttribute("data-message-author-role") || "message").trim();
      const label = role.toLowerCase() === "user" ? "User" : "Assistant";
      const text = (node.innerText || "").trim();
      if (text) turns.push(`### ${label}\n\n${text}`);
    });
  }

  // 2. Claude / Gemini / generic conversation containers
  if (turns.length === 0) {
    const selectors = [
      "[data-testid*='conversation-turn']",
      "[data-testid*='user-message'], .font-claude-message",
      "user-query, model-response",
      "message-content",
      "main article"
    ];
    for (const sel of selectors) {
      const nodes = document.querySelectorAll(sel);
      if (nodes.length > 0) {
        nodes.forEach((node, idx) => {
          const text = (node.innerText || "").trim();
          if (!text) return;
          const tag = (node.tagName || "").toLowerCase();
          const tid = (node.getAttribute("data-testid") || "").toLowerCase();
          let label = idx % 2 === 0 ? "User" : "Assistant";
          if (tag === "user-query" || tid.includes("user")) label = "User";
          if (tag === "model-response" || node.classList.contains("font-claude-message")) label = "Assistant";
          turns.push(`### ${label}\n\n${text}`);
        });
        if (turns.length > 0) break;
      }
    }
  }

  // 3. Clean fallback to main or body text
  if (turns.length === 0) {
    const root = document.querySelector("main") || document.body;
    const raw = root ? (root.innerText || "").trim() : "";
    return raw.slice(0, MAX_CHARS);
  }

  return turns.join("\n\n---\n\n").slice(0, MAX_CHARS);
}

document.addEventListener("DOMContentLoaded", async () => {
  const titleInput = document.getElementById("pop-title");
  const payloadInput = document.getElementById("pop-payload");
  const typeSelect = document.getElementById("pop-type");
  const tagsInput = document.getElementById("pop-tags");
  const btnCaptureChat = document.getElementById("btn-capture-chat");
  const form = document.getElementById("popup-form");
  const statusDiv = document.getElementById("pop-status");

  let currentTabId = null;
  let currentUrl = "";
  let capturedRawContent = null;

  function showStatus(msg, isError = false) {
    statusDiv.textContent = msg;
    statusDiv.style.color = isError ? "#f85149" : "#8fbf9f";
    statusDiv.classList.remove("hidden");
  }

  // Get active tab info
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab) {
      currentTabId = tab.id;
      currentUrl = tab.url || "";
      titleInput.value = tab.title || "";
      payloadInput.value = currentUrl;

      if (isAiChatUrl(currentUrl) && btnCaptureChat) {
        btnCaptureChat.classList.remove("hidden");
      }

      // Only attempt script injection on non-restricted pages
      if (!isRestrictedUrl(currentUrl)) {
        try {
          const results = await chrome.scripting.executeScript({
            target: { tabId: tab.id },
            func: () => window.getSelection().toString()
          });
          const selected = results && results[0] && results[0].result ? results[0].result.trim() : "";
          if (selected) {
            typeSelect.value = "highlight";
            payloadInput.value = selected;
            titleInput.value = `Quote from ${tab.title || "webpage"}`;
          }
        } catch (_) {
          // Ignore script restriction errors
        }
      }
    }
  } catch (err) {
    console.error("Tab query failed:", err);
  }

  async function ingestRecord(data) {
    try {
      const res = await fetch(`${API_BASE}/api/ingest`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data)
      });

      if (res.ok) {
        showStatus("Preserved in Amber");
        setTimeout(() => window.close(), 900);
      } else {
        showStatus("Failed to preserve", true);
      }
    } catch (_) {
      showStatus("Amber daemon offline", true);
    }
  }

  // One-click full AI chat thread capture
  if (btnCaptureChat) {
    btnCaptureChat.addEventListener("click", async () => {
      if (!currentTabId || isRestrictedUrl(currentUrl)) return;
      btnCaptureChat.disabled = true;
      btnCaptureChat.textContent = "Capturing transcript...";
      try {
        const results = await chrome.scripting.executeScript({
          target: { tabId: currentTabId },
          func: extractAiChatFromPage
        });
        const transcript = results && results[0] && results[0].result ? results[0].result.trim() : "";
        if (!transcript) {
          showStatus("No chat messages detected on page", true);
          btnCaptureChat.disabled = false;
          btnCaptureChat.textContent = "Capture Full AI Chat Thread";
          return;
        }
        capturedRawContent = transcript;
        typeSelect.value = "ai_chat";
        const firstLine = transcript.replace(/^###\s*(User|Assistant)\s*/i, "").trim().slice(0, 220);
        payloadInput.value = firstLine || currentUrl;
        const existingTags = tagsInput.value.trim();
        const tags = existingTags ? `${existingTags},ai-chat` : "ai-chat";

        await ingestRecord({
          type: "ai_chat",
          title: titleInput.value.trim() || "AI Chat Thread",
          payload: payloadInput.value.trim(),
          raw_content: capturedRawContent,
          source_url: currentUrl || null,
          tags,
          auto_scrape: false
        });
      } catch (err) {
        console.error("AI chat capture error:", err);
        showStatus("Failed to read chat thread", true);
      } finally {
        btnCaptureChat.disabled = false;
        btnCaptureChat.textContent = "Capture Full AI Chat Thread";
      }
    });
  }

  // Handle form submission
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const isRestricted = isRestrictedUrl(currentUrl);
    const data = {
      type: typeSelect.value,
      title: titleInput.value.trim(),
      payload: payloadInput.value.trim(),
      raw_content: capturedRawContent,
      source_url: currentUrl || null,
      tags: tagsInput.value.trim() || null,
      auto_scrape: !isRestricted && typeSelect.value === "bookmark" && !capturedRawContent
    };
    await ingestRecord(data);
  });
});
