import boto3, json

client = boto3.client('bedrock-runtime', region_name='us-east-1')

response = client.invoke_model(
    modelId='us.anthropic.claude-haiku-4-5-20251001-v1:0',
    body=json.dumps({
        'anthropic_version': 'bedrock-2023-05-31',
        'max_tokens': 200,
        'messages': [{'role': 'user', 'content': 'Привіт! Скажи щось українською.'}]
    })
)

result = json.loads(response['body'].read())
print(result['content'][0]['text'])
