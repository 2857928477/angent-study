# Learning Assistant Agent

Vue 3 + FastAPI 学习助手底座，支持多用户隔离、文档上传、基础入库、工作区管理和 MCP 工具占位接入。

## Backend

```bash
python -m pip install -r backend/requirements.txt
python -m pytest backend/tests -q
```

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
uvicorn app.main:app --reload
```

