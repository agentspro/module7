// Configuration
const API_URL = window.API_URL || 'https://dzqb1nq9gc.execute-api.us-east-1.amazonaws.com/prod';
const SESSION_ID = 'session-' + Math.random().toString(36).substr(2, 9);

const messagesEl = document.getElementById('chat-messages');
const inputEl = document.getElementById('message-input');
const sendBtn = document.getElementById('btn-send');
const tracePanel = document.getElementById('trace-panel');

let isLoading = false;

// Auto-resize textarea
inputEl.addEventListener('input', () => {
    inputEl.style.height = 'auto';
    inputEl.style.height = Math.min(inputEl.scrollHeight, 120) + 'px';
});

function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
}

function sendQuick(text) {
    inputEl.value = text;
    sendMessage();
}

function clearChat() {
    messagesEl.innerHTML = '';
    tracePanel.innerHTML = '<p class="trace-empty">Надішліть повідомлення, щоб побачити trace</p>';
    document.querySelectorAll('.agent-card.highlight').forEach(el => el.classList.remove('highlight'));
    // Re-add welcome
    messagesEl.innerHTML = `
        <div class="welcome-message">
            <div class="welcome-icon">👋</div>
            <h2>Вітаємо в AgentsPro Support!</h2>
            <p>Я — мульти-агентна система підтримки. Мої спеціалізовані агенти допоможуть вам з будь-яким питанням.</p>
            <div class="quick-actions">
                <button class="quick-btn" onclick="sendQuick('Що таке AgentsPro і як почати?')">📚 Що таке AgentsPro?</button>
                <button class="quick-btn" onclick="sendQuick('Скільки коштує Pro план?')">💳 Ціни та плани</button>
                <button class="quick-btn" onclick="sendQuick('Як налаштувати RAG для свого агента?')">🔧 Налаштування RAG</button>
                <button class="quick-btn" onclick="sendQuick('У мене помилка E1001, що робити?')">🐛 Помилка E1001</button>
            </div>
        </div>`;
}

async function sendMessage() {
    const text = inputEl.value.trim();
    if (!text || isLoading) return;

    // Remove welcome message
    const welcome = messagesEl.querySelector('.welcome-message');
    if (welcome) welcome.remove();

    // Add user message
    addMessage('user', text);
    inputEl.value = '';
    inputEl.style.height = 'auto';

    // Show typing
    isLoading = true;
    sendBtn.disabled = true;
    const typingEl = showTyping();

    try {
        const response = await fetch(API_URL + '/agent', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text, session_id: SESSION_ID })
        });

        const data = await response.json();
        typingEl.remove();

        if (data.error) {
            addMessage('assistant', 'Помилка: ' + data.error, { agent: { icon: '❌', name: 'Помилка', color: '#ef4444' } });
        } else {
            addMessage('assistant', data.answer, data);
            updateTrace(data);
            highlightAgent(data.agent?.id);
        }
    } catch (err) {
        typingEl.remove();
        addMessage('assistant', 'Не вдалося з\'єднатися з сервером. Перевірте API_URL.', {
            agent: { icon: '❌', name: 'Помилка', color: '#ef4444' }
        });
    }

    isLoading = false;
    sendBtn.disabled = false;
    inputEl.focus();
}

function addMessage(role, text, data = {}) {
    const msg = document.createElement('div');
    msg.className = `message ${role}`;

    const avatar = role === 'user' ? '👤' : (data.agent?.icon || '🤖');
    const agentBadge = role === 'assistant' && data.agent
        ? `<div class="message-agent-badge" style="background:${data.agent.color}20;color:${data.agent.color};border:1px solid ${data.agent.color}40">${data.agent.icon} ${data.agent.name}</div>`
        : '';

    const sourcesHtml = data.sources?.length ? `
        <details class="message-sources">
            <summary>📄 Джерела (${data.sources.length})</summary>
            ${data.sources.map(s => `
                <div class="source-item">
                    <span>${s.source}</span>
                    <span class="source-score">relevance: ${s.score}</span>
                </div>`).join('')}
        </details>` : '';

    const toolsHtml = data.tool_calls?.length ? `
        <details class="message-tools">
            <summary>🔧 Tool calls (${data.tool_calls.length})</summary>
            ${data.tool_calls.map(t => `
                <div class="tool-call-item">
                    <div class="tool-call-name">${t.tool}(${JSON.stringify(t.input)})</div>
                    <div class="tool-call-io">→ ${t.output}</div>
                </div>`).join('')}
        </details>` : '';

    const timeHtml = data.elapsed_seconds
        ? `<span class="message-time">⚡ ${data.elapsed_seconds}s</span>`
        : '';

    msg.innerHTML = `
        <div class="message-avatar">${avatar}</div>
        <div class="message-content">
            ${agentBadge}
            <div class="message-bubble">${formatMarkdown(text)}</div>
            ${sourcesHtml}
            ${toolsHtml}
            ${timeHtml}
        </div>`;

    messagesEl.appendChild(msg);
    messagesEl.scrollTop = messagesEl.scrollHeight;
}

function showTyping() {
    const el = document.createElement('div');
    el.className = 'message assistant';
    el.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div class="message-content">
            <div class="typing-indicator">
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
            </div>
        </div>`;
    messagesEl.appendChild(el);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return el;
}

function updateTrace(data) {
    tracePanel.innerHTML = '';

    // Routing step
    if (data.routing) {
        addTraceStep('routing', 'Маршрутизація',
            `→ ${data.routing.agent}: ${data.routing.reason}`);
    }

    // Agent step
    if (data.agent) {
        addTraceStep('agent', 'Агент',
            `${data.agent.icon} ${data.agent.name}`);
    }

    // RAG sources
    if (data.sources?.length) {
        addTraceStep('rag', 'RAG Пошук',
            data.sources.map(s => `${s.source} (${s.score})`).join(', '));
    }

    // Tool calls
    if (data.tool_calls?.length) {
        data.tool_calls.forEach(t => {
            addTraceStep('tool', `Tool: ${t.tool}`,
                JSON.stringify(t.input));
        });
    }

    // Timing
    if (data.elapsed_seconds) {
        addTraceStep('routing', 'Час відповіді', `${data.elapsed_seconds}s`);
    }
}

function addTraceStep(type, label, content) {
    const step = document.createElement('div');
    step.className = `trace-step ${type}`;
    step.innerHTML = `
        <div class="trace-step-label">${label}</div>
        <div class="trace-step-content">${content}</div>`;
    tracePanel.appendChild(step);
}

function highlightAgent(agentId) {
    document.querySelectorAll('.agent-card.highlight').forEach(el => el.classList.remove('highlight'));
    // Always highlight router
    document.querySelector('[data-agent="router"]')?.classList.add('highlight');
    if (agentId) {
        document.querySelector(`[data-agent="${agentId}"]`)?.classList.add('highlight');
    }
}

function formatMarkdown(text) {
    if (!text) return '';

    // Code blocks first (protect from other replacements)
    const codeBlocks = [];
    text = text.replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => {
        codeBlocks.push(`<pre><code>${escapeHtml(code.trim())}</code></pre>`);
        return `%%CODEBLOCK_${codeBlocks.length - 1}%%`;
    });

    // Tables
    text = text.replace(/^(\|.+\|)\n(\|[-| :]+\|)\n((?:\|.+\|\n?)+)/gm, (_, header, sep, body) => {
        const headers = header.split('|').filter(c => c.trim()).map(c => `<th>${c.trim()}</th>`).join('');
        const rows = body.trim().split('\n').map(row => {
            const cells = row.split('|').filter(c => c.trim()).map(c => `<td>${c.trim()}</td>`).join('');
            return `<tr>${cells}</tr>`;
        }).join('');
        return `<table><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table>`;
    });

    // Headers
    text = text.replace(/^#### (.+)$/gm, '<h4>$1</h4>');
    text = text.replace(/^### (.+)$/gm, '<h3>$1</h3>');
    text = text.replace(/^## (.+)$/gm, '<h2>$1</h2>');
    text = text.replace(/^# (.+)$/gm, '<h1>$1</h1>');

    // Horizontal rule
    text = text.replace(/^---+$/gm, '<hr>');

    // Inline code
    text = text.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Bold
    text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');

    // Italic
    text = text.replace(/\*(.+?)\*/g, '<em>$1</em>');

    // Unordered list items
    text = text.replace(/^[-•] (.+)$/gm, '<li>$1</li>');

    // Ordered list items
    text = text.replace(/^\d+\. (.+)$/gm, '<li>$1</li>');

    // Wrap consecutive <li> in <ul>
    text = text.replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');

    // Paragraphs
    text = text.replace(/\n\n/g, '</p><p>');
    text = text.replace(/\n/g, '<br>');

    // Restore code blocks
    codeBlocks.forEach((block, i) => {
        text = text.replace(`%%CODEBLOCK_${i}%%`, block);
    });

    return `<p>${text}</p>`.replace(/<p><\/p>/g, '').replace(/<p>(<h[1-4]>)/g, '$1').replace(/(<\/h[1-4]>)<\/p>/g, '$1').replace(/<p>(<table>)/g, '$1').replace(/(<\/table>)<\/p>/g, '$1').replace(/<p>(<hr>)<\/p>/g, '$1').replace(/<p>(<ul>)/g, '$1').replace(/(<\/ul>)<\/p>/g, '$1').replace(/<p>(<pre>)/g, '$1').replace(/(<\/pre>)<\/p>/g, '$1');
}

function escapeHtml(text) {
    return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// === Document Management ===

function loadDocuments() {
    fetch(API_URL + '/documents')
        .then(r => r.json())
        .then(data => {
            const list = document.getElementById('docs-list');
            if (!data.documents || data.documents.length === 0) {
                list.innerHTML = '<p class="docs-empty">Немає документів</p>';
                return;
            }
            list.innerHTML = data.documents.map(d => `
                <div class="doc-item">
                    <div class="doc-item-info">
                        <span class="doc-item-name">${escapeHtml(d.source)}</span>
                        <span class="doc-item-meta">${d.category} · ${d.chunks} chunks</span>
                    </div>
                    <button class="doc-item-delete" onclick="deleteDocument('${escapeHtml(d.source)}')" title="Видалити">✕</button>
                </div>`).join('');
        })
        .catch(() => {
            document.getElementById('docs-list').innerHTML = '<p class="docs-empty">Помилка завантаження</p>';
        });
}

function deleteDocument(source) {
    if (!confirm(`Видалити "${source}" з бази знань?`)) return;
    fetch(API_URL + '/documents', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source })
    })
    .then(r => r.json())
    .then(data => {
        if (data.status === 'ok') loadDocuments();
    });
}

function togglePasteArea() {
    const paste = document.getElementById('doc-paste');
    const btn = document.getElementById('btn-send-paste');
    const hidden = paste.hidden;
    paste.hidden = !hidden;
    btn.hidden = !hidden;
    if (!hidden) paste.value = '';
}

function uploadDocument(text, source, category) {
    const list = document.getElementById('docs-list');
    list.innerHTML = '<p class="docs-empty">Завантаження...</p>';

    fetch(API_URL + '/documents', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, source, category })
    })
    .then(r => r.json())
    .then(data => {
        if (data.error) {
            alert('Помилка: ' + data.error);
        }
        loadDocuments();
    })
    .catch(() => {
        alert('Не вдалося завантажити документ');
        loadDocuments();
    });
}

function uploadPastedText() {
    const text = document.getElementById('doc-paste').value.trim();
    const source = document.getElementById('doc-source').value.trim() || 'pasted-doc';
    const category = document.getElementById('doc-category').value;
    if (!text) { alert('Вставте текст документа'); return; }
    uploadDocument(text, source, category);
    document.getElementById('doc-paste').value = '';
    document.getElementById('doc-paste').hidden = true;
    document.getElementById('btn-send-paste').hidden = true;
    document.getElementById('doc-source').value = '';
}

// File upload handler
document.getElementById('doc-file').addEventListener('change', function(e) {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = function(ev) {
        const text = ev.target.result;
        const source = document.getElementById('doc-source').value.trim() || file.name;
        const category = document.getElementById('doc-category').value;
        uploadDocument(text, source, category);
        document.getElementById('doc-source').value = '';
    };
    reader.readAsText(file);
    e.target.value = '';
});

// Load docs on start
loadDocuments();
