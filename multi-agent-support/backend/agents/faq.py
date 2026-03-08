"""FAQ Agent — answers general questions using RAG."""
from agents.base import call_claude
from rag.search import search

SYSTEM_PROMPT = """Ти — FAQ-агент системи підтримки. Відповідай на загальні питання про продукт та платформу, використовуючи надану базу знань.

Правила:
- Відповідай українською мовою
- Базуйся ТІЛЬКИ на наданих документах
- Якщо відповіді немає в документах, чесно скажи про це
- Будь дружнім і корисним
- Відповідай стисло, але повно"""


def handle(user_message: str, history: list = None) -> dict:
    # RAG: retrieve relevant chunks
    chunks = search(user_message, top_k=3, category=None)
    context = '\n\n---\n\n'.join([
        f"[Джерело: {c['source']}]\n{c['text']}" for c in chunks
    ])

    messages = []
    if history:
        messages.extend(history)

    messages.append({
        'role': 'user',
        'content': f"""Контекст з бази знань:

{context}

---

Питання користувача: {user_message}"""
    })

    result = call_claude(system_prompt=SYSTEM_PROMPT, messages=messages)
    answer = result['content'][0]['text']

    return {
        'answer': answer,
        'sources': [{'source': c['source'], 'score': round(c['score'], 3)} for c in chunks],
        'agent': 'faq'
    }
