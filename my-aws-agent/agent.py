import boto3, json

bedrock = boto3.client('bedrock-runtime', region_name='us-east-1')

TOOLS = [{
    'name': 'get_weather',
    'description': 'Повертає поточну погоду для міста',
    'input_schema': {
        'type': 'object',
        'properties': {'city': {'type': 'string', 'description': 'Назва міста'}},
        'required': ['city']
    }
}]


def get_weather(city: str) -> str:
    return f'У {city} зараз +18°C, хмарно.'


def run_agent(user_message: str) -> str:
    messages = [{'role': 'user', 'content': user_message}]

    while True:
        response = bedrock.invoke_model(
            modelId='us.anthropic.claude-haiku-4-5-20251001-v1:0',
            body=json.dumps({
                'anthropic_version': 'bedrock-2023-05-31',
                'max_tokens': 500,
                'tools': TOOLS,
                'messages': messages
            })
        )
        result = json.loads(response['body'].read())

        if result['stop_reason'] == 'end_turn':
            return result['content'][0]['text']

        # Обробка tool_use
        for block in result['content']:
            if block['type'] == 'tool_use':
                tool_result = get_weather(**block['input'])
                messages += [
                    {'role': 'assistant', 'content': result['content']},
                    {'role': 'user', 'content': [{'type': 'tool_result',
                        'tool_use_id': block['id'], 'content': tool_result}]}
                ]


def lambda_handler(event, context):
    message = event.get('message', 'Яка погода в Києві?')
    answer = run_agent(message)
    return {'statusCode': 200, 'body': json.dumps({'response': answer}, ensure_ascii=False)}
