"""Router Agent — classifies user query and delegates to specialized agent."""
import json
from agents.base import call_claude

SYSTEM_PROMPT = """Ти — маршрутизатор запитів у системі підтримки. Твоє завдання — визначити тип запиту користувача і направити його до відповідного агента.

Доступні агенти:
- faq: загальні питання про продукт, компанію, можливості платформи
- billing: питання про оплату, підписки, ціни, рахунки, знижки
- technical: технічні питання, налаштування, помилки, інтеграції, API
- gcp: питання про погоду, курси валют, або якщо користувач явно просить GCP/Gemini агента

Відповідай ТІЛЬКИ валідним JSON об'єктом:
{"agent": "<назва_агента>", "reasoning": "<коротке пояснення вибору>"}"""


def route(user_message: str) -> dict:
    result = call_claude(
        system_prompt=SYSTEM_PROMPT,
        messages=[{'role': 'user', 'content': user_message}],
        max_tokens=200
    )
    text = result['content'][0]['text']
    # Parse JSON from response
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to extract JSON from text
        start = text.find('{')
        end = text.rfind('}') + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
        return {'agent': 'faq', 'reasoning': 'fallback'}
