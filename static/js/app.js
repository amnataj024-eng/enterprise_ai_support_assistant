(() => {
  "use strict";

  const MAX_CHARS = 4000;
  const STORE_KEY = "support-assistant-session-v1";

  const $ = (id) => document.getElementById(id);
  const log = $("log");
  const form = $("composer");
  const input = $("input");
  const sendBtn = $("send");
  const counter = $("counter");
  const banner = $("banner");
  const bannerText = $("bannerText");

  const STARTERS = [
    ["Track an order", "Where is my order and when will it arrive?"],
    ["Request a refund", "I'd like a refund for a recent purchase."],
    ["Can't sign in", "I can't log in to my account. What should I do?"],
    ["Billing question", "I think I was charged twice this month."],
  ];

  let history = [];   // [{role, content}] – sent to the backend with each request
  let pending = false;
  let inner = null;   // container inside #log

  /* ---------- Markdown (safe: escape first, then format) ---------- */

  function escapeHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function inline(escaped) {
    return escaped
      .replace(/`([^`\n]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\s][^*\n]*?)\*(?!\*)/g, "$1<em>$2</em>")
      .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g,
               '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  }

  function renderMarkdown(src) {
    const lines = src.replace(/\r\n?/g, "\n").split("\n");
    let html = "";
    let para = [];
    let list = null;

    const flushPara = () => {
      if (para.length) {
        html += "<p>" + para.map((l) => inline(escapeHtml(l))).join("<br>") + "</p>";
        para = [];
      }
    };
    const flushList = () => {
      if (list) {
        html += `<${list.type}>` +
          list.items.map((x) => "<li>" + inline(escapeHtml(x)) + "</li>").join("") +
          `</${list.type}>`;
        list = null;
      }
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];

      if (/^```/.test(line)) {
        flushPara(); flushList();
        const code = [];
        i++;
        while (i < lines.length && !/^```\s*$/.test(lines[i])) { code.push(lines[i]); i++; }
        html += "<pre><code>" + escapeHtml(code.join("\n")) + "</code></pre>";
        continue;
      }

      if (!line.trim()) { flushPara(); flushList(); continue; }

      const heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) {
        flushPara(); flushList();
        const tag = heading[1].length <= 2 ? "h3" : "h4";
        html += `<${tag}>` + inline(escapeHtml(heading[2])) + `</${tag}>`;
        continue;
      }

      const ul = line.match(/^\s*[-*•]\s+(.*)$/);
      const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
      if (ul || ol) {
        flushPara();
        const type = ul ? "ul" : "ol";
        if (list && list.type !== type) flushList();
        if (!list) list = { type, items: [] };
        list.items.push((ul || ol)[1]);
        continue;
      }

      flushList();
      para.push(line);
    }
    flushPara(); flushList();
    return html;
  }

  /* ---------- UI helpers ---------- */

  function ensureInner() {
    if (!inner) {
      log.innerHTML = "";
      inner = document.createElement("div");
      inner.className = "log-inner";
      log.appendChild(inner);
    }
    return inner;
  }

  function scrollToBottom() { log.scrollTop = log.scrollHeight; }

  function appendMessage(role, text) {
    const wrap = document.createElement("div");
    wrap.className = `msg ${role}`;
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    if (role === "assistant") bubble.innerHTML = renderMarkdown(text);
    else bubble.textContent = text;
    wrap.appendChild(bubble);
    ensureInner().appendChild(wrap);
    scrollToBottom();
    return wrap;
  }

  let typingEl = null;
  function showTyping() {
    typingEl = document.createElement("div");
    typingEl.className = "msg assistant";
    typingEl.setAttribute("aria-label", "Assistant is typing");
    typingEl.innerHTML = '<div class="typing"><span></span><span></span><span></span></div>';
    ensureInner().appendChild(typingEl);
    scrollToBottom();
  }
  function hideTyping() {
    if (typingEl) { typingEl.remove(); typingEl = null; }
  }

  function showBanner(message, kind = "error") {
    bannerText.textContent = message;
    banner.classList.toggle("warn", kind === "warn");
    banner.hidden = false;
  }
  function hideBanner() { banner.hidden = true; }

  function setPending(value) {
    pending = value;
    sendBtn.disabled = value;
    input.setAttribute("aria-busy", String(value));
  }

  function updateCount() { $("msgCount").textContent = String(history.length); }

  function resizeInput() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
  }

  function updateCounter() {
    const n = input.value.length;
    if (n > 3500) {
      counter.hidden = false;
      counter.textContent = `${n} / ${MAX_CHARS}`;
      counter.classList.toggle("over", n > MAX_CHARS);
    } else {
      counter.hidden = true;
    }
  }

  function showWelcome() {
    inner = null;
    log.innerHTML = "";
    const box = document.createElement("div");
    box.className = "welcome";
    box.innerHTML =
      "<h2>How can we help today?</h2>" +
      "<p>Ask about orders, accounts, billing or technical problems. " +
      "Include details like an order number or error message to get a faster answer.</p>";
    const grid = document.createElement("div");
    grid.className = "starters";
    STARTERS.forEach(([title, prompt]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "starter";
      b.innerHTML = `<strong>${escapeHtml(title)}</strong><span>${escapeHtml(prompt)}</span>`;
      b.addEventListener("click", () => sendMessage(prompt));
      grid.appendChild(b);
    });
    box.appendChild(grid);
    log.appendChild(box);
  }

  /* ---------- Persistence (per browser tab) ---------- */

  function save() {
    try { sessionStorage.setItem(STORE_KEY, JSON.stringify(history)); } catch (_) { /* storage unavailable */ }
  }
  function load() {
    try {
      const raw = sessionStorage.getItem(STORE_KEY);
      const data = raw ? JSON.parse(raw) : [];
      if (Array.isArray(data)) {
        return data.filter((m) => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string");
      }
    } catch (_) { /* ignore corrupt data */ }
    return [];
  }

  /* ---------- Chat flow ---------- */

  async function sendMessage(raw) {
    if (pending) return;
    const text = (raw || "").trim();

    if (!text) { showBanner("Type a message before sending."); input.focus(); return; }
    if (text.length > MAX_CHARS) {
      showBanner(`Your message is ${text.length} characters. Please keep it under ${MAX_CHARS}.`);
      return;
    }

    hideBanner();
    input.value = "";
    resizeInput();
    updateCounter();

    const userEl = appendMessage("user", text);
    setPending(true);
    showTyping();

    try {
      const res = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, history }),
      });

      let data = null;
      try { data = await res.json(); } catch (_) { /* non-JSON error body */ }

      if (!res.ok) {
        const err = new Error((data && data.error) || `Request failed (HTTP ${res.status}).`);
        err.code = data && data.code;
        throw err;
      }

      hideTyping();
      history.push({ role: "user", content: text }, { role: "assistant", content: data.reply });
      save();
      updateCount();
      appendMessage("assistant", data.reply);
    } catch (err) {
      hideTyping();
      userEl.remove();               // the message never reached the model
      input.value = text;            // give it back so nothing is lost
      resizeInput();
      updateCounter();
      const offline = err instanceof TypeError;
      const kind = err.code === "missing_api_key" ? "warn" : "error";
      showBanner(offline ? "Can't reach the server. Check your connection and try again." : err.message, kind);
      if (!history.length && !inner.children.length) showWelcome();
    } finally {
      setPending(false);
      input.focus();
    }
  }

  function newSession() {
    history = [];
    save();
    updateCount();
    hideBanner();
    hideTyping();
    showWelcome();
    input.value = "";
    resizeInput();
    updateCounter();
    input.focus();
  }

  async function checkHealth() {
    const dot = $("statusDot");
    const label = $("statusLabel");
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      $("modelName").textContent = data.model || "–";
      if (data.api_key_configured) {
        dot.className = "dot ok"; label.textContent = "Ready";
      } else {
        dot.className = "dot warn"; label.textContent = "API key missing";
        showBanner("GROQ_API_KEY isn't set. Add it to the .env file and restart the server, then reload this page.", "warn");
      }
    } catch (_) {
      dot.className = "dot err"; label.textContent = "Offline";
      showBanner("Can't reach the server. Make sure it is running.");
    }
  }

  /* ---------- Wire up ---------- */

  form.addEventListener("submit", (e) => { e.preventDefault(); sendMessage(input.value); });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      sendMessage(input.value);
    }
  });
  input.addEventListener("input", () => { resizeInput(); updateCounter(); });

  $("newSession").addEventListener("click", newSession);
  $("bannerClose").addEventListener("click", hideBanner);

  history = load();
  updateCount();
  if (history.length) {
    history.forEach((m) => appendMessage(m.role, m.content));
  } else {
    showWelcome();
  }
  resizeInput();
  input.focus();
  checkHealth();
})();
