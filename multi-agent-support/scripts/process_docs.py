"""Pre-process documents into chunks with embeddings for the knowledge base."""
import json
import os
import sys
import boto3

bedrock = boto3.client('bedrock-runtime', region_name='us-east-1')


def get_embedding(text: str) -> list[float]:
    response = bedrock.invoke_model(
        modelId='amazon.titan-embed-text-v2:0',
        body=json.dumps({'inputText': text[:8000]})
    )
    return json.loads(response['body'].read())['embedding']


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> list[str]:
    """Split text into overlapping chunks by words."""
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = ' '.join(words[start:end])
        if chunk.strip():
            chunks.append(chunk.strip())
        start += chunk_size - overlap
    return chunks


def process_documents(docs_dir: str, output_path: str):
    """Process all .txt and .md files in docs_dir into knowledge base."""
    knowledge_base = {'chunks': []}
    doc_files = []

    for filename in os.listdir(docs_dir):
        if filename.endswith(('.txt', '.md')):
            doc_files.append(filename)

    print(f'Found {len(doc_files)} documents to process')

    for filename in doc_files:
        filepath = os.path.join(docs_dir, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            text = f.read()

        # Determine category from filename or content
        category = 'general'
        lower = filename.lower()
        if 'tech' in lower or 'api' in lower or 'setup' in lower or 'install' in lower:
            category = 'technical'
        elif 'price' in lower or 'billing' in lower or 'plan' in lower:
            category = 'billing'
        elif 'faq' in lower or 'about' in lower:
            category = 'faq'

        chunks = chunk_text(text)
        print(f'  {filename}: {len(chunks)} chunks, category={category}')

        for i, chunk in enumerate(chunks):
            print(f'    Embedding chunk {i+1}/{len(chunks)}...')
            embedding = get_embedding(chunk)
            knowledge_base['chunks'].append({
                'text': chunk,
                'source': filename,
                'category': category,
                'chunk_index': i,
                'embedding': embedding
            })

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(knowledge_base, f, ensure_ascii=False)

    print(f'\nKnowledge base saved: {output_path}')
    print(f'Total chunks: {len(knowledge_base["chunks"])}')


if __name__ == '__main__':
    docs_dir = os.path.join(os.path.dirname(__file__), '..', 'docs')
    output_path = os.path.join(os.path.dirname(__file__), '..', 'backend', 'rag', 'knowledge_base.json')
    process_documents(docs_dir, output_path)
