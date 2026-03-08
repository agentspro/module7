"""AI Agent on GCP Cloud Run — Vertex AI (Gemini) + Tool Use + A2A Protocol."""
from fastapi import FastAPI, Request
from pydantic import BaseModel
import vertexai
from vertexai.generative_models import GenerativeModel, Tool, FunctionDeclaration, Part
import json
import uuid
from datetime import datetime, timezone

vertexai.init(project='ukrposhta-485213', location='europe-central2')

app = FastAPI(title='AI Agent API')

# Tool definitions
get_weather_func = FunctionDeclaration(
    name='get_weather',
    description='Повертає поточну погоду для міста',
    parameters={
        'type': 'object',
        'properties': {'city': {'type': 'string', 'description': 'Назва міста'}},
        'required': ['city']
    }
)

get_exchange_rate_func = FunctionDeclaration(
    name='get_exchange_rate',
    description='Повертає курс валюти до гривні',
    parameters={
        'type': 'object',
        'properties': {'currency': {'type': 'string', 'description': 'Код валюти: USD, EUR, PLN'}},
        'required': ['currency']
    }
)

weather_tool = Tool(function_declarations=[get_weather_func, get_exchange_rate_func])
model = GenerativeModel(
    'gemini-2.0-flash-001',
    tools=[weather_tool],
    system_instruction='Ти — корисний AI-асистент. Відповідай українською мовою. Використовуй інструменти коли потрібно.'
)

# Mock tool implementations
WEATHER_DATA = {
    'київ': '+12°C, хмарно',
    'львів': '+8°C, дощ',
    'одеса': '+15°C, сонячно',
    'харків': '+10°C, вітряно',
    'дніпро': '+11°C, ясно',
}

EXCHANGE_RATES = {
    'USD': 41.50,
    'EUR': 45.20,
    'PLN': 10.80,
}


def get_weather(city: str) -> str:
    city_lower = city.lower()
    weather = WEATHER_DATA.get(city_lower, '+18°C, хмарно')
    return json.dumps({'city': city, 'weather': weather}, ensure_ascii=False)


def get_exchange_rate(currency: str) -> str:
    currency_upper = currency.upper()
    rate = EXCHANGE_RATES.get(currency_upper)
    if rate:
        return json.dumps({'currency': currency_upper, 'rate_uah': rate}, ensure_ascii=False)
    return json.dumps({'error': f'Валюта {currency} не знайдена'}, ensure_ascii=False)


TOOL_HANDLERS = {
    'get_weather': get_weather,
    'get_exchange_rate': get_exchange_rate,
}


class Query(BaseModel):
    message: str


@app.post('/agent')
async def run_agent(query: Query):
    response_text = await _process_message(query.message)
    return {'response': response_text}


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.get('/')
def root():
    return {
        'service': 'AI Agent API (A2A-enabled)',
        'platform': 'GCP Cloud Run + Vertex AI (Gemini 2.0 Flash)',
        'a2a': 'GET /.well-known/agent.json',
        'endpoints': {
            'POST /agent': 'Send message (simple)',
            'POST /a2a': 'A2A JSON-RPC endpoint',
            'GET /.well-known/agent.json': 'A2A Agent Card',
        },
    }


# === A2A Protocol Implementation ===

AGENT_CARD = {
    'id': 'gcp-weather-agent',
    'name': 'GCP Weather & Exchange Agent',
    'description': 'AI-агент на GCP Cloud Run (Gemini 2.0 Flash) з інструментами погоди та курсів валют. Відповідає українською.',
    'provider': {
        'organization': 'AI no Magic',
        'url': 'https://agents.pro',
    },
    'capabilities': {
        'streaming': False,
        'pushNotifications': False,
    },
    'skills': [
        {
            'id': 'weather',
            'name': 'Weather Check',
            'description': 'Перевіряє погоду у містах України',
        },
        {
            'id': 'exchange_rate',
            'name': 'Exchange Rates',
            'description': 'Курси валют (USD, EUR, PLN) до гривні',
        },
    ],
    'interfaces': [
        {
            'transportProtocol': 'HTTPS',
            'contentProtocol': 'JSON_RPC_2',
        }
    ],
}

# In-memory task store
_tasks = {}


@app.get('/.well-known/agent.json')
def agent_card():
    return AGENT_CARD


async def _process_message(text: str) -> str:
    """Shared logic: run agent and return text response."""
    chat = model.start_chat()
    response = chat.send_message(text)

    for _ in range(5):
        function_calls = []
        for part in response.candidates[0].content.parts:
            if hasattr(part, 'function_call') and part.function_call is not None and part.function_call.name:
                function_calls.append(part.function_call)

        if not function_calls:
            return response.text

        tool_responses = []
        for fc in function_calls:
            handler = TOOL_HANDLERS.get(fc.name)
            if handler:
                result = handler(**dict(fc.args))
            else:
                result = json.dumps({'error': f'Unknown tool: {fc.name}'})
            tool_responses.append(
                Part.from_function_response(name=fc.name, response={'result': result})
            )
        response = chat.send_message(tool_responses)

    return response.text


@app.post('/a2a')
async def a2a_endpoint(request: Request):
    """A2A JSON-RPC 2.0 endpoint."""
    body = await request.json()
    method = body.get('method', '')
    params = body.get('params', {})
    rpc_id = body.get('id')

    if method == 'SendMessage':
        return await _handle_send_message(params, rpc_id)
    elif method == 'GetTask':
        return _handle_get_task(params, rpc_id)
    elif method == 'CancelTask':
        return _handle_cancel_task(params, rpc_id)
    else:
        return {
            'jsonrpc': '2.0',
            'id': rpc_id,
            'error': {'code': -32601, 'message': f'Method not found: {method}'}
        }


async def _handle_send_message(params: dict, rpc_id):
    message = params.get('message', {})
    task_id = params.get('taskId') or str(uuid.uuid4())
    context_id = params.get('contextId') or str(uuid.uuid4())

    # Extract text from message parts
    text_parts = []
    for part in message.get('parts', []):
        if 'text' in part:
            text_parts.append(part['text'])
    user_text = ' '.join(text_parts) if text_parts else ''
t(request: Request):
    """A2A JSON-RPC 2.0 endpoint."""
    body = await request.json()
    method = body.get('method', '')
    params = body.get('params', {})
    rpc_id = body.get('id')

    if not user_text:
        return {
            'jsonrpc': '2.0',
            'id': rpc_id,
            'error': {'code': -32602, 'message': 'No text in message parts'}
        }

    now = datetime.now(timezone.utc).isoformat()

    # Process with agent
    agent_response = await _process_message(user_text)

    # Build task
    task = {
        'id': task_id,
        'contextId': context_id,
        'status': {
            'state': 'COMPLETED',
            'timestamp': now,
        },
        'messages': [
            message,
            {
                'role': 'AGENT',
                'parts': [{'text': agent_response}],
            }
        ],
        'artifacts': [
            {
                'parts': [{'text': agent_response}],
            }
        ],
    }

    _tasks[task_id] = task

    return {
        'jsonrpc': '2.0',
        'id': rpc_id,
        'result': task,
    }


def _handle_get_task(params: dict, rpc_id):
    task_id = params.get('taskId', '')
    task = _tasks.get(task_id)
    if not task:
        return {
            'jsonrpc': '2.0',
            'id': rpc_id,
            'error': {'code': -32001, 'message': f'Task not found: {task_id}'}
        }
    return {'jsonrpc': '2.0', 'id': rpc_id, 'result': task}


def _handle_cancel_task(params: dict, rpc_id):
    task_id = params.get('taskId', '')
    task = _tasks.get(task_id)
    if not task:
        return {
            'jsonrpc': '2.0',
            'id': rpc_id,
            'error': {'code': -32001, 'message': f'Task not found: {task_id}'}
        }
    task['status'] = {
        'state': 'CANCELED',
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    return {'jsonrpc': '2.0', 'id': rpc_id, 'result': task}
