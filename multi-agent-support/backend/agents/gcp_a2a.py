"""GCP Agent — delegates to GCP Cloud Run agent via A2A protocol."""
import json
import urllib.request

GCP_A2A_URL = 'https://my-ai-agent-868725712808.europe-central2.run.app/a2a'


def handle(user_message: str, history: list = None) -> dict:
    """Send message to GCP agent via A2A SendMessage and return result."""
    a2a_request = {
        'jsonrpc': '2.0',
        'id': 'aws-to-gcp',
        'method': 'SendMessage',
        'params': {
            'message': {
                'role': 'USER',
                'parts': [{'text': user_message}],
            }
        }
    }

    req = urllib.request.Request(
        GCP_A2A_URL,
        data=json.dumps(a2a_request).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode('utf-8'))

        result = data.get('result', {})
        status = result.get('status', {})

        # Extract agent response text from messages
        answer = ''
        for msg in result.get('messages', []):
            if msg.get('role') == 'AGENT':
                for part in msg.get('parts', []):
                    if 'text' in part:
                        answer += part['text']

        if not answer:
            answer = 'GCP агент не повернув відповідь.'

        return {
            'answer': answer,
            'tool_calls': [{
                'tool': 'a2a_send_message',
                'input': {'method': 'SendMessage', 'target': 'GCP Cloud Run'},
                'output': json.dumps({
                    'task_id': result.get('id', ''),
                    'state': status.get('state', ''),
                }, ensure_ascii=False),
            }],
            'sources': [],
            'agent': 'gcp',
        }

    except Exception as e:
        return {
            'answer': f'Помилка з\'єднання з GCP агентом через A2A: {str(e)}',
            'tool_calls': [],
            'sources': [],
            'agent': 'gcp',
        }
