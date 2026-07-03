# Learning Assistant Agent

Vue 3 + FastAPI 学习助手底座，支持多用户隔离、文档上传、基础入库、工作区管理和 MCP 工具占位接入。

## Backend

```bash
python -m pip install -r backend/requirements.txt
python -m pytest backend/tests -q
```

DeepSeek-compatible provider setup:

```bash
OPENAI_API_KEY=your-deepseek-key
OPENAI_BASE_URL=https://api.deepseek.com
CHAT_PROVIDER=openai
RERANK_PROVIDER=openai
OPENAI_CHAT_MODEL=deepseek-v4-flash
OPENAI_RERANK_MODEL=deepseek-v4-flash
EMBEDDING_PROVIDER=hash
```

If `OPENAI_API_KEY` is empty, the backend keeps running with local fallback providers. The default DeepSeek-first setup keeps embeddings on the local `hash` backend until you configure a compatible remote embedding service.

Vector index storage defaults to persistent Chroma. The backend stores SQLite facts under `data/learning_assistant.sqlite3` and Chroma index data under `data/chroma`. To override this during local debugging, set `VECTOR_STORE_BACKEND=memory`.

Document uploads now return a `pending` record first, then finish parsing/OCR/indexing through the minimal background worker path in `backend/app/workers/document_jobs.py`. Follow-up document list/detail requests reflect the processed status.

## Frontend

```bash
cd frontend
npm install
npm test
npm run build
```

## Run

```bash
cd backend
uvicorn app.asgi:app --reload
```
