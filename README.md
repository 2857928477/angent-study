# 基于 RAG + MCP 的智能学习助手 Agent

本项目是一个面向课程学习场景的 AI 应用 Demo。系统可以基于本地学习资料构建个人知识库，支持文档上传、解析、向量检索、RAG 问答、多轮对话、文档摘要和来源引用，帮助用户围绕自己的资料进行可信、可追溯的智能学习。

## 核心功能

- 用户登录与工作区管理：支持用户登录、默认工作区和工作区级数据隔离。
- 文档上传与入库：支持 PDF、DOCX、TXT、MD 等文档导入，扫描件可走 OCR 解析流程。
- 文档解析与索引：上传后完成文本提取、切分、embedding、向量入库和状态更新。
- 知识库检索：支持关键词检索、语义检索和混合检索，并展示命中文档、片段和相关度。
- RAG 智能问答：基于已入库资料回答问题，回答结果附带引用来源。
- 最小多轮对话：同一会话中可继续追问，后端仅保留最近三轮且限制上下文总长度。
- 最小文档摘要：支持对当前文档生成摘要、重点要点和引用来源，输入限制为少量索引片段。
- 来源追溯：问答、检索和摘要结果都可以定位到原始文档片段。
- MCP 工具扩展：保留 MCP 工具调用能力，可用于文档导入扫描和来源定位等扩展场景。
- 前端可视化：Vue 3 Dashboard 集成上传、检索、问答、摘要和文档管理流程。

## 技术栈

- 前端：Vue 3、Vite、Pinia、Element Plus、TypeScript
- 后端：FastAPI、SQLModel、SQLite、Pydantic
- RAG：LlamaIndex 思路、Chroma 向量库、Hash/OpenAI embedding provider
- 文档处理：PDF/DOCX/TXT/MD 解析、PaddleOCR OCR 能力
- 大模型：OpenAI-compatible API，可配置 DeepSeek 等兼容服务
- Agent 工具：MCP Python SDK
- 测试：pytest、Vitest

## 运行方式

以下命令均以项目根目录为起点。后端端口使用 `8080`，前端端口使用 `5173`。
应用启动时会自动执行 Alembic `upgrade head`；已有 SQLite 数据会保留并补齐版本记录，新环境会创建当前版本所需表结构。

### 1. 后端

```powershell
python -m pip install -r backend\requirements.txt
python -m uvicorn backend.app.asgi:app --host 127.0.0.1 --port 8080 --reload
```

如果在 PyCharm 中运行，配置方式：

- Script type：Module name
- Module name：`uvicorn`
- Parameters：`backend.app.asgi:app --host 127.0.0.1 --port 8080 --reload`
- Working directory：项目根目录

### 2. 前端

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

浏览器访问：

```text
http://127.0.0.1:5173/app
```

前端代理默认连接 `http://127.0.0.1:8080`。如果后端端口改变，可以在启动前设置：

```powershell
$env:VITE_API_TARGET='http://127.0.0.1:你的后端端口'
npm run dev
```

## 大模型配置

正式答辩建议配置真实大模型 API：

```powershell
$env:OPENAI_API_KEY='your-compatible-key'
$env:OPENAI_BASE_URL='https://api.deepseek.com'
$env:CHAT_PROVIDER='openai'
$env:RERANK_PROVIDER='openai'
$env:OPENAI_CHAT_MODEL='deepseek-v4-flash'
$env:OPENAI_RERANK_MODEL='deepseek-v4-flash'
$env:EMBEDDING_PROVIDER='hash'
```

开发时如果没有 API Key，后端会进入本地兜底模式，仍可验证上传、解析、检索、引用、多轮会话和接口流程。最终答辩建议使用真实 API，避免老师认为只是本地规则演示。

## 答辩演示流程

1. 启动后端和前端，登录系统。
2. 上传一份课程资料或选择题文档，等待状态变为“已完成”。
3. 在“检索与来源定位”中搜索关键词，展示命中文档片段和相关度。
4. 在“知识问答”中提问，例如“这份文档主要考查哪些知识点？”
5. 打开回答下方引用来源，说明回答不是凭空生成，而是来自原文片段。
6. 继续追问，例如“那我应该怎么复习？”展示多轮对话能力。
7. 打开文档详情，点击“生成摘要”，展示摘要、重点和引用来源。
8. 最后演示 `scan_import_documents` 和 `locate_document_excerpt` 两个基础 MCP 工具。

推荐演示问题：

- 这份文档主要讲了什么？
- 这份选择题主要考查哪些知识点？
- 根据这些题目，帮我归纳复习重点。
- 继续详细解释一下刚才的第 2 点。
- 给当前文档生成摘要和重点。

## 测试

推荐从项目根目录运行统一质量门禁：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify.ps1
```

该脚本依次执行 Ruff、后端全量测试、前端全量测试和生产构建，任一环节失败都会立即停止。

后端测试：

```powershell
python -m pytest backend -q
```

前端测试与构建：

```powershell
cd frontend
npm test
npm run build
```

## 简历描述

项目名称：基于 RAG + MCP 的智能学习助手 Agent

项目描述：

基于本地学习资料构建个人知识库，支持文档上传解析、向量检索、RAG 问答、多轮对话、文档摘要与引用溯源，帮助用户围绕自己的资料进行可信、可追踪的智能学习。

可写职责：

- 设计并实现文档导入、解析、切分、embedding 和向量入库流程。
- 基于 Chroma 构建知识库检索能力，支持关键词、语义和混合检索。
- 实现基于引用证据的 RAG 问答，降低大模型幻觉风险。
- 设计会话与轮次模型，实现多轮对话和上下文追问。
- 实现文档摘要接口，支持摘要、重点提炼和来源引用。
- 使用 FastAPI 构建后端接口，使用 Vue 3 实现前端可视化演示台。

## 当前开发边界

- 当前只继续收口本地文档知识库底座、文档导入与解析、检索与来源定位、工程与运行时基础能力。
- 最小问答、摘要和多轮对话保留现状，只修复稳定性、来源准确性和 token 边界问题，不继续产品化深入。
- 当前不开发反馈、评估、推荐、复杂学习辅助、复杂个性化、扩展型 MCP、生产级任务队列、全量监控和完整 E2E。
- 所有功能范围与阶段划分以 `学习助手Agent功能实现总报告.md` 为唯一标准。
