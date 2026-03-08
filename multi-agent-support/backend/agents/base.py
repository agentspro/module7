"""Base agent — calls GCP Gemini via Cloud Run as temporary fallback (Bedrock quota = 0)."""
import json
import os
import urllib.request

# GCP Cloud Run endpoint (our existing agent)
GCP_URL = 'https://my-ai-agent-868725712808.europe-central2.run.app/agent'
MODEL_ID = 'gemini-2.0-flash (via GCP Cloud Run)'

# Langfuse integration (optional)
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


def call_claude(system_prompt: str, messages: list, tools: list = None, max_tokens: int = 1024,
                trace_id: str = None, agent_name: str = None) -> dict:
    """Route through GCP Gemini since Bedrock daily quota is 0."""

    # Build a combined prompt from system + messages
    parts = [f"[Інструкція]: {system_prompt}\n"]
    for msg in messages:
        role = msg['role']
        content = msg.get('content', '')
        if isinstance(content, str):
            parts.append(f"[{role}]: {content}")
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, str):
                    parts.append(f"[{role}]: {block}")
                elif block.get('type') == 'text':
                    parts.append(f"[{role}]: {block['text']}")
                elif block.get('type') == 'tool_result':
                    c = block.get('content', '')
                    if isinstance(c, list):
                        c = ' '.join(b.get('text', '') for b in c if isinstance(b, dict))
                    parts.append(f"[tool_result]: {c}")

    combined = '\n'.join(parts)

    # If tools are defined, add them to prompt so Gemini knows about them
    if tools:
        tool_desc = []
        for t in tools:
            tool_desc.append(f"- {t['name']}: {t.get('description', '')}")
        combined += '\n\n[Доступні інструменти]:\n' + '\n'.join(tool_desc)
        combined += '\n\nЯкщо потрібен інструмент, відповідай JSON: {"tool": "name", "input": {...}}'
        combined += '\nЯкщо інструмент не потрібен, відповідай звичайним текстом.'

    # Call GCP Cloud Run
    req_body = json.dumps({'message': combined}).encode('utf-8')
    req = urllib.request.Request(
        GCP_URL,
        data=req_body,
        headers={'Content-Type': 'application/json'},
        method='POST',
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode('utf-8'))

        response_text = data.get('response', '')

        # Try to detect tool_use response
        if tools and response_text.strip().startswith('{'):
            try:
                parsed = json.loads(response_text.strip())
                if 'tool' in parsed and 'input' in parsed:
                    result = {
                        'content': [{
                            'type': 'tool_use',
                            'id': 'tool_001',
                            'name': parsed['tool'],
                            'input': parsed['input'],
                        }],
                        'stop_reason': 'tool_use',
                        'usage': {'input_tokens': 0, 'output_tokens': 0},
                    }
                    _log_langfuse(system_prompt, messages, result, max_tokens, agent_name)
                    return result
            except json.JSONDecodeError:
                pass

        result = {
            'content': [{'type': 'text', 'text': response_text}],
            'stop_reason': 'end_turn',
            'usage': {'input_tokens': 0, 'output_tokens': 0},
        }
        _log_langfuse(system_prompt, messages, result, max_tokens, agent_name)
        return result

    except Exception as e:
        return {
            'content': [{'type': 'text', 'text': f'Помилка виклику GCP: {str(e)}'}],
            'stop_reason': 'end_turn',
            'usage': {'input_tokens': 0, 'output_tokens': 0},
        }


def _log_langfuse(system_prompt, messages, result, max_tokens, agent_name):
    if not _langfuse:
        return
    try:
        output_text = ''
        tool_calls = []
        for block in result.get('content', []):
            if block.get('type') == 'text':
                output_text += block['text']
            elif block.get('type') == 'tool_use':
                tool_calls.append({'name': block['name'], 'input': block['input']})

        gen = _langfuse.start_generation(
            name=f'{agent_name or "llm"}-generation',
            model=MODEL_ID,
            input={'system': system_prompt[:200], 'messages': messages},
            model_parameters={'max_tokens': max_tokens},
        )
        gen.update(
            output=output_text or tool_calls,
            usage_details={
                'input': result.get('usage', {}).get('input_tokens', 0),
                'output': result.get('usage', {}).get('output_tokens', 0),
            },
            metadata={'stop_reason': result.get('stop_reason'), 'agent': agent_name},
        )
        gen.end()
    except Exception:
        pass
