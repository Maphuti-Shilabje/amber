/**
 * Amber - Local-First Offline Syntax Highlighter
 * Zero external CDN dependencies. Designed for Amber dark obsidian/amber palette.
 */

(function () {
    const KEYWORDS_PYTHON = new Set([
        "and", "as", "assert", "async", "await", "break", "class", "continue",
        "def", "del", "elif", "else", "except", "finally", "for", "from",
        "global", "if", "import", "in", "is", "lambda", "nonlocal", "not",
        "or", "pass", "raise", "return", "try", "while", "with", "yield"
    ]);

    const KEYWORDS_JS = new Set([
        "async", "await", "break", "case", "catch", "class", "const", "continue",
        "debugger", "default", "delete", "do", "else", "export", "extends",
        "finally", "for", "function", "if", "import", "in", "instanceof", "let",
        "new", "return", "super", "switch", "this", "throw", "try", "typeof",
        "var", "void", "while", "with", "yield"
    ]);

    const KEYWORDS_SQL = new Set([
        "select", "from", "where", "insert", "into", "update", "delete", "create",
        "table", "drop", "alter", "join", "inner", "left", "right", "outer",
        "on", "group", "by", "order", "asc", "desc", "having", "limit", "offset",
        "as", "and", "or", "not", "null", "is", "in", "values", "distinct",
        "union", "all", "case", "when", "then", "end", "begin", "commit"
    ]);

    const KEYWORDS_DOCKER = new Set([
        "from", "run", "cmd", "label", "maintainer", "expose", "env", "add",
        "copy", "entrypoint", "volume", "user", "workdir", "arg", "onbuild",
        "stopsignal", "healthcheck", "shell"
    ]);

    const BASH_COMMANDS = new Set([
        "sudo", "docker", "git", "python", "python3", "pip", "pipx", "amber",
        "amber-server", "npm", "npx", "yarn", "pnpm", "node", "cargo", "rustc",
        "go", "systemctl", "journalctl", "service", "curl", "wget", "tar", "gzip",
        "gunzip", "zip", "unzip", "ssh", "scp", "rsync", "grep", "rg", "find",
        "awk", "sed", "cat", "echo", "ls", "cd", "mkdir", "rm", "cp", "mv",
        "touch", "chmod", "chown", "kill", "pkill", "ps", "top", "htop", "source",
        "export", "alias", "source", "source", "sh", "bash", "zsh", "fish"
    ]);

    function escapeHtml(str) {
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function detectLanguage(code, item) {
        if (!item) return "bash";
        if (item.type === "command") return "bash";

        const text = `${item.title || ""} ${item.tags || ""} ${item.context || ""}`.toLowerCase();
        if (text.includes("python") || text.includes(".py") || text.includes("venv")) return "python";
        if (text.includes("javascript") || text.includes("typescript") || text.includes(".js") || text.includes(".ts") || text.includes("node")) return "javascript";
        if (text.includes("sql") || text.includes("postgres") || text.includes("sqlite") || text.includes("query")) return "sql";
        if (text.includes("docker") || text.includes("dockerfile")) return "docker";
        if (text.includes("json")) return "json";
        if (text.includes("yaml") || text.includes("yml")) return "yaml";
        if (text.includes("rust") || text.includes("cargo")) return "rust";
        if (text.includes("go") || text.includes("golang")) return "go";

        // Heuristics on code itself
        const trimmed = code.trim();
        if (trimmed.startsWith("{") || trimmed.startsWith("[")) return "json";
        if (/^\s*(FROM|RUN|CMD|COPY)\s+/i.test(trimmed)) return "docker";
        if (/^\s*(SELECT|INSERT|UPDATE|DELETE|CREATE TABLE)\s+/i.test(trimmed)) return "sql";
        if (/^\s*(def |import |from |class |async def )/m.test(trimmed)) return "python";
        if (/^\s*(const |let |function |import |export )/m.test(trimmed)) return "javascript";

        return "bash";
    }

    function highlightBash(code) {
        const tokens = [];
        // Tokenizer regex matching strings, flags, variables, operators, words, and comments
        const regex = /(#.*$)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(\$\{[a-zA-Z0-9_]+\}|\$[a-zA-Z0-9_]+)|(--?[a-zA-Z0-9_-]+(?:=[^\s"']*)?)|(&&|\|\||[|;><&]+)|([a-zA-Z0-9_.-]+)|(\s+)|(.)/gm;

        let match;
        let isFirstWordInChain = true;

        while ((match = regex.exec(code)) !== null) {
            const [
                full,
                comment,
                string,
                variable,
                flag,
                operator,
                word,
                whitespace,
                other
            ] = match;

            if (comment) {
                tokens.push(`<span class="token token-comment">${escapeHtml(comment)}</span>`);
            } else if (string) {
                tokens.push(`<span class="token token-string">${escapeHtml(string)}</span>`);
                isFirstWordInChain = false;
            } else if (variable) {
                tokens.push(`<span class="token token-variable">${escapeHtml(variable)}</span>`);
                isFirstWordInChain = false;
            } else if (flag) {
                tokens.push(`<span class="token token-flag">${escapeHtml(flag)}</span>`);
                isFirstWordInChain = false;
            } else if (operator) {
                tokens.push(`<span class="token token-operator">${escapeHtml(operator)}</span>`);
                if (operator.includes("&") || operator.includes("|") || operator.includes(";")) {
                    isFirstWordInChain = true;
                }
            } else if (word) {
                const lower = word.toLowerCase();
                if (isFirstWordInChain || BASH_COMMANDS.has(lower)) {
                    tokens.push(`<span class="token token-command">${escapeHtml(word)}</span>`);
                    isFirstWordInChain = false;
                } else if (/^\d+$/.test(word)) {
                    tokens.push(`<span class="token token-number">${escapeHtml(word)}</span>`);
                } else {
                    tokens.push(escapeHtml(word));
                }
            } else if (whitespace) {
                tokens.push(whitespace);
                if (whitespace.includes("\n")) {
                    isFirstWordInChain = true;
                }
            } else if (other) {
                tokens.push(escapeHtml(other));
            }
        }

        return tokens.join("");
    }

    function highlightGeneric(code, lang) {
        const tokens = [];
        let kwSet = KEYWORDS_JS;
        if (lang === "python") kwSet = KEYWORDS_PYTHON;
        else if (lang === "sql") kwSet = KEYWORDS_SQL;
        else if (lang === "docker") kwSet = KEYWORDS_DOCKER;

        const regex = /(\/\*[\s\S]*?\*\/|\/\/.*$|#.*$)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|(\b\d+(?:\.\d+)?\b)|(\b[a-zA-Z_]\w*\b)|([{}()\[\];,.<>:=+\-*\/%&|^!~?]+)|(\s+)|(.)/gm;

        let match;
        while ((match = regex.exec(code)) !== null) {
            const [
                full,
                comment,
                string,
                number,
                word,
                punct,
                whitespace,
                other
            ] = match;

            if (comment) {
                tokens.push(`<span class="token token-comment">${escapeHtml(comment)}</span>`);
            } else if (string) {
                tokens.push(`<span class="token token-string">${escapeHtml(string)}</span>`);
            } else if (number) {
                tokens.push(`<span class="token token-number">${escapeHtml(number)}</span>`);
            } else if (word) {
                const lower = word.toLowerCase();
                if (kwSet.has(lower)) {
                    tokens.push(`<span class="token token-keyword">${escapeHtml(word)}</span>`);
                } else if (lower === "true" || lower === "false" || lower === "none" || lower === "null") {
                    tokens.push(`<span class="token token-boolean">${escapeHtml(word)}</span>`);
                } else {
                    tokens.push(escapeHtml(word));
                }
            } else if (punct) {
                tokens.push(`<span class="token token-operator">${escapeHtml(punct)}</span>`);
            } else if (whitespace) {
                tokens.push(whitespace);
            } else if (other) {
                tokens.push(escapeHtml(other));
            }
        }

        return tokens.join("");
    }

    function highlight(code, item) {
        if (!code) return "";
        const lang = detectLanguage(code, item);
        if (lang === "bash") {
            return `<code class="language-bash">${highlightBash(code)}</code>`;
        }
        return `<code class="language-${lang}">${highlightGeneric(code, lang)}</code>`;
    }

    window.AmberHighlighter = {
        highlight: highlight,
        detectLanguage: detectLanguage,
        escapeHtml: escapeHtml
    };
})();
