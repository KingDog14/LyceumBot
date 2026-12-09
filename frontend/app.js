// Copyright (c) 2026 Король Дмитрий. All rights reserved.

const renderer = new marked.Renderer();
renderer.code = function(token) {
  let code = typeof token === 'object' ? token.text : token;
  let lang = typeof token === 'object' ? token.lang : arguments[1];
  
  if (lang === 'mermaid') {
    return `<div class="relative group my-4 bg-white rounded-lg border border-zinc-200 overflow-hidden mermaid-container" title="Нажмите, чтобы увеличить">
      <div class="mermaid p-4 overflow-x-auto flex justify-center cursor-pointer hover:bg-zinc-50 transition-colors">
        ${code}
      </div>
      <div class="absolute top-2 right-2 p-1.5 bg-zinc-100 rounded-md text-zinc-500 opacity-0 group-hover:opacity-100 transition-opacity z-10 shadow-sm pointer-events-none">
        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4"></path></svg>
      </div>
    </div>`;
  }
  
  const validLang = lang && hljs.getLanguage(lang) ? lang : 'plaintext';
  let highlighted = code;
  try { highlighted = hljs.highlight(code, { language: validLang }).value; } catch (e) {}
  const encodedCode = encodeURIComponent(code);
  
  return `<div class="relative group/code my-4">
    <pre class="hljs bg-[#1e293b] rounded-lg p-4 overflow-x-auto text-sm m-0"><code class="language-${validLang}">${highlighted}</code></pre>
    <button class="copy-code-btn absolute top-2 right-2 px-2 py-1 bg-zinc-700 hover:bg-zinc-600 rounded text-zinc-300 text-xs font-mono transition-opacity z-10 opacity-0 group-hover/code:opacity-100" data-code="${encodedCode}">Копировать</button>
  </div>`;
};
marked.use({ renderer });

// ГЛОБАЛЬНЫЙ ПЕРЕХВАТЧИК КЛИКОВ
document.addEventListener('click', (e) => {
  // 1. Копирование кода
  const btn = e.target.closest('.copy-code-btn');
  if (btn) {
    e.preventDefault();
    const code = decodeURIComponent(btn.dataset.code);
    navigator.clipboard.writeText(code).then(() => {
      const originalText = btn.innerText; btn.innerText = 'Скопировано!';
      setTimeout(() => btn.innerText = originalText, 2000);
    });
  }

  // 2. Открытие схемы по клику (с принудительным удалением ограничений ширины)
  const mermaidContainer = e.target.closest('.mermaid-container');
  if (mermaidContainer) {
    const svg = mermaidContainer.querySelector('svg');
    if (svg) {
      // Клонируем схему
      const clone = svg.cloneNode(true);
      
      // Убираем атрибуты, которые сжимают схему в 0 пикселей
      clone.removeAttribute('width');
      clone.removeAttribute('height');
      clone.style.maxWidth = 'none';
      clone.style.width = 'auto';
      clone.style.height = 'auto';

      // Если нет viewBox, создаем его на основе исходных размеров
      if (!clone.getAttribute('viewBox')) {
        const w = svg.getAttribute('width') || '800';
        const h = svg.getAttribute('height') || '600';
        clone.setAttribute('viewBox', `0 0 ${w.replace('px', '')} ${h.replace('px', '')}`);
      }
      
      window.dispatchEvent(new CustomEvent('open-diagram', { detail: { svg: clone.outerHTML } }));
    }
  }
});

const API = {
  async request(path, opts = {}) {
    const res = await fetch(`/api${path}`, {
      credentials: "include", headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
    if (!res.ok) { let msg = res.statusText; try { msg = (await res.json()).detail || msg; } catch {} throw new Error(msg); }
    return res.status === 204 ? null : res.json();
  },
  get: (p) => API.request(p), post: (p, body) => API.request(p, { method: "POST", body }), del: (p) => API.request(p, { method: "DELETE" }),
  async upload(path, file, { public: asPublic = false } = {}) {
    const res = await fetch(`/api${path}${asPublic ? '?public=true' : ''}`, { method: "POST", body: (() => { const fd = new FormData(); fd.append("file", file); return fd; })(), credentials: "include" });
    if (!res.ok) { let msg = "Upload failed"; try { msg = (await res.json()).detail || msg; } catch {} throw new Error(msg); }
    return res.json();
  },
  async *streamChat(message, { onSources, onStatus } = {}, signal) {
    const res = await fetch("/api/chat/stream", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message }), signal });
    if (!res.ok) throw new Error("Ошибка соединения");
    const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = "";
    while (true) {
      const { done, value } = await reader.read(); if (done) break;
      buf += dec.decode(value, { stream: true }); const parts = buf.split("\n\n"); buf = parts.pop();
      for (const block of parts) {
        if (!block.trim()) continue;
        let dataLine = ""; for (const line of block.split("\n")) { if (line.startsWith("data: ")) { dataLine = line.slice(6).trim(); break; } }
        if (!dataLine || dataLine === "[DONE]") return;
        try {
          const data = JSON.parse(dataLine);
          if (data.type === "sources" && onSources) onSources(data.docs);
          if (data.type === "status" && onStatus) onStatus(data.text);
          if (data.type === "chunk") yield data.text;
        } catch (e) {}
      }
    }
  }
};

function app() {
  return {
    loading: true, btnLoading: false, user: null,
    currentPath: window.location.hash.slice(1) || "/chat",
    showScrollBottom: false,
    
    // Состояние для просмотра схем
    diagramModal: { open: false, content: '', zoom: 1, panX: 0, panY: 0, dragging: false, startX: 0, startY: 0 },

    agentStep: 0, term1: "", term2: "", term3: "", term4: "", agentLoopRunning: false,

    isLoginMode: true, loginForm: { code: "" }, onboardForm: { name: "", role: "student" }, 
    showQRModal: false, confirmState: { open: false, title: "", text: "", confirmText: "", action: null },
    isMobile: /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent),
    isIOS: /iPad|iPhone|iPod/.test(navigator.userAgent) && !window.MSStream,
    deferredPrompt: null, html5QrCode: null,
    messages: [], chatInput: "", isGenerating: false, editingMsgIndex: null, editingText: "", abortController: null,
    docs: [], docSearch: "", uploadIsPublic: false, uploadProgress: 0, isDragging: false,
    docFilter: "all", docPage: 1, itemsPerPage: 10, previewModal: { open: false, title: "", content: "" },
    adminTab: "users", adminUsers: [], adminUserSearch: "", configForm: { system_prompt: "", max_context_chars: 120000 },
    toasts: [], toastId: 0,
    roleLabels: { student: "Ученик", teacher: "Учитель", parent: "Родитель", admin: "Администратор" },

    get isStandalone() { return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true; },
    get isSecure() { return window.isSecureContext || window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'; },
    get filteredDocs() { 
      let result = this.docs;
      if (this.user?.role === 'admin' && this.docFilter !== 'all') result = result.filter(d => this.docFilter === 'public' ? d.public : !d.public);
      return result.filter(d => d.title.toLowerCase().includes(this.docSearch.toLowerCase())); 
    },
    get totalDocPages() { return Math.ceil(this.filteredDocs.length / this.itemsPerPage) || 1; },
    get paginatedDocs() {
      if (this.docPage > this.totalDocPages) this.docPage = this.totalDocPages;
      return this.filteredDocs.slice((this.docPage - 1) * this.itemsPerPage, this.docPage * this.itemsPerPage);
    },
    get filteredAdminUsers() { return this.adminUsers.filter(u => u.name.toLowerCase().includes(this.adminUserSearch.toLowerCase()) || u.code_formatted.toLowerCase().includes(this.adminUserSearch.toLowerCase())); },

    async init() {
      this.runAgentLoop();
      if (window.mermaid) mermaid.initialize({ startOnLoad: false, theme: 'default', securityLevel: 'loose' });
      if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(console.error);
      
      // Слушатель клика по схеме (из глобального перехватчика)
      window.addEventListener('open-diagram', (e) => this.openDiagram(e.detail.svg));

      window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); this.deferredPrompt = e; });
      window.addEventListener("hashchange", () => { this.currentPath = window.location.hash.slice(1) || "/chat"; this.loadData(); });
      
      const observer = new MutationObserver(() => this.scrollToBottom());
      setTimeout(() => {
        const container = this.$refs.chatContainer;
        if (container) observer.observe(container, { childList: true, subtree: true, characterData: true });
      }, 1000);

      try { this.user = await API.get("/auth/me"); await this.loadData(); } 
      catch { this.user = null; } 
      finally { this.loading = false; }
    },

    async runAgentLoop() {
      if (this.agentLoopRunning) return;
      this.agentLoopRunning = true;
      const sleep = (ms) => new Promise(r => setTimeout(r, ms));
      const type = async (prop, text, speed) => {
        this[prop] = "";
        for (let i = 0; i < text.length; i++) { this[prop] += text[i]; await sleep(speed); }
      };
      while (true) {
        this.agentStep = 0; this.term1 = ""; this.term2 = ""; this.term3 = ""; this.term4 = "";
        await sleep(1500);
        this.agentStep = 1; await type("term1", "system.initialize()", 40); await sleep(600);
        this.agentStep = 2; await type("term2", "reading: ustav_liceya.pdf", 25); await sleep(1000);
        this.agentStep = 3; await type("term3", "analyzing context...", 35); await sleep(1500);
        this.agentStep = 4; await type("term4", "ready.", 60); await sleep(4000);
      }
    },

    async loadData() {
      if (this.currentPath === "/chat") {
        try { 
          this.messages = await API.get("/chat/history"); 
          this.$nextTick(() => { 
            setTimeout(() => this.scrollToBottom(true), 100); 
            if (window.mermaid) { try { mermaid.run(); } catch(e) {} }
          }); 
        } catch {}
      } else if (this.currentPath === "/docs") {
        try { this.docs = await API.get("/docs/list"); this.docPage = 1; } catch {}
      } else if (this.currentPath === "/admin") {
        try { this.adminUsers = await API.get("/admin/users"); } catch {}
      } else if (this.currentPath === "/profile") {
        this.$nextTick(() => this.renderQR());
      }
    },

    // --- ЛОГИКА ПРОСМОТРА СХЕМ ---
    openDiagram(svgContent) {
      this.diagramModal = { open: true, content: svgContent, zoom: 1, panX: 0, panY: 0, dragging: false, startX: 0, startY: 0 };
    },
    closeDiagram() { this.diagramModal.open = false; },
    zoomIn() { this.diagramModal.zoom = Math.min(this.diagramModal.zoom + 0.25, 5); },
    zoomOut() { this.diagramModal.zoom = Math.max(this.diagramModal.zoom - 0.25, 0.25); },
    resetZoom() { this.diagramModal.zoom = 1; this.diagramModal.panX = 0; this.diagramModal.panY = 0; },
    handleWheel(e) {
      if (!this.diagramModal.open) return;
      const delta = e.deltaY > 0 ? -0.15 : 0.15;
      this.diagramModal.zoom = Math.max(0.25, Math.min(5, this.diagramModal.zoom + delta));
    },
    startPan(e) {
      if (e.button !== undefined && e.button !== 0) return;
      const clientX = e.clientX || (e.touches && e.touches[0].clientX);
      const clientY = e.clientY || (e.touches && e.touches[0].clientY);
      if (!clientX) return;
      
      this.diagramModal.dragging = true;
      this.diagramModal.startX = clientX - this.diagramModal.panX;
      this.diagramModal.startY = clientY - this.diagramModal.panY;
    },
    doPan(e) {
      if (!this.diagramModal.dragging) return;
      const clientX = e.clientX || (e.touches && e.touches[0].clientX);
      const clientY = e.clientY || (e.touches && e.touches[0].clientY);
      if (!clientX) return;
      
      this.diagramModal.panX = clientX - this.diagramModal.startX;
      this.diagramModal.panY = clientY - this.diagramModal.startY;
    },
    endPan() { this.diagramModal.dragging = false; },
    // -----------------------------

    installPWA() {
      if (this.deferredPrompt) {
        this.deferredPrompt.prompt();
        this.deferredPrompt.userChoice.then((choiceResult) => {
          if (choiceResult.outcome === 'accepted') this.toast('Приложение установлено!');
          this.deferredPrompt = null;
        });
      } else if (this.isIOS) {
        this.showConfirm("Установка на iPhone", "1. Нажмите «Поделиться» (квадрат со стрелкой вверх).\n2. Выберите «На экран Домой».\n3. Нажмите «Добавить».", "Понятно", () => {});
      } else {
        this.showConfirm("Установка приложения", "В вашем браузере нажмите на иконку установки (⊕) в адресной строке справа. Либо откройте меню (⋮) и выберите «Установить приложение».", "Понятно", () => {});
      }
    },

    startQRScan() {
      this.showQRModal = true;
      if (this.isMobile) {
        if (!this.isSecure) return; 
        this.$nextTick(() => {
          setTimeout(() => {
            try {
              this.html5QrCode = new Html5Qrcode("qr-reader");
              this.html5QrCode.start({ facingMode: "environment" }, { fps: 10, qrbox: { width: 250, height: 250 } },
                async (decodedText) => {
                  if (decodedText.includes("qr-login?token=")) {
                    const token = decodedText.split("token=")[1];
                    this.stopQRScan(); this.showQRModal = false; this.toast("Авторизация...");
                    try { this.user = await API.post("/auth/qr/callback", { qr_token: token }); await this.loadData(); } catch (e) { this.toast(e.message); }
                  }
                }, () => {}
              ).catch(err => { this.toast("Камера недоступна."); this.showQRModal = false; });
            } catch (e) { this.toast("Ошибка камеры"); }
          }, 250);
        });
      } else {
        this.$nextTick(() => {
          const el = document.getElementById("qr-login-box");
          if (el) { el.innerHTML = ""; new QRCode(el, { text: "lyceum-gpt://qr-login?token=DEMO_TOKEN", width: 180, height: 180, colorDark: "#18181b", colorLight: "#ffffff" }); }
        });
      }
    },
    
    stopQRScan() { if (this.html5QrCode) this.html5QrCode.stop().then(() => { this.html5QrCode.clear(); this.html5QrCode = null; }).catch(e => console.error(e)); },

    async sendMessage() {
      const text = this.chatInput.trim(); 
      if (!text || this.isGenerating) return;
      this.chatInput = ""; if (this.$refs.chatInput) this.$refs.chatInput.style.height = '';
      this.messages.push({ role: "user", content: text }); this.scrollToBottom(true);
      
      const botIdx = this.messages.length; 
      this.messages.push({ role: "assistant", content: "", loading: true, sources: [], statusText: "Подключаюсь..." }); 
      this.isGenerating = true; this.scrollToBottom(true);
      
      let acc = ""; this.abortController = new AbortController();
      try {
        for await (const chunk of API.streamChat(text, { 
          onSources: (docs) => { this.messages[botIdx].sources = docs; },
          onStatus: (status) => { this.messages[botIdx].statusText = status; }
        }, this.abortController.signal)) {
          if (this.messages[botIdx].loading) this.messages[botIdx].loading = false;
          acc += chunk; this.messages[botIdx].content = acc; 
        }
      } catch (e) {
        if (e.name === 'AbortError') this.messages[botIdx].content += "\n\n*(Остановлено)*";
        else this.messages[botIdx].content = "**Ошибка:** " + e.message;
      } finally { 
        this.messages[botIdx].loading = false; this.isGenerating = false; this.abortController = null;
        this.$nextTick(() => { if (window.mermaid) { try { mermaid.run(); } catch(e) {} } });
        this.scrollToBottom(true);
      }
    },

    stopGeneration() { if (this.abortController) this.abortController.abort(); },
    
    renderMarkdown(text, opts = {}) { 
      if (!text) return ""; 
      
      const mathBlocks = [];
      const mathInlines = [];
      
      let tempText = text.replace(/\$\$([\s\S]+?)\$\$/g, (match, formula) => {
        mathBlocks.push(formula);
        return `\n\n@@MATH_BLOCK_${mathBlocks.length - 1}@@\n\n`;
      });

      tempText = tempText.replace(/\$([^\$\n]+?)\$/g, (match, formula) => {
        mathInlines.push(formula);
        return `@@MATH_INLINE_${mathInlines.length - 1}@@`;
      });

      let fixed = tempText.replace(/(.*\|.*)\n(?!\s*\|?[-:\s|]+)(.*\|.*)/g, (match, line1, line2) => {
          const cols = line1.split('|').length - 1;
          if (cols < 1) return match; 
          return `${line1}\n|${'---|'.repeat(cols)}\n${line2}`;
      });
      
      marked.setOptions({ gfm: true, breaks: true });
      let html = DOMPurify.sanitize(marked.parse(fixed));

      html = html.replace(/@@MATH_BLOCK_(\d+)@@/g, (match, index) => `$$${mathBlocks[index]}$$`);
      html = html.replace(/@@MATH_INLINE_(\d+)@@/g, (match, index) => `$${mathInlines[index]}$`);

      if (opts.math !== false) {
        if (typeof renderMathInElement === 'function') {
          const tmp = document.createElement('div');
          tmp.innerHTML = html;
          try {
            renderMathInElement(tmp, {
              delimiters: [
                { left: '$$', right: '$$', display: true },
                { left: '$',  right: '$',  display: false },
                { left: '\\(', right: '\\)', display: false },
                { left: '\\[', right: '\\]', display: true },
              ],
              ignoredTags: ["script", "noscript", "style", "textarea", "pre", "code"],
              throwOnError: false,
              strict: false,
            });
            html = tmp.innerHTML;
          } catch (e) { console.error("KaTeX Error:", e); }
        } else {
          html = html
            .replace(/\$\$([^$]+?)\$\$/g, '<code class="math-fallback math-block">$1</code>')
            .replace(/\$([^$\n<]+?)\$/g, '<code class="math-fallback math-inline">$1</code>');
        }
      }
      return html;
    },
    
    startEdit(msg, index) { this.editingMsgIndex = index; this.editingText = msg.content; },
    async submitEdit(index) {
      if (!this.editingText.trim()) return;
      try {
        await API.post(`/chat/edit?index=${index}`);
        await this.loadData(); this.chatInput = this.editingText; this.editingMsgIndex = null; this.sendMessage();
      } catch (e) { this.toast(e.message); }
    },
    copyText(text) { navigator.clipboard.writeText(text); this.toast("Скопировано"); },
    autoResize(e) { const el = e.target; el.style.height = 'auto'; el.style.height = Math.min(el.scrollHeight, 128) + 'px'; },

    handleDrop(e) { this.isDragging = false; if (e.dataTransfer.files.length) this.uploadFiles(e.dataTransfer.files); },
    triggerUpload(isPublic) { this.uploadIsPublic = isPublic; this.$refs.docFileInput.click(); },
    async handleDocUpload(e) { this.uploadFiles(e.target.files); e.target.value = ""; },
    async uploadFiles(files) {
      if (!files.length) return;
      for (const f of files) {
        this.uploadProgress = 10; this.toast(`Загрузка ${f.name}...`);
        try { await API.upload("/docs/upload", f, { public: this.uploadIsPublic }); this.toast(`${f.name} загружен`); } 
        catch (err) { this.toast(`Ошибка: ${err.message}`); }
        finally { this.uploadProgress = 0; }
      }
      this.docs = await API.get("/docs/list");
    },

    async previewDoc(id) { try { const d = await API.get(`/docs/${id}`); this.previewModal = { open: true, title: d.title, content: d.content || "Нет текста" }; } catch (e) { this.toast(e.message); } },
    promptDeleteDoc(id) { this.showConfirm("Удалить?", "Файл будет удален.", "Удалить", async () => { try { await API.del(`/docs/${id}`); this.docs = this.docs.filter(d => d.id !== id); this.toast("Удален"); } catch (e) { this.toast(e.message); } }); },
    async toggleBan(id, ban) { try { await API.post(`/admin/users/${id}/ban`, { is_banned: ban }); this.adminUsers = await API.get("/admin/users"); } catch (e) {} },
    async changeRole(id, role) { try { await API.post(`/admin/users/${id}/role`, { role }); this.toast("Роль обновлена"); } catch (e) {} },
    async loadConfig() { try { this.configForm = await API.get("/admin/config"); } catch {} },
    async saveConfig() { try { await API.post("/admin/config", this.configForm); this.toast("Сохранено"); } catch (e) { this.toast(e.message); } },

    closeModals() { this.confirmState.open = false; this.previewModal.open = false; this.stopQRScan(); this.showQRModal = false; this.closeDiagram(); },
    showConfirm(title, text, confirmText, action) { this.confirmState = { open: true, title, text, confirmText, action }; },
    promptClearChat() { this.showConfirm("Очистить историю?", "Все сообщения будут удалены.", "Очистить", async () => { try { await API.del("/chat/history"); this.messages = []; this.toast("Очищено"); } catch (e) { this.toast(e.message); } }); },

    escapeHtml(s) { return (s || "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); },
    formatCode(e) { let v = e.target.value.replace(/[^A-Za-z0-9]/g, "").toUpperCase().slice(0, 12); this.loginForm.code = v.replace(/(.{4})(?=.)/g, "$1-"); },
    toast(message) { const id = this.toastId++; this.toasts.push({ id, message, visible: true }); setTimeout(() => { this.toasts = this.toasts.filter(t => t.id !== id); }, 3000); },
    scrollToBottom(force = false) { this.$nextTick(() => { const c = this.$refs.chatContainer; if (!c) return; if (force || c.scrollHeight - c.scrollTop - c.clientHeight < 200) c.scrollTop = c.scrollHeight; }); },
    handleScroll(e) { const el = e.target; this.showScrollBottom = el.scrollHeight - el.scrollTop - el.clientHeight > 300; },
    
    async loginCode() { this.btnLoading = true; try { this.user = await API.post("/auth/login-code", { code: this.loginForm.code }); await this.loadData(); } catch (e) { this.toast(e.message); } finally { this.btnLoading = false; } },
    async onboard() { this.btnLoading = true; try { this.user = await API.post("/auth/onboard", this.onboardForm); await this.loadData(); } catch (e) { this.toast(e.message); } finally { this.btnLoading = false; } },
    async logout() { await API.post("/auth/logout"); this.user = null; this.currentPath = '/chat'; },
    renderQR() { const el = document.getElementById("qrcode"); if (el && !el.hasChildNodes() && this.user) new QRCode(el, { text: this.user.code_formatted, width: 150, height: 150, colorDark: "#18181b", colorLight: "#ffffff" }); }
  }
}