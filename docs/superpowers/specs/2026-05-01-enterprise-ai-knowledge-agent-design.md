# 企业级 AI 内部知识助手 - 设计文档 (Plan B)

## 概述

构建基于 DeepSeek V4 + LangGraph 的企业内部知识助手，支持混合知识源接入（文档、Wiki 等），团队级（几十人）使用规模。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端框架 | FastAPI + LangGraph |
| LLM | DeepSeek V4 API |
| Embedding | DeepSeek V4 Embedding API |
| 向量库 | pgvector（PostgreSQL） |
| 数据库 | PostgreSQL（向量 + 元数据 + 会话历史） |
| 文档解析 | python-docx + PyMuPDF + markdown |
| 前端 | Next.js 14+ (App Router) + Tailwind CSS + shadcn/ui |
| 部署 | Docker Compose |
| 存储 | 本地文件系统（文档原文） |

## 架构设计

### 整体架构

```
用户 → Web UI (Next.js) → API Gateway (FastAPI)
                               │
                         Agent Service (LangGraph)
                         ┌─────┴──────┐
                    RAG Retriever    Tools
                    (pgvector)    (搜索/计算等)
                         │
                   文档处理 Pipeline
                   解析 → 切片 → 向量化
```

### 核心组件

1. **Web UI** — Next.js 聊天界面，SSE 流式展示 Agent 思考过程
2. **API Gateway** — FastAPI，统一入口，会话管理
3. **Agent Service** — LangGraph 图编排，多步推理 + 工具调用
4. **RAG Retriever** — pgvector 向量检索，定义 Retriever 接口便于后续升级 Hybrid
5. **文档处理 Pipeline** — 支持 Markdown/PDF/Word/HTML，按标题层级切片
6. **LLM** — DeepSeek V4（推理 + Embedding 统一 API）

### Agent 工具集

| 工具 | 职责 |
|---|---|
| knowledge_retrieve | 从 pgvector 检索相关知识 |
| web_search | 网络搜索补充（可选） |
| calculator | 数学计算 |
| ask_user | 向用户追问澄清 |

### API 设计

| 端点 | 方法 | 说明 |
|---|---|---|
| POST /chat | 流式 SSE | 发送消息，流式返回回答 |
| POST /documents/upload | 文件 | 上传文档触发处理 Pipeline |
| GET /documents | JSON | 查看已入库文档列表 |

### 检索策略

- 向量检索（pgvector ANN 搜索）
- 查询重写（多轮对话中将上下文问题补全为独立问题）
- MMR 重排序（兼顾相关性和多样性）
- 引用溯源（标注来源文档和段落）

### 可演进性

Plan B 阶段通过接口抽象为 Plan C 升级预留：
- Retriever 接口 → 后续加 Elasticsearch 混合检索 + 重排
- 文档 Pipeline 模块化 → 后续加增量同步、异步队列、监控
- 配置管理从文件 → 后续升级为 Admin Panel 在线管理

## 目录结构

```
/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI 入口
│   │   ├── agent/
│   │   │   ├── graph.py         # LangGraph 图定义
│   │   │   ├── nodes.py         # 各节点逻辑
│   │   │   └── tools.py         # 工具函数
│   │   ├── rag/
│   │   │   ├── retriever.py     # 检索接口
│   │   │   ├── chunker.py       # 切片策略
│   │   │   └── embedding.py     # 向量化
│   │   ├── pipeline/
│   │   │   └── document.py      # 文档处理流水线
│   │   ├── db/
│   │   │   ├── models.py        # 数据库模型
│   │   │   └── vector_store.py  # pgvector 操作
│   │   └── api/
│   │       └── routes.py        # API 路由
│   ├── tests/
│   └── Dockerfile
│
├── frontend/
│   ├── app/
│   │   ├── chat/
│   │   └── admin/
│   ├── components/
│   ├── lib/
│   └── Dockerfile
│
├── docker-compose.yml
└── docs/
```

## 部署

Docker Compose 部署，包含：
- backend (FastAPI + Agent)
- frontend (Next.js)
- postgres (pgvector)
- nginx（可选，反向代理）
