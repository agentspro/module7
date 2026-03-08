# AgentsPro API Reference

## Базовий URL
```
https://api.agents.pro/v1
```

## Автентифікація
Всі запити повинні містити заголовок:
```
Authorization: Bearer YOUR_API_KEY
```
API ключ можна отримати у Dashboard → Settings → API Keys.

## Створення агента
```
POST /agents
Content-Type: application/json

{
  "name": "My Support Agent",
  "model": "claude-haiku-4.5",
  "system_prompt": "Ти — корисний помічник...",
  "tools": ["web_search", "calculator"],
  "rag_enabled": true,
  "knowledge_base_id": "kb-123"
}
```

Відповідь:
```json
{
  "agent_id": "agent-abc123",
  "status": "active",
  "created_at": "2026-03-01T10:00:00Z"
}
```

## Виклик агента
```
POST /agents/{agent_id}/invoke
Content-Type: application/json

{
  "message": "Як налаштувати webhook?",
  "session_id": "session-xyz",
  "stream": false
}
```

Відповідь:
```json
{
  "response": "Для налаштування webhook...",
  "sources": [{"document": "webhooks.md", "chunk": 3}],
  "tool_calls": [],
  "tokens_used": {"input": 450, "output": 120}
}
```

## Streaming відповідей
Для streaming встановіть `"stream": true`. Відповідь буде у форматі Server-Sent Events (SSE):
```
data: {"type": "text", "content": "Для "}
data: {"type": "text", "content": "налаштування "}
data: {"type": "source", "document": "webhooks.md"}
data: {"type": "done", "tokens_used": {"input": 450, "output": 120}}
```

## Завантаження документів для RAG
```
POST /knowledge-bases/{kb_id}/documents
Content-Type: multipart/form-data

file: @document.pdf
metadata: {"category": "technical", "language": "uk"}
```

Підтримувані формати: PDF, DOCX, TXT, MD, HTML. Максимальний розмір файлу: 10 MB.

## Webhooks
Налаштуйте webhook для отримання подій:
```
POST /webhooks
{
  "url": "https://your-server.com/webhook",
  "events": ["agent.invoked", "agent.error", "document.processed"],
  "secret": "your-webhook-secret"
}
```

Кожна подія підписується HMAC-SHA256 у заголовку `X-Signature`.

## Коди помилок
- E1001: Authentication failed — невалідний API ключ
- E1002: Rate limit exceeded — перевищено ліміт (1000 req/min для Pro)
- E1003: Agent not found — невірний agent_id
- E2001: Document too large — файл > 10 MB
- E2002: Unsupported format — непідтримуваний формат файлу
- E3001: Webhook delivery failed — ваш endpoint не відповів
- E3002: Webhook timeout — endpoint не відповів за 30 секунд

## Rate Limits
- Free: 100 запитів/хвилину
- Pro: 1000 запитів/хвилину
- Enterprise: налаштовується індивідуально

При перевищенні ліміту повертається код 429 з заголовком Retry-After.

## SDK
Офіційні SDK доступні для:
- Python: `pip install agentspro`
- JavaScript: `npm install @agentspro/sdk`
- Go: `go get github.com/agentspro/go-sdk`
