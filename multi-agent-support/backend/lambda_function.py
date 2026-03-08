"""Multi-Agent Support System — Lambda handler with Langfuse tracing."""
import json
import time
import os
import base64
import uuid
import boto3

dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
TABLE_NAME = os.environ.get('HISTORY_TABLE', 'agent-conversations')

from agents.router import route
from agents.faq import handle as handle_faq
from agents.billing import handle as handle_billing
from agents.technical import handle as handle_technical
from agents.gcp_a2a import handle as handle_gcp
from rag.search import add_document, list_documents, delete_document

# Langfuse (optional)
_langfuse = None
try:
    if os.environ.get('LANGFUSE_PUBLIC_KEY'):
        from langfuse import Langfuse
        _langfuse = Langfuse(
            public_key=os.environ['LANGFUSE_PUBLIC_KEY'],
            secret_key=os.environ['LANGFUSE_SECRET_KEY'],
            host=os.environ.get('LANGFUSE_HOST', 'https://cloud.langfuse.com'),
        )
except Exception:
    pass

AGENT_HANDLERS = {
    'faq': handle_faq,
    'billing': handle_billing,
    'technical': handle_technical,
    'gcp': handle_gcp,
}

AGENT_LABELS = {
    'faq': {'name': 'FAQ Агент', 'icon': '📚', 'color': '#6366f1'},
    'billing': {'name': 'Billing Агент', 'icon': '💳', 'color': '#f59e0b'},
    'technical': {'name': 'Технічний Агент', 'icon': '🔧', 'color': '#10b981'},
    'gcp': {'name': 'GCP Agent (A2A)', 'icon': '☁️', 'color': '#4285f4'},
}


def _get_history(session_id: str) -> list:
    try:
        table = dynamodb.Table(TABLE_NAME)
        response = table.get_item(Key={'session_id': session_id})
        if 'Item' in response:
            return response['Item'].get('messages', [])
    except Exception:
        pass
    return []


def _save_history(session_id: str, messages: list):
    try:
        table = dynamodb.Table(TABLE_NAME)
        table.put_item(Item={
            'session_id': session_id,
            'messages': messages,
            'ttl': int(time.time()) + 86400
        })
    except Exception:
        pass


def lambda_handler(event, context):
    # Handle CORS preflight
    if event.get('httpMethod') == 'OPTIONS':
        return _response(200, '')

    path = event.get('path', event.get('rawPath', '/'))
    method = event.get('httpMethod', event.get('requestContext', {}).get('http', {}).get('method', 'POST'))

    try:
        body = json.loads(event.get('body', '{}')) if isinstance(event.get('body'), str) else event

        # Route by path
        if path.endswith('/documents') and method == 'GET':
            return _handle_list_documents()
        elif path.endswith('/documents') and method == 'POST':
            return _handle_upload_document(body)
        elif path.endswith('/documents') and method == 'DELETE':
            return _handle_delete_document(body)
        elif path.endswith('/agent') and method == 'POST':
            return _handle_agent(body)
        else:
            # Default: treat as agent query
            return _handle_agent(body)

    except Exception as e:
        return _response(500, {'error': str(e)})


def _handle_agent(body: dict) -> dict:
    user_message = body.get('message', '')
    session_id = body.get('session_id', 'default')

    if not user_message:
        return _response(400, {'error': 'Message is required'})

    start_time = time.time()

    if _langfuse:
        return _handle_agent_traced(user_message, session_id, start_time)
    else:
        return _handle_agent_plain(user_message, session_id, start_time)


def _handle_agent_plain(user_message, session_id, start_time):
    route_result = route(user_message)
    agent_name = route_result.get('agent', 'faq')
    routing_reason = route_result.get('reasoning', '')

    history = _get_history(session_id)
    handler = AGENT_HANDLERS.get(agent_name, handle_faq)
    agent_result = handler(user_message, history=history)

    history.append({'role': 'user', 'content': user_message})
    history.append({'role': 'assistant', 'content': agent_result['answer']})
    if len(history) > 20:
        history = history[-20:]
    _save_history(session_id, history)

    elapsed = round(time.time() - start_time, 2)
    agent_info = AGENT_LABELS.get(agent_name, AGENT_LABELS['faq'])

    return _response(200, {
        'answer': agent_result['answer'],
        'agent': {'id': agent_name, 'name': agent_info['name'], 'icon': agent_info['icon'], 'color': agent_info['color']},
        'routing': {'reason': routing_reason, 'agent': agent_name},
        'sources': agent_result.get('sources', []),
        'tool_calls': agent_result.get('tool_calls', []),
        'elapsed_seconds': elapsed,
        'session_id': session_id,
    })


def _handle_agent_traced(user_message, session_id, start_time):
    try:
        with _langfuse.start_as_current_span(
            name='multi-agent-request',
            input={'message': user_message},
            metadata={'session_id': session_id},
        ) as root_span:
            # Router
            with root_span.start_as_current_span(name='router', input={'message': user_message}) as router_span:
                route_result = route(user_message)
                agent_name = route_result.get('agent', 'faq')
                routing_reason = route_result.get('reasoning', '')
                router_span.update(output={'agent': agent_name, 'reasoning': routing_reason})

            history = _get_history(session_id)
            handler = AGENT_HANDLERS.get(agent_name, handle_faq)

            # Agent execution
            with root_span.start_as_current_span(name=f'agent-{agent_name}', input={'message': user_message}) as agent_span:
                agent_result = handler(user_message, history=history)
                agent_span.update(output={'answer_length': len(agent_result.get('answer', ''))})

            history.append({'role': 'user', 'content': user_message})
            history.append({'role': 'assistant', 'content': agent_result['answer']})
            if len(history) > 20:
                history = history[-20:]
            _save_history(session_id, history)

            elapsed = round(time.time() - start_time, 2)
            agent_info = AGENT_LABELS.get(agent_name, AGENT_LABELS['faq'])

            response_data = {
                'answer': agent_result['answer'],
                'agent': {'id': agent_name, 'name': agent_info['name'], 'icon': agent_info['icon'], 'color': agent_info['color']},
                'routing': {'reason': routing_reason, 'agent': agent_name},
                'sources': agent_result.get('sources', []),
                'tool_calls': agent_result.get('tool_calls', []),
                'elapsed_seconds': elapsed,
                'session_id': session_id,
            }

            root_span.update(
                output=response_data,
                metadata={'agent': agent_name, 'elapsed_seconds': elapsed, 'session_id': session_id},
            )

        _langfuse.flush()

    except Exception:
        return _handle_agent_plain(user_message, session_id, start_time)

    return _response(200, response_data)


def _handle_upload_document(body: dict) -> dict:
    text = body.get('text', '')
    source = body.get('source', 'uploaded-doc')
    category = body.get('category', 'general')

    # Support base64-encoded file content
    if not text and body.get('content_base64'):
        text = base64.b64decode(body['content_base64']).decode('utf-8')

    if not text:
        return _response(400, {'error': 'Field "text" or "content_base64" is required'})

    chunks_added = add_document(text, source=source, category=category)

    return _response(200, {
        'status': 'ok',
        'source': source,
        'category': category,
        'chunks_added': chunks_added,
    })


def _handle_list_documents() -> dict:
    docs = list_documents()
    return _response(200, {'documents': docs, 'total': len(docs)})


def _handle_delete_document(body: dict) -> dict:
    source = body.get('source', '')
    if not source:
        return _response(400, {'error': 'Field "source" is required'})

    removed = delete_document(source)
    return _response(200, {'status': 'ok', 'source': source, 'chunks_removed': removed})


def _response(status_code: int, body) -> dict:
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type',
            'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
        },
        'body': json.dumps(body, ensure_ascii=False) if isinstance(body, dict) else body or ''
    }
