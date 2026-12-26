// Amber - Background Service Worker

const API_BASE = "http://127.0.0.1:7474";

const AI_CHAT_PATTERNS = [
  "https://chatgpt.com/*",
  "https://chat.openai.com/*",
  "https://claude.ai/*",
  "https://gemini.google.com/*"
];

// Check if a URL cannot be scripted (browser internal pages, webstore, etc.)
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

// Function injected into tab to extract text selection across DOM and inputs
function extractSelectionFromPage() {
  let text = "";
  if (window.getSelection) {
    text = window.getSelection().toString();
  }
  if (!text && document.activeElement) {
    const el = document.activeElement;
    if (el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && el.type === "text")) {
      text = el.value.substring(el.selectionStart, el.selectionEnd);
    }
  }
  return text ? text.trim() : "";
}

// Function injected into AI chat tabs to extract conversation turns as Markdown
function extractAiChatFromPage() {
  const MAX_CHARS = 40000;
  const turns = [];

  const roleNodes = document.querySelectorAll("[data-message-author-role]");
  if (roleNodes.length > 0) {
    roleNodes.forEach((node) => {
      const role = (node.getAttribute("data-message-author-role") || "message").trim();
      const label = role.toLowerCase() === "user" ? "User" : "Assistant";
      const text = (node.innerText || "").trim();
      if (text) turns.push(`### ${label}\n\n${text}`);
    });
  }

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

  if (turns.length === 0) {
    const root = document.querySelector("main") || document.body;
    const raw = root ? (root.innerText || "").trim() : "";
    return raw.slice(0, MAX_CHARS);
  }

  return turns.join("\n\n---\n\n").slice(0, MAX_CHARS);
}

// Injects an in-page toast notification directly on the active web page
function showToastInTab(tabId, message, color = "#f5a623") {
  if (!tabId) return;
  chrome.scripting.executeScript({
    target: { tabId: tabId },
    func: (msg, borderColor) => {
      if (window.__amberToastTimers) {
        clearTimeout(window.__amberToastTimers.fadeTimer);
        clearTimeout(window.__amberToastTimers.removeTimer);
      }
      let toast = document.getElementById("amber-inpage-toast");
      if (!toast) {
        toast = document.createElement("div");
        toast.id = "amber-inpage-toast";
        toast.style.cssText = `
          position: fixed;
          top: 24px;
          right: 24px;
          z-index: 2147483647;
          background: #0a0a0b;
          color: #f2f1ec;
          border: 1px solid rgba(255, 255, 255, 0.12);
          border-left: 4px solid ${borderColor};
          padding: 10px 16px;
          border-radius: 6px;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          font-size: 13px;
          font-weight: 600;
          box-shadow: 0 8px 24px rgba(0,0,0,0.75);
          pointer-events: none;
          opacity: 0;
          transform: translateY(-10px);
          transition: opacity 0.2s ease, transform 0.2s ease;
        `;
        document.body.appendChild(toast);
      }
      toast.style.borderLeftColor = borderColor;
      toast.textContent = msg;
      requestAnimationFrame(() => {
        toast.style.opacity = "1";
        toast.style.transform = "translateY(0)";
      });
      const fadeTimer = setTimeout(() => {
        toast.style.opacity = "0";
        toast.style.transform = "translateY(-10px)";
        const removeTimer = setTimeout(() => {
          if (toast.parentNode) toast.remove();
        }, 300);
        window.__amberToastTimers = { fadeTimer: null, removeTimer };
      }, 2000);
      window.__amberToastTimers = { fadeTimer, removeTimer: null };
    },
    args: [message, color]
  }).catch(() => {});
}

// Setup context menus on install (clear first so reloads never trigger duplicate ID warnings)
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "save-selection",
      title: "Preserve selection in Amber",
      contexts: ["selection"]
    });

    chrome.contextMenus.create({
      id: "save-page",
      title: "Preserve page bookmark in Amber",
      contexts: ["page"]
    });

    chrome.contextMenus.create({
      id: "save-ai-chat",
      title: "Preserve AI chat thread in Amber",
      contexts: ["page"],
      documentUrlPatterns: AI_CHAT_PATTERNS
    });
  });
});

// Handle context menu clicks
chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === "save-selection" && info.selectionText) {
    await saveToAmber({
      type: "highlight",
      title: tab && tab.title ? `Quote from ${tab.title}` : "Saved Quote",
      payload: info.selectionText.trim(),
      source_url: tab && tab.url ? tab.url : null,
      auto_scrape: false
    }, "CLIP", tab ? tab.id : null, "Quote preserved in Amber");
  } else if (info.menuItemId === "save-ai-chat" && tab && tab.id) {
    await captureAiChatTab(tab);
  } else if (info.menuItemId === "save-page" && tab) {
    const restricted = isRestrictedUrl(tab.url);
    await saveToAmber({
      type: "bookmark",
      title: tab.title || tab.url,
      payload: tab.url,
      source_url: tab.url,
      auto_scrape: !restricted
    }, "BOOK", tab.id, "Bookmark preserved in Amber");
  }
});

async function captureAiChatTab(tab) {
  let transcript = "";
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: extractAiChatFromPage
    });
    if (results && results[0] && results[0].result) {
      transcript = results[0].result.trim();
    }
  } catch (err) {
    console.warn("Could not extract AI chat from tab:", err);
  }

  if (!transcript) {
    showToastInTab(tab.id, "No AI chat content found to preserve", "#d73a49");
    return;
  }

  const summary = transcript.replace(/^###\s*(User|Assistant)\s*/i, "").trim().slice(0, 220) || tab.url;
  await saveToAmber({
    type: "ai_chat",
    title: tab.title || "AI Chat Thread",
    payload: summary,
    raw_content: transcript,
    source_url: tab.url,
    tags: "ai-chat",
    auto_scrape: false
  }, "CHAT", tab.id, "AI chat thread preserved in Amber");
}

// Handle keyboard shortcut (Alt+S)
chrome.commands.onCommand.addListener(async (command) => {
  if (command === "quick-save") {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) return;

    const restricted = isRestrictedUrl(tab.url);
    let selectedText = "";

    if (!restricted) {
      try {
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: extractSelectionFromPage
        });
        if (results && results[0] && results[0].result) {
          selectedText = results[0].result.trim();
        }
      } catch (err) {
        console.warn("Could not extract selection from tab:", err);
      }
    }

    if (selectedText) {
      await saveToAmber({
        type: "highlight",
        title: tab.title ? `Quote from ${tab.title}` : "Saved Quote",
        payload: selectedText,
        source_url: tab.url,
        auto_scrape: false
      }, "CLIP", tab.id, "Quote preserved in Amber");
    } else if (isAiChatUrl(tab.url)) {
      await captureAiChatTab(tab);
    } else if (tab.url) {
      await saveToAmber({
        type: "bookmark",
        title: tab.title || tab.url,
        payload: tab.url,
        source_url: tab.url,
        auto_scrape: !restricted
      }, "BOOK", tab.id, "Bookmark preserved in Amber");
    }
  }
});

// Save to local daemon with badge feedback and in-page toast
async function saveToAmber(data, badgeText = "OK", tabId = null, toastMessage = "Preserved in Amber") {
  try {
    const res = await fetch(`${API_BASE}/api/ingest`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data)
    });

    if (res.ok) {
      const color = (badgeText === "CLIP" || badgeText === "CHAT") ? "#f5a623" : "#8fbf9f";
      flashBadge(badgeText, color);
      if (tabId) {
        showToastInTab(tabId, toastMessage, color);
      }
    } else {
      flashBadge("ERR", "#d73a49");
      if (tabId) {
        showToastInTab(tabId, "Failed to preserve in Amber", "#d73a49");
      }
    }
  } catch (err) {
    console.error("Failed to connect to Amber daemon:", err);
    flashBadge("OFF", "#8b949e");
    if (tabId) {
      showToastInTab(tabId, "Amber daemon offline", "#8b949e");
    }
  }
}

// Flash badge text for quick visual feedback
function flashBadge(text, color) {
  chrome.action.setBadgeText({ text: text });
  chrome.action.setBadgeBackgroundColor({ color: color });

  setTimeout(() => {
    chrome.action.setBadgeText({ text: "" });
  }, 2200);
}
