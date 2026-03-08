"""Billing Agent — handles payment, subscription, and pricing queries with tools."""
import json
from agents.base import call_claude

SYSTEM_PROMPT = """Ти — агент підтримки з питань оплати та підписок. Допомагай користувачам з питаннями про ціни, тарифи, оплату та рахунки.

Правила:
- Відповідай українською мовою
- Використовуй доступні інструменти для отримання інформації
- Будь точним з цифрами та цінами
- Якщо потрібна дія (повернення, зміна тарифу), поясни процес"""

TOOLS = [
    {
        'name': 'get_pricing',
        'description': 'Отримує інформацію про тарифні плани та ціни',
        'input_schema': {
            'type': 'object',
            'properties': {
                'plan_name': {
                    'type': 'string',
                    'description': 'Назва тарифу: free, pro, enterprise'
                }
            },
            'required': []
        }
    },
    {
        'name': 'check_subscription',
        'description': 'Перевіряє статус підписки користувача',
        'input_schema': {
            'type': 'object',
            'properties': {
                'user_id': {
                    'type': 'string',
                    'description': 'ID користувача'
                }
            },
            'required': ['user_id']
        }
    },
    {
        'name': 'get_invoice',
        'description': 'Отримує інформацію про рахунок',
        'input_schema': {
            'type': 'object',
            'properties': {
                'invoice_id': {
                    'type': 'string',
                    'description': 'Номер рахунку'
                }
            },
            'required': ['invoice_id']
        }
    }
]

# Mock data for demo
PRICING = {
    'free': {'name': 'Free', 'price': 0, 'features': ['5 агентів', '1000 запитів/міс', 'Community підтримка']},
    'pro': {'name': 'Pro', 'price': 49, 'features': ['50 агентів', '50000 запитів/міс', 'Priority підтримка', 'RAG', 'Custom tools']},
    'enterprise': {'name': 'Enterprise', 'price': 299, 'features': ['Необмежено агентів', 'Необмежено запитів', 'Dedicated підтримка', 'SLA 99.9%', 'On-premise опція']},
}

SUBSCRIPTIONS = {
    'user-123': {'plan': 'pro', 'status': 'active', 'next_billing': '2026-04-01', 'amount': 49},
    'user-456': {'plan': 'free', 'status': 'active', 'next_billing': None, 'amount': 0},
}

INVOICES = {
    'INV-2026-001': {'amount': 49, 'status': 'paid', 'date': '2026-03-01', 'plan': 'Pro'},
    'INV-2026-002': {'amount': 299, 'status': 'pending', 'date': '2026-03-15', 'plan': 'Enterprise'},
}


def _execute_tool(tool_name: str, tool_input: dict) -> str:
    if tool_name == 'get_pricing':
        plan = tool_input.get('plan_name')
        if plan and plan in PRICING:
            return json.dumps(PRICING[plan], ensure_ascii=False)
        return json.dumps(PRICING, ensure_ascii=False)

    if tool_name == 'check_subscription':
        user_id = tool_input.get('user_id', 'user-123')
        sub = SUBSCRIPTIONS.get(user_id, {'error': 'Користувача не знайдено'})
        return json.dumps(sub, ensure_ascii=False)

    if tool_name == 'get_invoice':
        invoice_id = tool_input.get('invoice_id', '')
        inv = INVOICES.get(invoice_id, {'error': 'Рахунок не знайдено'})
        return json.dumps(inv, ensure_ascii=False)

    return json.dumps({'error': f'Unknown tool: {tool_name}'})


def handle(user_message: str, history: list = None) -> dict:
    messages = []
    if history:
        messages.extend(history)
    messages.append({'role': 'user', 'content': user_message})

    tool_calls = []

    # Agent loop with tool use
    for _ in range(5):  # max iterations
        result = call_claude(system_prompt=SYSTEM_PROMPT, messages=messages, tools=TOOLS)

        if result['stop_reason'] == 'end_turn':
            answer = ''
            for block in result['content']:
                if block['type'] == 'text':
                    answer += block['text']
            return {
                'answer': answer,
                'tool_calls': tool_calls,
                'agent': 'billing'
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

    return {'answer': 'Не вдалося обробити запит.', 'tool_calls': tool_calls, 'agent': 'billing'}
