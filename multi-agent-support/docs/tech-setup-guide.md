# AgentsPro — Гайд з налаштування

## Швидкий старт

### 1. Встановлення SDK
```bash
pip install agentspro
```

### 2. Ініціалізація
```python
from agentspro import AgentsPro

client = AgentsPro(api_key="your-api-key")
```

### 3. Створення агента
```python
agent = client.agents.create(
    name="Support Bot",
    model="claude-haiku-4.5",
    system_prompt="Ти — помічник підтримки. Відповідай українською.",
    tools=["web_search"]
)
print(f"Agent created: {agent.id}")
```

### 4. Виклик агента
```python
response = client.agents.invoke(
    agent_id=agent.id,
    message="Привіт! Як справи?",
    session_id="user-123"
)
print(response.text)
```

## Налаштування RAG

### Створення Knowledge Base
```python
kb = client.knowledge_bases.create(
    name="Product Docs",
    embedding_model="titan-embed-v2",
    chunk_size=500,
    chunk_overlap=100
)
```

### Завантаження документів
```python
# Один файл
client.knowledge_bases.upload(
    kb_id=kb.id,
    file_path="docs/manual.pdf",
    metadata={"category": "manual", "language": "uk"}
)

# Кілька файлів
for doc in Path("docs/").glob("*.md"):
    client.knowledge_bases.upload(kb_id=kb.id, file_path=str(doc))
```

### Прив'язка KB до агента
```python
agent = client.agents.update(
    agent_id=agent.id,
    rag_enabled=True,
    knowledge_base_id=kb.id
)
```

## Налаштування інструментів (Tools)

### Вбудовані інструменти
- `web_search` — пошук в інтернеті
- `calculator` — математичні обчислення
- `code_executor` — виконання Python коду

### Кастомні інструменти
```python
my_tool = {
    "name": "get_order_status",
    "description": "Перевіряє статус замовлення за номером",
    "parameters": {
        "type": "object",
        "properties": {
            "order_id": {"type": "string", "description": "Номер замовлення"}
        },
        "required": ["order_id"]
    },
    "webhook_url": "https://your-api.com/orders/status"
}

agent = client.agents.update(
    agent_id=agent.id,
    custom_tools=[my_tool]
)
```

## Налаштування Webhook

### Реєстрація endpoint
```python
webhook = client.webhooks.create(
    url="https://your-server.com/webhook",
    events=["agent.invoked", "agent.error"],
    secret="my-secret-key"
)
```

### Обробка на вашому сервері
```python
from flask import Flask, request
import hmac
import hashlib

app = Flask(__name__)

@app.route("/webhook", methods=["POST"])
def handle_webhook():
    signature = request.headers.get("X-Signature")
    payload = request.data
    expected = hmac.new(b"my-secret-key", payload, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(signature, expected):
        return "Invalid signature", 401

    event = request.json
    print(f"Event: {event['type']}, Agent: {event['agent_id']}")
    return "OK", 200
```

## Інтеграція з Telegram
```python
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters

async def handle_message(update: Update, context):
    response = client.agents.invoke(
        agent_id="agent-abc123",
        message=update.message.text,
        session_id=f"tg-{update.effective_user.id}"
    )
    await update.message.reply_text(response.text)

app = ApplicationBuilder().token("BOT_TOKEN").build()
app.add_handler(MessageHandler(filters.TEXT, handle_message))
app.run_polling()
```

## Моніторинг та логи
Dashboard → Analytics показує:
- Кількість запитів за період
- Середній час відповіді
- Використання токенів
- Топ-запити та теми
- Помилки та їх частота

API для метрик:
```
GET /analytics/usage?period=7d&agent_id=agent-abc123
```

## Вирішення проблем

### Помилка E1001: Authentication failed
1. Перевірте що API ключ правильний
2. Переконайтесь що ключ активний (Dashboard → API Keys)
3. Перевірте що немає пробілів до/після ключа

### Помилка E1002: Rate limit exceeded
1. Зменшіть частоту запитів
2. Додайте retry з exponential backoff
3. Оновіть план для вищих лімітів

### Агент відповідає повільно
1. Використовуйте claude-haiku замість claude-opus для швидших відповідей
2. Зменшіть max_tokens
3. Оптимізуйте розмір knowledge base
4. Увімкніть streaming для кращого UX
