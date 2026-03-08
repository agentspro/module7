"""Lightweight vector search with S3-backed knowledge base.
   Temporary: keyword search fallback while Bedrock quota = 0."""
import json
import math
import os
import time
import boto3

s3 = boto3.client('s3', region_name='us-east-1')

# Try Bedrock for embeddings, fall back to keyword search
_bedrock = None
try:
    _bedrock = boto3.client('bedrock-runtime', region_name='us-east-1')
except Exception:
    pass

KB_BUCKET = os.environ.get('KB_BUCKET', '')
KB_KEY = 'knowledge_base.json'

# In-memory cache with TTL
_cache = {'kb': None, 'loaded_at': 0}
CACHE_TTL = 60  # reload from S3 every 60 seconds


def _load_knowledge_base():
    now = time.time()
    if _cache['kb'] is not None and (now - _cache['loaded_at']) < CACHE_TTL:
        return _cache['kb']

    # Try S3 first
    if KB_BUCKET:
        try:
            obj = s3.get_object(Bucket=KB_BUCKET, Key=KB_KEY)
            _cache['kb'] = json.loads(obj['Body'].read().decode('utf-8'))
            _cache['loaded_at'] = now
            return _cache['kb']
        except Exception:
            pass

    # Fallback to local file (for initial deploy)
    kb_path = os.path.join(os.path.dirname(__file__), 'knowledge_base.json')
    if os.path.exists(kb_path):
        with open(kb_path, 'r', encoding='utf-8') as f:
            _cache['kb'] = json.load(f)
            _cache['loaded_at'] = now
            return _cache['kb']

    return {'chunks': []}


def invalidate_cache():
    """Force reload from S3 on next search."""
    _cache['kb'] = None
    _cache['loaded_at'] = 0


def get_embedding(text: str) -> list[float]:
    if not _bedrock:
        return []
    response = _bedrock.invoke_model(
        modelId='amazon.titan-embed-text-v2:0',
        body=json.dumps({'inputText': text[:8000]})
    )
    return json.loads(response['body'].read())['embedding']


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_search(query: str, chunks: list, category: str = None, top_k: int = 3) -> list[dict]:
    """Simple keyword matching fallback when embeddings unavailable."""
    words = set(query.lower().split())
    results = []
    for chunk in chunks:
        if category and chunk.get('category') and chunk['category'] != category:
            continue
        text_lower = chunk['text'].lower()
        matches = sum(1 for w in words if w in text_lower)
        if matches > 0:
            score = matches / max(len(words), 1)
            results.append({
                'text': chunk['text'],
                'source': chunk.get('source', 'unknown'),
                'category': chunk.get('category', 'general'),
                'score': score
            })
    results.sort(key=lambda x: x['score'], reverse=True)
    return results[:top_k]


def search(query: str, top_k: int = 3, category: str = None) -> list[dict]:
    """Search knowledge base for relevant chunks."""
    kb = _load_knowledge_base()

    # Try vector search first
    try:
        query_embedding = get_embedding(query)
        if query_embedding:
            results = []
            for chunk in kb['chunks']:
                if category and chunk.get('category') and chunk['category'] != category:
                    continue
                score = cosine_similarity(query_embedding, chunk['embedding'])
                results.append({
                    'text': chunk['text'],
                    'source': chunk.get('source', 'unknown'),
                    'category': chunk.get('category', 'general'),
                    'score': score
                })
            results.sort(key=lambda x: x['score'], reverse=True)
            return results[:top_k]
    except Exception:
        pass

    # Fallback to keyword search
    return _keyword_search(query, kb['chunks'], category, top_k)


def add_document(text: str, source: str, category: str = 'general', chunk_size: int = 500, overlap: int = 100) -> int:
    """Add a document to the knowledge base. Returns number of chunks added."""
    kb = _load_knowledge_base()

    # Chunk the text
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = ' '.join(words[start:end])
        if chunk.strip():
            chunks.append(chunk.strip())
        start += chunk_size - overlap

    # Generate embeddings and add to KB
    for i, chunk_text in enumerate(chunks):
        try:
            embedding = get_embedding(chunk_text)
        except Exception:
            embedding = []
        kb['chunks'].append({
            'text': chunk_text,
            'source': source,
            'category': category,
            'chunk_index': i,
            'embedding': embedding
        })

    # Save to S3
    if KB_BUCKET:
        s3.put_object(
            Bucket=KB_BUCKET,
            Key=KB_KEY,
            Body=json.dumps(kb, ensure_ascii=False).encode('utf-8'),
            ContentType='application/json'
        )

    # Update cache
    _cache['kb'] = kb
    _cache['loaded_at'] = time.time()

    return len(chunks)


def list_documents() -> list[dict]:
    """List all unique documents in the knowledge base."""
    kb = _load_knowledge_base()
    docs = {}
    for chunk in kb['chunks']:
        src = chunk.get('source', 'unknown')
        if src not in docs:
            docs[src] = {'source': src, 'category': chunk.get('category', 'general'), 'chunks': 0}
        docs[src]['chunks'] += 1
    return list(docs.values())


def delete_document(source: str) -> int:
    """Delete all chunks for a document. Returns number of chunks removed."""
    kb = _load_knowledge_base()
    before = len(kb['chunks'])
    kb['chunks'] = [c for c in kb['chunks'] if c.get('source') != source]
    removed = before - len(kb['chunks'])

    if removed > 0 and KB_BUCKET:
        s3.put_object(
            Bucket=KB_BUCKET,
            Key=KB_KEY,
            Body=json.dumps(kb, ensure_ascii=False).encode('utf-8'),
            ContentType='application/json'
        )
        _cache['kb'] = kb
        _cache['loaded_at'] = time.time()

    return removed
