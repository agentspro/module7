"""Technical Agent — handles technical questions with RAG + diagnostic tools."""
import json
from agents.base import call_claude
from rag.search import search

SYSTEM_PROMPT = """Ти — технічний агент підтримки. Допомагай з технічними питаннями: налаштування, інтеграції, API, помилки.

Правила:
- Відповідай українською мовою
- Використовуй базу знань для технічної документації
- Використовуй діагностичні інструменти при потребі
- Давай конкретні кроки для вирішення проблем
- Додавай приклади коду де доречно"""

TOOLS = [
    {
        'name': 'check_api_status',
        'description': 'Перевіряє статус API сервісів платформи',
        'input_schema': {
            'type': 'object',
            'properties': {
                'service': {
                    'type': 'string',
                    'description': 'Назва сервісу: api, auth, webhook, storage'
                }
            },
            'required': ['service']
        }
    },
    {
        'name': 'lookup_error_code',
        'description': 'Пошук інформації про код помилки',
        'input_schema': {
            'type': 'object',
            'properties': {
                'error_code': {
                    'type': 'string',
                    'description': 'Код помилки, наприклад E1001'
                }
            },
            'required': ['error_code']
        }
    }
]

# Mock data
SERVICE_STATUS = {
    'api': {'status': 'operational', 'latency_ms': 45, 'uptime': '99.98%'},
    'auth': {'status': 'operational', 'latency_ms': 23, 'uptime': '99.99%'},
    'webhook': {'status': 'degraded', 'latency_ms': 890, 'uptime': '98.5%', 'note': 'Підвищена латентність через оновлення'},
    'storage': {'status': 'operational', 'latency_ms': 67, 'uptime': '99.97%'},
}

ERROR_CODES = {
    'E1001': {'message': 'Authentication failed', 'cause': 'Невалідний API ключ', 'fix': 'Перевірте ключ у Settings → API Keys. Згенеруйте новий якщо потрібно.'},
    'E1002': {'message': 'Rate limit exceeded', 'cause': 'Перевищено ліміт запитів', 'fix': 'Зачекайте 60 секунд або оновіть тариф до Pro.'},
    'E1003': {'message': 'Agent not found', 'cause': 'Агент з вказаним ID не існує', 'fix': 'Перевірте agent_id. Використовуйте GET /agents для списку.'},
    'E2001': {'message': 'Document too large', 'cause': 'Файл перевищує 10MB', 'fix': 'Розбийте документ на частини або стисніть його.'},
    'E3001': {'message': 'Webhook delivery failed', 'cause': 'Endpoint не відповідає', 'fix': 'Перевірте що ваш endpoint доступний та повертає 200 OK.'},
}


def _execute_tool(tool_name: str, tool_input: dict) -> str:
    if tool_name == 'check_api_status':
        service = tool_input.get('service', 'api')
        status = SERVICE_STATUS.get(service, {'error': 'Сервіс не знайдено'})
        return json.dumps(status, ensure_ascii=False)

    if tool_name == 'lookup_error_code':
        code = tool_input.get('error_code', '')
        error = ERROR_CODES.get(code, {'error': f'Код {code} не знайдено в базі'})
        return json.dumps(error, ensure_ascii=False)

    return json.dumps({'error': f'Unknown tool: {tool_name}'})


def handle(user_message: str, history: list = None) -> dict:
    # RAG: retrieve relevant technical docs
    chunks = search(user_message, top_k=3, category='technical')
    if not chunks or chunks[0]['score'] < 0.3:
        chunks = search(user_message, top_k=3)

    context = '\n\n---\n\n'.join([
        f"[Джерело: {c['source']}]\n{c['text']}" for c in chunks
    ])

    messages = []
    if history:
        messages.extend(history)

    messages.append({
        'role': 'user',
        'content': f"""Технічна документація:

{context}

---

Питання користувача: {user_message}"""
    })

    tool_calls = []

    for _ in range(5):
        result = call_claude(system_prompt=SYSTEM_PROMPT, messages=messages, tools=TOOLS)

        if result['stop_reason'] == 'end_turn':
            answer = ''
            for block in result['content']:
                if block['type'] == 'text':
                    answer += block['text']
            return {
                'answer': answer,
                'sources': [{'source': c['source'], 'score': round(c['score'], 3)} for c in chunks],
                'tool_calls': tool_calls,
                'agent': 'technical'
            }

        # Collect all tool results for this turn
        tool_results = []
        for block in result['content']:
            if block['type'] == 'tool_use':
                tool_output = _execute_tool(block['name'], block['input'])
                tool_calls.append({
                    'tool': block['name'],
                    'input': block['input'],
                    'output': tool_output
                })
                tool_results.append({'type': 'tool_result', 'tool_use_id': block['id'], 'content': tool_output})

        if tool_results:
            messages.append({'role': 'assistant', 'content': result['content']})
            messages.append({'role': 'user', 'content': tool_results})

    return {
        'answer': 'Не вдалося обробити технічний запит.',
        'sources': [],
        'tool_calls': tool_calls,
        'agent': 'technical'
    }
