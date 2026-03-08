# Multi-Agent Support System: AWS Lambda + GCP Cloud Run

Мульти-агентна система підтримки з інтелектуальною маршрутизацією запитів, RAG-пошуком по базі знань та A2A-інтеграцією між AWS і GCP.

## Архітектура

```
                         ┌──────────────┐
                         │   Frontend   │
                         │  (S3 Static) │
                         └──────┬───────┘
                                │
                         ┌──────▼───────┐
                         │ AWS Lambda   │
                         │ (API + RAG)  │
                         └──────┬───────┘
                                │
                    ┌───────────▼───────────┐
                    │     Router Agent      │
                    │ (класифікація запиту) │
                    └───┬───┬───┬───┬───────┘
                        │   │   │   │
              ┌─────────┘   │   │   └─────────┐
              ▼             ▼   ▼             ▼
         ┌────────┐   ┌────────┐ ┌────────┐ ┌────────────┐
         │  FAQ   │   │Billing │ │Technic.│ │ GCP Agent  │
         │ Agent  │   │ Agent  │ │ Agent  │ │  (A2A)     │
         │ (RAG)  │   │(Tools) │ │(RAG+   │ │ Cloud Run  │
         │        │   │        │ │ Tools) │ │ Gemini 2.0 │
         └────────┘   └────────┘ └────────┘ └────────────┘
```

### Агенти

| Агент | Спеціалізація | Можливості |
|-------|---------------|------------|
| **Router** | Класифікація запитів | Визначає тип питання → направляє до спеціаліста |
| **FAQ** | Загальні питання | RAG-пошук по базі знань |
| **Billing** | Оплата, підписки | Tools: `get_pricing`, `check_subscription`, `get_invoice` |
| **Technical** | Технічна підтримка | RAG + Tools: `check_api_status`, `lookup_error_code` |
| **GCP (A2A)** | Погода, курси валют | A2A протокол → GCP Cloud Run (Gemini 2.0 Flash) |

## Структура проекту

```
├── multi-agent-support/
│   ├── backend/
│   │   ├── lambda_function.py          # Lambda handler (CORS, routing, Langfuse tracing)
│   │   ├── requirements.txt            # boto3
│   │   ├── agents/
│   │   │   ├── router.py               # Маршрутизатор запитів
│   │   │   ├── base.py                 # LLM виклики (GCP Gemini fallback)
│   │   │   ├── faq.py                  # FAQ агент (RAG)
│   │   │   ├── billing.py              # Billing агент (Tools)
│   │   │   ├── technical.py            # Технічний агент (RAG + Tools)
│   │   │   └── gcp_a2a.py              # A2A інтеграція з GCP
│   │   └── rag/
│   │       ├── search.py               # Vector/keyword search + S3 knowledge base
│   │       └── knowledge_base.json     # Попередньо індексована база знань
│   │
│   ├── frontend/
│   │   ├── index.html                  # Chat UI
│   │   ├── styles.css                  # Стилі
│   │   └── app.js                      # Логіка (chat, trace panel, doc management)
│   │
│   ├── gcp-agent/
│   │   ├── main.py                     # FastAPI + Vertex AI (Gemini) + A2A protocol
│   │   ├── Dockerfile                  # Cloud Run container
│   │   └── requirements.txt            # fastapi, uvicorn, google-cloud-aiplatform
│   │
│   ├── docs/                           # Knowledge base документи
│   │   ├── faq-platform.md
│   │   ├── pricing-plans.md
│   │   ├── tech-api-reference.md
│   │   └── tech-setup-guide.md
│   │
│   ├── scripts/
│   │   ├── deploy.sh                   # Повний deploy (DynamoDB + Lambda + S3 frontend)
│   │   └── process_docs.py             # Генерація embeddings для knowledge base
│   │
│   └── *.pptx                          # Презентації (архітектура, гайди)
│
├── my-aws-agent/
│   └── agent.py                        # Простий Bedrock agent (Claude + Tool Use)
│
└── test_bedrock.py                     # Тест підключення до Bedrock
```

---

## Швидкий старт

### Передумови

- **AWS CLI** налаштований (`aws configure`)
- **AWS акаунт** з доступом до Lambda, DynamoDB, S3
- **GCP проект** (для GCP агента) з увімкненим Vertex AI
- Python 3.12
- Docker (для GCP Cloud Run)

### 1. Deploy всієї системи на AWS

```bash
cd multi-agent-support/scripts
chmod +x deploy.sh
./deploy.sh
```

Скрипт автоматично:
1. Створює DynamoDB таблицю `agent-conversations` (TTL для сесій)
2. Налаштовує IAM роль з DynamoDB та Bedrock доступом
3. Пакує Lambda function з залежностями
4. Деплоїть Lambda з Function URL
5. Деплоїть frontend на S3 (static website hosting)

Після деплою ви отримаєте:
- **Frontend URL** — веб-інтерфейс чату
- **API URL** — Lambda Function URL для запитів

### 2. Deploy GCP агента

```bash
cd multi-agent-support/gcp-agent

# Build та push Docker image
gcloud builds submit --tag gcr.io/YOUR_PROJECT/my-ai-agent

# Deploy на Cloud Run
gcloud run deploy my-ai-agent \
    --image gcr.io/YOUR_PROJECT/my-ai-agent \
    --region europe-central2 \
    --allow-unauthenticated
```

GCP агент надає:
- `POST /agent` — прямий виклик (просте повідомлення)
- `POST /a2a` — A2A JSON-RPC 2.0 endpoint
- `GET /.well-known/agent.json` — A2A Agent Card

### 3. Генерація Knowledge Base

Якщо потрібно переіндексувати документи з `docs/`:

```bash
cd multi-agent-support/scripts
python process_docs.py
```

Використовує Amazon Titan Embed v2 для генерації embeddings. Результат зберігається в `backend/rag/knowledge_base.json`.

### 4. Базовий Bedrock агент (окремо)

```bash
cd my-aws-agent

# Тест підключення
python ../test_bedrock.py

# Lambda з tool use (потребує Bedrock квоту)
python agent.py
```

---

## Налаштування середовища

### AWS Lambda Environment Variables

| Змінна | Обов'язкова | Опис |
|--------|-------------|------|
| `HISTORY_TABLE` | Ні | DynamoDB таблиця (default: `agent-conversations`) |
| `KB_BUCKET` | Ні | S3 bucket для knowledge base (fallback: локальний файл) |
| `LANGFUSE_PUBLIC_KEY` | Ні | LangFuse public key для observability |
| `LANGFUSE_SECRET_KEY` | Ні | LangFuse secret key |
| `LANGFUSE_HOST` | Ні | LangFuse host (default: `https://cloud.langfuse.com`) |

### GCP Cloud Run Environment Variables

Vertex AI налаштовується автоматично через GCP service account.

---

## Observability (LangFuse)

Система інтегрована з LangFuse для трейсингу:

- **Router spans** — рішення маршрутизації (який агент обрано і чому)
- **Agent spans** — виконання кожного агента
- **LLM generations** — кожен виклик моделі з input/output та token usage

Для увімкнення додайте `LANGFUSE_PUBLIC_KEY` та `LANGFUSE_SECRET_KEY` до Lambda environment variables.

Реєстрація: https://cloud.langfuse.com

---

## Ключові технології

### Backend (AWS)
- **AWS Lambda** — serverless compute
- **DynamoDB** — session history (TTL 24h)
- **S3** — static frontend hosting + knowledge base storage
- **Amazon Titan Embed v2** — embeddings для RAG
- **Gemini 2.0 Flash** — LLM (через GCP Cloud Run, fallback поки Bedrock quota = 0)

### GCP Agent
- **Cloud Run** — контейнеризований FastAPI сервіс
- **Vertex AI (Gemini 2.0 Flash)** — генерація відповідей + tool use
- **A2A Protocol** — JSON-RPC 2.0 для міжагентної комунікації

### Frontend
- Vanilla HTML/CSS/JS (без фреймворків)
- Chat інтерфейс з markdown rendering
- Trace panel (routing → agent → RAG sources → tool calls)
- Document management (upload/delete документи в knowledge base)

### RAG Pipeline
- Chunking документів (500 слів, overlap 100)
- Vector search (cosine similarity) з fallback на keyword search
- Категоризація: `faq`, `billing`, `technical`, `general`
- S3-backed з in-memory cache (TTL 60s)

---

## A2A (Agent-to-Agent) протокол

GCP агент реалізує A2A JSON-RPC 2.0:

```bash
# Agent Card (discovery)
curl https://YOUR-CLOUD-RUN-URL/.well-known/agent.json

# SendMessage
curl -X POST https://YOUR-CLOUD-RUN-URL/a2a \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "SendMessage",
    "params": {
      "message": {
        "role": "USER",
        "parts": [{"text": "Яка погода в Києві?"}]
      }
    }
  }'
```

Підтримувані методи: `SendMessage`, `GetTask`, `CancelTask`.

---

## Frontend

Веб-інтерфейс включає:
- Chat з автоматичним routing до спеціалізованого агента
- Відображення агента, що відповів (badge з іконкою)
- RAG sources з relevance scores
- Tool calls з input/output
- Час відповіді
- Quick action кнопки для демо
- Document management (завантаження/видалення документів з knowledge base)

---

## Вимоги

- Python 3.12
- AWS CLI v2 + налаштований профіль
- GCP CLI (`gcloud`) для GCP агента
- Docker (для Cloud Run)

---

## Ліцензія

MIT License

---

## Автор

sanyaden <alex.denysyuk@gmail.com>
